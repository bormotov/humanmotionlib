# SPDX-License-Identifier: Apache-2.0
"""Independent checks of posture records against authored intent and posed frames."""

import math
import json
from functools import lru_cache

from humanmotionlib import math3d as m
from humanmotionlib.balance import mass_observations, static_balance
from humanmotionlib.contacts import attachments
from humanmotionlib.diagnostics import interpolate
from humanmotionlib.measurements import measure_pose
from humanmotionlib.posture import signed_heading
from humanmotionlib.articulation import knee as knee_articulation
from humanmotionlib.geometry import primitive_mesh


@lru_cache(maxsize=2048)
def _primitive_bounds(serialized):
    vertices, _ = primitive_mesh(json.loads(serialized))
    return vertices, [min(v[i] for v in vertices) for i in range(3)], [max(v[i] for v in vertices) for i in range(3)]


def _angle(a, b):
    return math.degrees(math.atan2(m.norm(m.cross(a, b)), m.dot(a, b)))


def _direction(value, side):
    if isinstance(value, list):
        return m.unit(value)
    return {"down": [0, 0, -1], "forward": [0, 1, 0],
            "side": [1 if side == "R" else -1, 0, 0], "overhead": [0, 0, 1]}[value]


def _slerp(a, b, fraction):
    cosine = max(-1, min(1, m.dot(a, b)))
    if cosine < -1 + 1e-10:
        raise ValueError("Antipodal direction requires an intermediate key")
    angle = math.atan2(m.norm(m.cross(a, b)), cosine)
    if angle < 1e-10:
        return a
    return m.unit(m.add(m.scale(a, math.sin((1-fraction)*angle)),
                        m.scale(b, math.sin(fraction*angle))))


def verify_benchmark_loop(definition, pose_at, height):
    """Check the explicitly closed benchmark sources without imposing loops on open motions."""
    if definition["id"] not in ("consumer-posture-squat", "torso-reference-world", "torso-reference-torso"):
        return []
    first = pose_at(0)
    last = pose_at(definition["duration_beats"])
    failures = []
    for name, start in first["frames"].items():
        end = last["frames"][name]
        distance = m.norm(m.sub(start["position_m"], end["position_m"]))
        rotation = m.angle_error(start["rotation"], end["rotation"])
        if not math.isfinite(distance + rotation) or distance > 1e-4*height or rotation > .1:
            failures.append({"code": "benchmark-loop", "source_id": definition["id"],
                             "carrier": name, "position_m": distance, "rotation_deg": rotation})
    return failures


