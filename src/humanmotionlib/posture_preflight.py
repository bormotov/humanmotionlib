# SPDX-License-Identifier: Apache-2.0
"""Host-side finite posture sampling and replay evidence."""

from copy import deepcopy
from fractions import Fraction
import math

from humanmotionlib import math3d as m
from humanmotionlib.consumer_motion import SourceValidationError
from humanmotionlib.sampling import delivered_beats, rational


def event_grid(definition, bpms, limit=100000):
    """Collect exact events, delivery midpoints and bounded angular subdivisions."""
    duration = definition['duration_beats']
    # Bound allocation before constructing delivery and dense inventories.
    intervals = [max(3, math.ceil(Fraction(300) / Fraction(str(bpm)))) for bpm in bpms]
    if (not intervals or duration * max(intervals) + 1 > limit
            or duration * 100 + 1 > limit):
        raise SourceValidationError('Posture sampling budget exceeded')
    delivered = delivered_beats(duration, bpms)
    points = set(delivered)
    points.update((a+b)/2 for a, b in zip(delivered, delivered[1:]))
    points.update(Fraction(i, 100) for i in range(duration*100+1))
    rates = []
    torso_rates = []
    def vector(value, side):
        if isinstance(value, list):
            return m.unit(value)
        return {'down': [0, 0, -1], 'forward': [0, 1, 0],
                'side': [1 if side == 'R' else -1, 0, 0], 'overhead': [0, 0, 1]}[value]
    for track in definition['tracks'] + definition['posture']['constraints']:
        keys = track['keys']
        points.update(Fraction(key['beat']) for key in keys)
        for left, right in zip(keys, keys[1:]):
            a, b = left['value'], right['value']
            factor = {'ease_in_out': 1.5, 'half_wave': math.pi/2}.get(track['easing'], 1)
            start, end = Fraction(left['beat']), Fraction(right['beat'])
            if track.get('kind') == 'arm_direction':
                side = 'R' if track['side'] == 'bilateral' else track['side']
                va, vb = vector(a, side), vector(b, side)
                distance = math.degrees(math.atan2(m.norm(m.cross(va, vb)), m.dot(va, vb)))
            else:
                distance = abs(b-a)
            rate = distance * factor / float(end-start)
            rates.append((start, end, rate))
            channel = track.get('channel', '')
            if channel.startswith(('pelvis.', 'lumbar.', 'thoracic.', 'neck.', 'head.')):
                torso_rates.append((start, end, rate))
    # Bound combined driving rotations over each event interval. Moving torso
    # references also inherit the sum of the active trunk rotation rates.
    events = sorted({Fraction(0), Fraction(duration)} | {t for a, b, _ in rates for t in (a, b)})
    subdivisions = []
    for start, end in zip(events, events[1:]):
        active = [rate for a, b, rate in rates if a <= start and end <= b]
        trunk = sum(rate for a, b, rate in torso_rates if a <= start and end <= b)
        steps = max(1, math.ceil((max(active, default=0)+trunk)*float(end-start)/.25))
        if steps + len(points) + sum(n+1 for _, _, n in subdivisions) > limit:
            raise SourceValidationError('Posture angular sampling budget exceeded')
        subdivisions.append((start, end, steps))
    for start, end, steps in subdivisions:
        points.update(start+(end-start)*Fraction(i, steps) for i in range(steps+1))
    if len(points) > limit:
        raise SourceValidationError('Posture sampling budget exceeded')
    return sorted(points)


def preflight_posture(evaluator, definition, bpms, snapshot):
    points = event_grid(definition, bpms)
    worst = {}
    previous = first = last = None
    for beat in points:
        try:
            solved = evaluator.evaluate(definition['id'], float(beat))
            if previous is not None:
                for name, frame in solved['frames'].items():
                    prior = previous['frames'][name]
                    if (m.norm(m.sub(frame['position_m'], prior['position_m'])) > .02*evaluator.height or
                            m.angle_error(frame['rotation'], prior['rotation']) > 5):
                        raise ValueError('Body continuity limit exceeded: '+name)
            for record in solved['posture_constraints']:
                key = (record['constraint_id'], record['side'])
                if key not in worst or record['residual'] > worst[key]['residual']:
                    worst[key] = deepcopy(record) | {'beat': rational(beat)}
        except (ValueError, KeyError, ArithmeticError) as error:
            failure = SourceValidationError(f"{definition['id']} beat={beat}: {error}")
            failure.consumer_details = {'source_id': definition['id'], 'reason': 'required-constraint-violation',
                                        'field': 'posture', 'beat': float(beat), 'exact_beat': rational(beat),
                                        'measured': None}
            failure.consumer_details.update(getattr(error, 'consumer_details', {}))
            raise failure from error
        if first is None:
            first = solved
        previous = last = solved
    if definition.get('loop', False):
        for name, frame in first['frames'].items():
            other = last['frames'][name]
            if (m.norm(m.sub(frame['position_m'], other['position_m'])) > 1e-4*evaluator.height or
                    m.angle_error(frame['rotation'], other['rotation']) > .1):
                raise SourceValidationError('Posture loop does not close: '+name)
    result = deepcopy(snapshot)
    solver = evaluator._posture_solvers[definition['id']]
    result['derived_posture'] = {'stance_width_m': solver.width, 'contacts': deepcopy(solver.contacts)}
    result['validation'].update({'scope': 'consumer-posture-host-preflight/v1',
                                 'delivered_samples': len(delivered_beats(definition['duration_beats'], bpms)),
                                 'checked_samples': len(points),
                                 'worst_residuals': [worst[key] for key in sorted(worst)]})
    return result