def verify_posture_records(model, definition, solved, beat, pose_at, evidence=None, image_reference=None):
    """Recompute explicit targets and measurements from source and posed carriers.

    pose_at returns canonical frames at an authored key for previous-key references.
    All failures retain source and sample attribution.
    """
    frames = solved["frames"]
    root = definition["world_root"]
    root_rotation = m.qmatrix(root["orientation"])
    bodies = model.bodies
    failures = []
    indexed = {}
    for record in solved.get("posture_constraints", []):
        key = (record["constraint_id"], record["side"])
        if key in indexed:
            failures.append({"code": "duplicate-posture-record", "constraint": key})
        indexed[key] = record

    def torso(current):
        return m.mm(current["T1"]["rotation"], m.transpose(bodies["T1"]["basis"]))

    expected_keys = set()

    def compare(constraint, side, requested, measured, residual, tolerance, metadata=None):
        expected_keys.add((constraint["id"], side))
        if evidence is not None:
            evidence.append({"source_id": definition["id"], "beat": beat, "constraint_id": constraint["id"],
                             "side": side, "requested": requested, "measured": measured,
                             "residual": residual, "tolerance": tolerance,
                             **(metadata or {}), "image_reference": image_reference})
        record = indexed.get((constraint["id"], side))
        if record is None:
            failures.append({"code": "missing-posture-record", "constraint": constraint["id"], "side": side})
            return
        def difference(a, b):
            if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
                if len(a) != len(b):
                    return math.inf
                return math.sqrt(sum(difference(x, y)**2 for x, y in zip(a, b)))
            return abs(float(a)-float(b))
        try:
            fields = {"constraint_id", "kind", "side", "body_groups", "target_kind", "reference_frame",
                      "comparison_frame", "requested", "measured", "residual", "tolerance",
                      "value_unit", "residual_unit", "status"} | set(metadata or {})
            valid = (math.isfinite(residual) and residual <= tolerance and
                     (metadata is None or set(record) == fields) and
                     (metadata is None or all(record.get(k) == v for k, v in metadata.items())) and
                     difference(record["requested"], requested) <= 1e-8 and
                     difference(record["measured"], measured) <= 1e-8 and
                     abs(float(record["residual"])-residual) <= 1e-8 and
                     record["status"] == "pass")
        except (TypeError, ValueError, KeyError):
            valid = False
        if not valid:
            failures.append({"code": "posture-measurement", "constraint": constraint["id"],
                             "side": side, "requested": requested, "measured": measured,
                             "residual": residual, "tolerance": tolerance})

    def derived(identifier, side, requested, measured, residual, tolerance, kind, unit, frame, groups,
                target_kind="geometric-target", extra=None):
        metadata = {"kind": kind, "value_unit": unit, "residual_unit": "degrees" if unit == "unit-vector" else unit,
                    "tolerance": tolerance, "reference_frame": frame, "comparison_frame": frame,
                    "body_groups": groups, "target_kind": target_kind}
        if extra:
            metadata.update(extra)
        compare({"id": identifier}, side, requested, measured, residual, tolerance, metadata)

    height = model.height
    stance = definition["posture"]["stance"]
    def origin(name):
        return bodies[name]["origin_m"]
    hip_width = abs(origin("femur.R")[0]-origin("femur.L")[0])
    shoulder_width = abs(origin("humerus.R")[0]-origin("humerus.L")[0])
    width_spec = stance["width"]
    if width_spec["kind"] == "absolute-m":
        width = width_spec["value"]
    elif width_spec["kind"] == "anatomical-ratio":
        width = width_spec["value"] * {"hip_width": hip_width, "shoulder_width": shoulder_width}[width_spec["relative_to"]]
    else:
        width = {"feet_together": .050*height, "hip_width": hip_width,
                 "shoulder_width": shoulder_width, "wide": 1.25*shoulder_width}[width_spec["value"]]
    local_ankles = [m.mv(m.transpose(root_rotation), m.sub(frames["talus."+side]["position_m"], root["translation_m"]))
                    for side in ("L", "R")]
    measured_width = abs(local_ankles[1][0]-local_ankles[0][0])
    derived("stance.width", "bilateral", width, measured_width, abs(width-measured_width), .001*height,
            "width", "m", "initial", ["leg_L", "leg_R"])
    neutral = {name: {"position_m": body["origin_m"], "rotation": body["basis"]}
               for name, body in bodies.items()}
    neutral_attachments = attachments(model.profile, neutral)
    observed = attachments(model.profile, frames)
    anatomical = measure_pose(model.profile, model.mobility, frames, beat, solved["actions"], root)
    for check in anatomical["checks"]:
        if check["status"] != "pass":
            failures.append({"code": "posture-anatomy", "constraint": check["id"],
                             "measured": check["measured"], "residual": check["residual"],
                             "tolerance": check["tolerance"], "unit": check["unit"]})
    contacts = []
    for side in ("L", "R"):
        sign = 1 if side == "R" else -1
        pivot = [sign*width/2, 0, origin("talus."+side)[2]]
        rotation = m.rz(-sign*stance["toe_out_deg"][side])
        anchors = [f"contact.{name}.{side}" for name in ("heel", "medial_ball", "lateral_ball")]
        targets = []
        for anchor in anchors:
            local = m.add(pivot, m.mv(rotation, m.sub(neutral_attachments[anchor]["position_m"], origin("talus."+side))))
            target = m.add(root["translation_m"], m.mv(root_rotation, local))
            targets.append(target)
            actual = observed[anchor]["position_m"]
            derived("stance."+anchor, side, target, actual, m.norm(m.sub(target, actual)), .001*height,
                    "contact", "m", "world", ["leg_"+side])
        heel, medial, lateral = [observed[a]["position_m"] for a in anchors]
        nh, nm, nl = [neutral_attachments[a]["position_m"] for a in anchors]
        forward = m.mv(m.transpose(root_rotation), m.sub(m.scale(m.add(medial, lateral), .5), heel))
        neutral_forward = m.sub(m.scale(m.add(nm, nl), .5), nh)
        heading = ((signed_heading(forward)-signed_heading(neutral_forward))*sign+180)%360-180
        toe = stance["toe_out_deg"][side]
        derived("stance.foot-heading."+side, side, toe, heading, abs((heading-toe+180)%360-180),
                .5, "foot-heading", "degrees", "initial", ["leg_"+side])
        foot_rotation = m.mm(root_rotation, m.rz(-sign*toe))
        for carrier in ("hindfoot."+side, "mtp."+side):
            actual_rotation = m.mm(frames[carrier]["rotation"], m.transpose(bodies[carrier]["basis"]))
            if m.angle_error(actual_rotation, foot_rotation) > .5:
                failures.append({"code": "posture-foot-orientation", "carrier": carrier,
                                 "measured_deg": m.angle_error(actual_rotation, foot_rotation), "limit_deg": .5})
        if stance["knee_tracking"]:
            initial_frames = pose_at(0)["frames"]
            initial = m.mv(m.transpose(root_rotation), m.sub(initial_frames["knee."+side]["position_m"],
                                                            initial_frames["talus."+side]["position_m"]))
            current = m.mv(m.transpose(root_rotation), m.sub(frames["knee."+side]["position_m"],
                                                            frames["talus."+side]["position_m"]))
            hind = "hindfoot."+side
            axes = m.mm(m.transpose(root_rotation), m.mm(frames[hind]["rotation"], m.transpose(bodies[hind]["basis"])))
            initial_across = m.mv(m.transpose(axes), initial)[0]
            derived("stance.knee-track-initial-offset."+side, side, initial_across, initial_across, 0,
                    1e-6*height, "knee-track-initial-offset", "m", "foot", ["leg_"+side])
            travel = m.mv(m.transpose(axes), m.sub(current, initial))
            across, along = abs(travel[0]), travel[1]
            derived("stance.knee-track-across."+side, side, .022*height, across, max(0, across-.022*height),
                    0, "knee-track-across", "m", "foot", ["leg_"+side],
                    extra={"allowed_range": [0, .022*height]})
            derived("stance.knee-track-forward."+side, side, -.001*height, along, max(0, -.001*height-along),
                    0, "knee-track-forward", "m", "foot", ["leg_"+side],
                    extra={"allowed_range": [-.001*height, None]})
            if along >= .040*height:
                deviation = abs(math.degrees(math.atan2(travel[0], along)))
                derived("stance.knee-track-direction."+side, side, 15, deviation, max(0, deviation-15),
                        0, "knee-track-direction", "degrees", "foot", ["leg_"+side],
                        extra={"allowed_range": [0, 15]})
        contacts.append({"foot": side, "state": "flat", "anchors": anchors, "targets_m": targets,
                         "start_beat": 0, "end_beat": definition["duration_beats"]})
    balance = static_balance(model.profile, mass_observations(model.profile, frames), observed, contacts)
    for name, variant in balance["variants"].items():
        key = ("stance.balance."+name, "bilateral")
        record = indexed.get(key)
        actual = variant["margin_h"]
        derived(key[0], key[1], .010, actual, max(0, .010-actual), 0, "static-support-margin",
                "H", "world", ["pelvis", "torso", "leg_L", "leg_R"],
                extra={"allowed_range": [.010, None], "assessment": balance["assessment"], "com_m": variant["com_m"]})
    actual = balance["perturbation_lower_bound_h"]
    record = indexed.get(("stance.balance.perturbation", "bilateral"))
    derived("stance.balance.perturbation", "bilateral", .005, actual, max(0, .005-actual), 0,
            "static-support-margin", "H", "world", ["pelvis", "torso", "leg_L", "leg_R"],
            extra={"allowed_range": [.005, None], "assessment": balance["assessment"]})

    pelvis = m.mv(m.transpose(root_rotation), m.sub(frames["pelvis"]["position_m"], root["translation_m"]))
    derived("stance.pelvis-plane", "bilateral", 0, pelvis[0], abs(pelvis[0]), 1e-4*height,
            "pelvis-plane", "m", "initial", ["pelvis"], extra={"solved_placement_m": pelvis})
    for side in ("L", "R"):
        for start, end in (("femur", "knee"), ("knee", "talus"), ("humerus", "elbow")):
            a, b = start+"."+side, end+"."+side
            vector = m.sub(origin(b), origin(a))
            if start == "femur":
                _, shift = knee_articulation(model.couplings[f"knee.{side}.tracking"],
                                solved["actions"][f"knee.{side}.flexion"], height, side)
                vector = m.add(vector, shift)
            target = m.norm(vector)
            actual = m.norm(m.sub(frames[b]["position_m"], frames[a]["position_m"]))
            derived("rigidity."+start+"."+side, side, target, actual, abs(target-actual), 1e-6*height,
                    "rigid-length", "m", "world", ["arm_"+side if start == "humerus" else "leg_"+side])
    for body_id, body in bodies.items():
        frame = frames[body_id]
        direction = frame["rotation"][2]
        for primitive in body["geometry"]:
            if primitive["type"] == "recess":
                continue
            vertices, low, high = _primitive_bounds(json.dumps(primitive, sort_keys=True))
            lower = frame["position_m"][2] + sum(
                direction[i]*(low[i] if direction[i] >= 0 else high[i]) for i in range(3))
            if not math.isfinite(lower) or lower < -1e-4*height:
                guides = solved["guides"].get(primitive["id"])
                if guides is not None:
                    vertices, _ = primitive_mesh(primitive, guides)
                lower = frame["position_m"][2] + min(m.dot(direction, vertex) for vertex in vertices)
                if not math.isfinite(lower) or lower < -1e-4*height:
                    failures.append({"code": "posture-floor", "primitive": primitive["id"],
                                     "measured_m": lower, "minimum_m": -1e-4*height})
    for check in anatomical["checks"]:
        name = check["id"]
        if not (name.startswith(("knee.L.", "knee.R.", "patella.L.", "patella.R.",
                                 "shoulder.L.", "shoulder.R.")) and
                name.endswith(("dependent_twist", "rollback", "tracking", "rotation", "intent", "coupling"))):
            continue
        side = "L" if ".L." in name else "R"
        derived("anatomy."+name, side, check["expected"], check["measured"], check["residual"],
                check["tolerance"], "anatomical-coupling", check["unit"], "anatomical",
                ["leg_"+side if name.startswith(("knee.", "patella.")) else "arm_"+side],
                target_kind="anatomical-action")

    for constraint in definition["posture"]["constraints"]:
        for side in (("L", "R") if constraint["side"] == "bilateral" else (constraint["side"],)):
            keys = constraint["keys"]
            kind = constraint["kind"]
            if kind == "arm_direction":
                frame = constraint["frame"]
                def transform(key, index):
                    vector = _direction(key["value"], side)
                    if frame == "world":
                        return vector
                    if frame == "torso":
                        return m.mv(torso(frames), vector)
                    if frame == "previous_key_pose" and index:
                        previous = pose_at(keys[index-1]["beat"])["frames"]
                        return m.mv(torso(previous), vector)
                    return m.mv(root_rotation, vector)
                if len(keys) == 1 or beat <= keys[0]["beat"]:
                    target = transform(keys[0], 0)
                elif beat >= keys[-1]["beat"]:
                    target = transform(keys[-1], len(keys)-1)
                else:
                    i = next(i for i in range(len(keys)-1) if keys[i]["beat"] <= beat <= keys[i+1]["beat"])
                    a, b = keys[i:i+2]
                    fraction = (beat-a["beat"])/(b["beat"]-a["beat"])
                    if constraint["easing"] == "ease_in_out":
                        fraction = fraction*fraction*(3-2*fraction)
                    elif constraint["easing"] == "half_wave":
                        fraction = (1-math.cos(math.pi*fraction))/2
                    target = _slerp(transform(a, i), transform(b, i+1), fraction)
                actual = m.unit(m.sub(frames["elbow."+side]["position_m"], frames["humerus."+side]["position_m"]))
                metadata = {"kind": kind, "body_groups": ["arm_"+side], "target_kind": "geometric-target",
                            "reference_frame": frame, "comparison_frame": "world", "value_unit": "unit-vector",
                            "residual_unit": "degrees", "tolerance": .5}
                if frame == "previous_key_pose":
                    index = next((i for i, key in enumerate(keys) if key["beat"] >= beat), len(keys)-1)
                    indices = [max(0, index-1), index] if index else [0]
                    metadata.update(reference_key_beats=[keys[i-1]["beat"] if i else 0 for i in indices],
                                    initial_fallback=0 in indices)
                compare(constraint, side, target, actual, _angle(target, actual), .5, metadata)
            else:
                target = interpolate(keys, beat, constraint["easing"])
                if kind == "geometric_knee_flexion":
                    hip, knee, ankle = (frames[name+"."+side]["position_m"] for name in ("femur", "knee", "talus"))
                    actual = _angle(m.sub(knee, hip), m.sub(ankle, knee))
                else:
                    upper = m.mm(frames["humerus."+side]["rotation"], m.transpose(bodies["humerus."+side]["basis"]))
                    lower = m.mm(frames["elbow."+side]["rotation"], m.transpose(bodies["elbow."+side]["basis"]))
                    relative = m.mm(m.transpose(upper), lower)
                    actual = math.degrees(math.atan2(relative[2][1], relative[1][1]))
                arm = kind == "elbow_flexion"
                frame = "anatomical" if arm else "world"
                compare(constraint, side, target, actual, abs(target-actual), .1,
                        {"kind": kind, "body_groups": [("arm_" if arm else "leg_")+side],
                         "target_kind": "anatomical-action" if arm else "geometric-target",
                         "reference_frame": frame, "comparison_frame": frame, "value_unit": "degrees",
                         "residual_unit": "degrees", "tolerance": .1})
    for key in sorted(set(indexed)-expected_keys):
        failures.append({"code": "unexpected-posture-record", "constraint": key[0], "side": key[1]})
    return [{"source_id": definition["id"], "beat": beat, **failure} for failure in failures]
