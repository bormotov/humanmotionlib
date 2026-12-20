# SPDX-License-Identifier: Apache-2.0
"""Resolve selected planted posture samples on the canonical anatomical model."""

import math

from humanmotionlib import math3d as m
from humanmotionlib.articulation import knee, spine, linear_sample
from humanmotionlib.diagnostics import decompose_hip, interpolate
from humanmotionlib.contacts import attachments, contact_checks
from humanmotionlib.contacts import linear_solve
from humanmotionlib.balance import mass_observations, static_balance
from humanmotionlib.measurements import measure_pose
from humanmotionlib.geometry import primitive_mesh


class PostureFailure(ValueError):
    """A failed posture condition with observations available at the failure site."""

    def __init__(self, message, reason, **details):
        super().__init__(message)
        self.consumer_details = {"reason": reason, **details}


def angle(a, b):
    return math.degrees(math.atan2(m.norm(m.cross(a, b)), m.dot(a, b)))


def signed_heading(vector):
    return math.degrees(math.atan2(vector[0], vector[1]))


def direction(value, side):
    if isinstance(value, list):
        return m.unit(value)
    return {"down": [0, 0, -1], "forward": [0, 1, 0],
            "side": [1 if side == "R" else -1, 0, 0], "overhead": [0, 0, 1]}[value]


def direction_between(keys, beat, easing, transform):
    """Interpolate unit directions on the sphere using authored reference times."""
    def endpoint(index):
        return transform(index, keys[index]["value"])

    if beat <= keys[0]["beat"]:
        return endpoint(0)
    for index in range(1, len(keys)):
        left, right = keys[index-1], keys[index]
        if beat > right["beat"]:
            continue
        t = (beat-left["beat"])/(right["beat"]-left["beat"])
        if easing == "ease_in_out":
            t = t*t*(3-2*t)
        elif easing == "half_wave":
            t = (1-math.cos(math.pi*t))/2
        a, b = endpoint(index-1), endpoint(index)
        theta = math.atan2(m.norm(m.cross(a, b)), m.dot(a, b))
        if math.pi-theta < 1e-8:
            raise PostureFailure("Antipodal directions require an intermediate key",
                                 "unresolved-reference", measured=None)
        if theta < 1e-8:
            return a
        return m.unit(m.add(m.scale(a, math.sin((1-t)*theta)),
                            m.scale(b, math.sin(t*theta))))
    return endpoint(len(keys)-1)


def footprints_overlap(left, right, tolerance):
    """Test interior overlap of the two triangular contact footprints."""
    for triangle in (left, right):
        for a, b in zip(triangle, triangle[1:]+triangle[:1]):
            edge = [b[0]-a[0], b[1]-a[1]]
            length = math.hypot(*edge)
            axis = [-edge[1]/length, edge[0]/length]
            l = [m.dot(p[:2], axis) for p in left]
            r = [m.dot(p[:2], axis) for p in right]
            if min(max(l), max(r))-max(min(l), min(r)) <= tolerance:
                return False
    return True


def validate_selected_baseline(model, solution, beat):
    """Check a selected legacy count using its own contact declarations."""
    frames = solution["frames"]
    report = measure_pose(model.profile, model.mobility, frames, beat,
                          solution["actions"], solution["world_root"])
    observed = attachments(model.profile, frames)
    contacts = contact_checks(model.profile, solution["contacts"], observed, beat)
    failed = [c["id"] for c in report["checks"] + contacts if c["status"] != "pass"]
    if failed or any(f["position_m"][2] < -1e-4*model.height for f in frames.values()):
        raise ValueError(f"Baseline count failed at beat {beat}: {failed}")
    balance = static_balance(model.profile, mass_observations(model.profile, frames),
                             observed, solution["contacts"])
    if balance["variants"]["reference"]["margin_h"] < .010 or balance["perturbation_lower_bound_h"] < .005:
        raise ValueError(f"Baseline static support failed at beat {beat}")
    return {"actions": report, "contacts": contacts, "balance": balance}


class PostureSolver:
    def __init__(self, model, definition):
        self.model = model
        self.definition = definition
        self.height = model.height
        self.bodies = model.bodies
        self.stance = definition["posture"]["stance"]
        self.root = definition["world_root"]
        self.neutral = {id: {"position_m": body["origin_m"], "rotation": body["basis"]}
                        for id, body in self.bodies.items()}
        self.anchors = attachments(model.profile, self.neutral)
        self.width = self.resolve_width()
        self.contacts = self.resolve_contacts()
        self.initial_tracking = None
        self.knee_brackets = {}
        self.geometry_bounds = []
        for body in self.bodies.values():
            for primitive in body["geometry"]:
                if primitive["type"] == "recess":
                    continue
                vertices, _ = primitive_mesh(primitive)
                low = [min(v[i] for v in vertices) for i in range(3)]
                high = [max(v[i] for v in vertices) for i in range(3)]
                self.geometry_bounds.append((body["id"], primitive, vertices, low, high))

    def point(self, id):
        return self.bodies[id]["origin_m"]

    def resolve_width(self):
        hip = abs(self.point("femur.R")[0] - self.point("femur.L")[0])
        shoulder = abs(self.point("humerus.R")[0] - self.point("humerus.L")[0])
        width = self.stance["width"]
        if width["kind"] == "absolute-m":
            return width["value"]
        if width["kind"] == "anatomical-ratio":
            return width["value"] * {"hip_width": hip, "shoulder_width": shoulder}[width["relative_to"]]
        return {"feet_together": .050*self.height, "hip_width": hip,
                "shoulder_width": shoulder, "wide": 1.25*shoulder}[width["value"]]

    def resolve_contacts(self):
        result = []
        for side in ("L", "R"):
            sign = 1 if side == "R" else -1
            pivot = [sign*self.width/2, 0, self.point("talus."+side)[2]]
            rotation = m.rz(-sign*self.stance["toe_out_deg"][side])
            ids = [f"contact.{name}.{side}" for name in ("heel", "medial_ball", "lateral_ball")]
            targets = [m.add(pivot, m.mv(rotation, m.sub(self.anchors[id]["position_m"], self.point("talus."+side)))) for id in ids]
            root_rotation = m.qmatrix(self.root["orientation"])
            targets = [m.add(self.root["translation_m"], m.mv(root_rotation, p)) for p in targets]
            result.append({"foot": side, "state": "flat", "start_beat": 0,
                           "end_beat": self.definition["duration_beats"], "anchors": ids, "targets_m": targets})
        if footprints_overlap(result[0]["targets_m"], result[1]["targets_m"], 1e-4*self.height):
            raise PostureFailure("Requested foot footprints overlap", "unreachable-target",
                                 constraint="stance.foot-clearance", body_groups=["leg_L", "leg_R"],
                                 requested={"width_m": self.width, "toe_out_deg": self.stance["toe_out_deg"]},
                                 measured=None, value_unit="m", residual_unit="m")
        return result

    def knee_action(self, side, target):
        params = self.model.couplings[f"knee.{side}.tracking"]
        thigh = m.sub(self.point("knee."+side), self.point("femur."+side))
        shank = m.sub(self.point("talus."+side), self.point("knee."+side))
        def measure(k):
            rotation, shift = knee(params, k, self.height, side)
            return angle(m.add(thigh, shift), m.mv(rotation, shank))
        low, high = self.model.evaluator.actions[f"knee.{side}.flexion"]["bounds_deg"]
        low = max(0, low)
        count = math.ceil((high-low)/.25)
        if side not in self.knee_brackets:
            values = [measure(low+(high-low)*i/count) for i in range(count+1)]
            if any(b < a-1e-10 for a, b in zip(values, values[1:])):
                raise PostureFailure("Nonmonotone geometric knee mapping", "unsupported-combination",
                                     constraint="geometric-knee-flexion", body_groups=["leg_"+side])
            self.knee_brackets[side] = (values[0], values[-1])
        minimum, maximum = self.knee_brackets[side]
        if target < minimum-1e-8 or target > maximum+1e-8:
            raise PostureFailure(f"Unreachable geometric knee target {target}: {minimum}, {maximum}",
                                 "unreachable-target", constraint="geometric-knee-flexion", body_groups=["leg_"+side],
                                 requested=target, measured=None, allowed_range=[minimum, maximum],
                                 value_unit="degrees", residual_unit="degrees")
        if abs(target-minimum) < .01:
            return low
        for _ in range(60):
            mid = (low+high)/2
            if measure(mid) < target:
                low = mid
            else:
                high = mid
        return (low+high)/2

    def leg_state(self, side, k, ankle, pelvis, inversion):
        sign = 1 if side == "R" else -1
        foot = m.rz(-sign*self.stance["toe_out_deg"][side])
        params = self.model.couplings[f"knee.{side}.tracking"]
        K, shift = knee(params, k, self.height, side)
        axis = self.model.couplings[f"hindfoot.{side}.oblique"]["axis"]
        thigh = m.sub(self.point("knee."+side), self.point("femur."+side))
        shank = m.sub(self.point("talus."+side), self.point("knee."+side))
        vector = m.add(thigh, m.add(shift, m.mv(K, shank)))
        pivot = [sign*self.width/2, 0, self.point("talus."+side)[2]]
        offset = m.sub(self.point("femur."+side), self.point("pelvis"))
        G = m.mm(foot, m.transpose(m.mm(K, m.mm(m.rx(ankle), m.rot(axis, inversion)))))
        center = m.sub(m.sub(pivot, m.mv(G, vector)), m.mv(pelvis, offset))
        relative = m.mm(m.transpose(pelvis), G)
        if side == "L":
            relative = m.mirror_rotation(relative)
        return decompose_hip(relative), center

    def leg(self, side, k, ankle, pelvis):
        def state(inversion):
            hip, center = self.leg_state(side, k, ankle, pelvis, inversion)
            return hip, center
        low, high = self.model.evaluator.actions[f"hindfoot.{side}.inversion"]["bounds_deg"]
        samples = [state(low+(high-low)*i/60)[1][0] for i in range(61)]
        differences = [b-a for a,b in zip(samples,samples[1:])]
        if samples[0]*samples[-1] > 1e-16 or not (all(d>=-1e-12 for d in differences) or all(d<=1e-12 for d in differences)):
            raise PostureFailure("No unique bounded stance closure", "solver-exhausted",
                                 constraint="stance.closure", body_groups=["leg_"+side, "pelvis"],
                                 measured=None, allowed_range=[low, high], value_unit="degrees")
        fl = samples[0]
        for _ in range(60):
            mid = (low+high)/2
            if fl*state(mid)[1][0] <= 0:
                high = mid
            else:
                low = mid
                fl = state(mid)[1][0]
        inversion = (low+high)/2
        hip, center = state(inversion)
        return inversion, hip, center

    def reduced_legs(self, knees, ankles, fixed, pelvis, feasibility=None):
        """Solve only free ankle and inversion actions after eliminating hips."""
        sides = ("L", "R")
        channels = sorted([f"hindfoot.{s}.inversion" for s in sides] +
                          [f"ankle.{s}.dorsiflexion" for s in sides if s not in fixed])
        bounds = {c: self.model.evaluator.actions[c]["bounds_deg"] for c in channels}
        neutral = {c: self.model.evaluator.defaults[c] for c in channels}

        def evaluate(values):
            states = []
            for side in sides:
                ankle = ankles[side] if side in fixed else values[f"ankle.{side}.dorsiflexion"]
                inversion = values[f"hindfoot.{side}.inversion"]
                hip, center = self.leg_state(side, knees[side], ankle, pelvis, inversion)
                states.append((inversion, hip, center, ankle))
            left, right = (state[2] for state in states)
            residual = [left[0]/self.height, right[0]/self.height,
                        (left[1]-right[1])/self.height, (left[2]-right[2])/self.height]
            if feasibility is not None:
                residual.append(feasibility(states))
            return residual, states

        def project(values):
            return {c: max(bounds[c][0], min(bounds[c][1], values[c])) for c in channels}

        best = None
        feasible_states = None
        feasible_cost = float("inf")
        seeds = [neutral]
        for fraction in (0, .5, 1):
            seeds.append({c: (bounds[c][0]+fraction*(bounds[c][1]-bounds[c][0]))
                          if c.startswith("ankle.") else neutral[c] for c in channels})
        for seed in seeds:
            values = project(seed)
            residual, states = evaluate(values)
            for iteration in range(101):
                score = m.dot(residual, residual)
                if best is None or score < best[0]:
                    best = (score, residual)
                if max(abs(r) for r in residual) < 1e-9:
                    departure = sum(((values[c]-neutral[c])/max(1, bounds[c][1]-bounds[c][0]))**2
                                    for c in channels)
                    if departure < feasible_cost:
                        feasible_states, feasible_cost = states, departure
                    break
                if iteration == 100:
                    break
                jacobian = []
                for channel in channels:
                    step = .001 if values[channel]+.001 <= bounds[channel][1] else -.001
                    changed, _ = evaluate(values | {channel: values[channel]+step})
                    jacobian.append([(b-a)/step for a, b in zip(residual, changed)])
                damping = 1e-4
                normal = [[m.dot(a, b)+(damping*damping if i == j else 0)
                           for j, b in enumerate(jacobian)] for i, a in enumerate(jacobian)]
                delta = linear_solve(normal, [-m.dot(column, residual) for column in jacobian])
                for divisor in (1, 2, 4, 8, 16, 32, 64, 128, 256):
                    candidate = project({c: values[c]+d/divisor for c, d in zip(channels, delta)})
                    changed, candidate_states = evaluate(candidate)
                    if m.dot(changed, changed) < score-1e-18:
                        values, residual, states = candidate, changed, candidate_states
                        break
                else:
                    break
        if feasible_states is not None:
            return feasible_states
        raise PostureFailure("Reduced stance solver exhausted its bounded search", "solver-exhausted",
                             constraint="stance.closure", body_groups=["pelvis", "leg_L", "leg_R"],
                             measured=None, residual=best[1] if best else None,
                             value_unit="m", residual_unit="H")

    def solve(self, beat, world_root=None):
        root = world_root or self.root
        requested = {track["channel"]: interpolate(track["keys"], float(beat), track["easing"])
                     for track in self.definition["tracks"]}
        actions = dict(requested)
        defaults = self.model.evaluator.defaults
        targets = []
        root_rotation = m.qmatrix(root["orientation"])
        torso_cache = {}
        def torso_at(time):
            if time not in torso_cache:
                values = {track["channel"]: interpolate(track["keys"], float(time), track["easing"])
                          for track in self.definition["tracks"]}
                posed = self.model.solve(values, time)
                torso_cache[time] = m.mm(root_rotation, m.mm(posed["frames"]["T1"]["rotation"],
                                                            m.transpose(self.bodies["T1"]["basis"])))
            return torso_cache[time]
        for constraint in self.definition["posture"]["constraints"]:
            sides = ("L", "R") if constraint["side"] == "bilateral" else (constraint["side"],)
            for side in sides:
                kind = constraint["kind"]
                if kind == "arm_direction":
                    keys = constraint["keys"]
                    frame = constraint["frame"]
                    def transform(index, value):
                        vector = direction(value, side)
                        if frame == "world":
                            return vector
                        if frame == "initial":
                            return m.mv(root_rotation, vector)
                        if frame == "torso":
                            return vector
                        if frame == "previous_key_pose":
                            reference = root_rotation if index == 0 else torso_at(keys[index-1]["beat"])
                            return m.mv(reference, vector)
                        raise PostureFailure("Unresolved arm reference", "unresolved-reference",
                                             constraint=constraint["id"], body_groups=["arm_"+side])
                    try:
                        target = direction_between(keys, float(beat), constraint["easing"], transform)
                    except PostureFailure as error:
                        error.consumer_details.update(constraint=constraint["id"], body_groups=["arm_"+side])
                        raise
                    if frame == "torso":
                        target = m.mv(torso_at(beat), target)
                    targets.append((constraint, side, target))
                else:
                    target = interpolate(constraint["keys"], float(beat), constraint["easing"])
                    targets.append((constraint, side, target))
                    channel = f"knee.{side}.flexion" if kind == "geometric_knee_flexion" else f"elbow.{side}.flexion"
                    if kind == "elbow_flexion":
                        requested[channel] = target
                    try:
                        actions[channel] = self.knee_action(side, target) if kind == "geometric_knee_flexion" else target
                    except PostureFailure as error:
                        error.consumer_details["constraint"] = constraint["id"]
                        raise
        pelvis = spine(*(requested.get("pelvis."+name, defaults["pelvis."+name])
                         for name in ("pitch", "lateral_tilt", "yaw")), 1)
        centers = []
        knees = {s: actions.get(f"knee.{s}.flexion", defaults[f"knee.{s}.flexion"]) for s in ("L", "R")}
        ankles = {s: actions.get(f"ankle.{s}.dorsiflexion", defaults[f"ankle.{s}.dorsiflexion"]) for s in ("L", "R")}
        fixed = {s for s in ("L", "R") if f"ankle.{s}.dorsiflexion" in requested}
        # Torso transform is independent of arm targets.
        preliminary = self.model.solve(actions, beat)
        torso = m.mm(preliminary["frames"]["T1"]["rotation"], m.transpose(self.bodies["T1"]["basis"]))
        for constraint, side, target in targets:
            if constraint["kind"] != "arm_direction":
                continue
            local = m.mv(m.transpose(torso), m.mv(m.transpose(root_rotation), target))
            horizontal = math.hypot(local[0], local[1])
            actions[f"shoulder.{side}.elevation"] = math.degrees(math.atan2(horizontal, -local[2]))
            actions[f"shoulder.{side}.plane"] = math.degrees(math.atan2((1 if side=="R" else -1)*local[0], local[1])) if horizontal>1e-10 else 0
            sector = next(c["parameters"] for c in self.model.mobility["couplings"]
                          if c["id"] == f"shoulder.{side}.sector")
            plane = actions[f"shoulder.{side}.plane"]
            maximum = linear_sample(sector["azimuth_deg"], sector["elevation_deg"], plane)
            elevation = actions[f"shoulder.{side}.elevation"]
            if elevation > maximum+1e-9:
                raise PostureFailure("Arm direction exceeds shoulder operating range", "unreachable-target",
                                     constraint=constraint["id"], body_groups=["arm_"+side],
                                     requested=target, measured=None, computed_action_deg=elevation,
                                     allowed_range=[0, maximum], value_unit="degrees",
                                     residual_unit="degrees")
        def with_legs(legs):
            candidate = dict(actions)
            centers = []
            for side, (inversion, hip, center, ankle) in zip(("L", "R"), legs):
                candidate[f"ankle.{side}.dorsiflexion"] = ankle
                candidate[f"hindfoot.{side}.inversion"] = inversion
                for name, value in zip(("flexion", "adduction", "external_rotation"), hip):
                    candidate[f"hip.{side}.{name}"] = value
                centers.append(center)
            center = m.scale(m.add(*centers), .5)
            for name, value in zip(("x", "y", "z"), center):
                candidate["pelvis."+name] = value
            return candidate

        def feasibility_slack(legs):
            candidate_actions = with_legs(legs)
            action_report = self.model.evaluator.evaluate(candidate_actions, beat)
            if action_report["state"] != "valid":
                # Bound violations give the reduced search a useful gradient.
                penalty = 0
                for channel, value in candidate_actions.items():
                    action = self.model.evaluator.actions[channel]
                    bounds = action.get("bounds_deg", action.get("bounds_m"))
                    if bounds:
                        penalty += (max(bounds[0]-value, value-bounds[1], 0) /
                                    max(bounds[1]-bounds[0], 1e-9))**2
                return math.sqrt(penalty) if penalty else 1e-3
            try:
                candidate = self.model.solve(candidate_actions, beat, root)
                prior_tracking = self.initial_tracking
                try:
                    evidence = self.measure(candidate, targets, root, beat)
                finally:
                    self.initial_tracking = prior_tracking
                penalty = sum((max(0, record["residual"]-record["tolerance"]) /
                               (self.height if record["residual_unit"] == "m" else
                                180 if record["residual_unit"] == "degrees" else 1))**2
                              for record in evidence)
                if penalty:
                    return math.sqrt(penalty)
                self.validate(candidate, evidence, beat, root)
                return 0
            except (ValueError, ArithmeticError):
                return 1e-3

        prior_tracking = self.initial_tracking
        try:
            legs = [(*self.leg(s, knees[s], ankles[s], pelvis), ankles[s]) for s in ("L", "R")]
            if m.norm(m.sub(legs[0][2], legs[1][2])) > 1e-4*self.height:
                raise PostureFailure("Bilateral closure requires reduced solve", "solver-exhausted")
            actions = with_legs(legs)
            solution = self.model.solve(actions, beat, root)
            evidence = self.measure(solution, targets, root, beat)
            self.validate(solution, evidence, beat, root)
        except ValueError:
            self.initial_tracking = prior_tracking
            if self.stance["knee_tracking"] and beat != 0 and self.initial_tracking is None:
                self.solve(0)
            legs = self.reduced_legs(knees, ankles, fixed, pelvis, feasibility_slack)
            actions = with_legs(legs)
            solution = self.model.solve(actions, beat, root)
            evidence = self.measure(solution, targets, root, beat)
            self.validate(solution, evidence, beat, root)
        solution["posture_constraints"] = evidence
        return solution | {"requested_actions": requested, "posture_constraints": evidence,
                           "contacts": self.contacts}

    def validate(self, solution, evidence, beat, root):
        """Check selected host FK observations before exposing a pose."""
        if any(record["status"] != "pass" for record in evidence):
            failed = next(r for r in evidence if r["status"] != "pass")
            raise PostureFailure(f"Required posture constraint failed at beat {beat}: {failed['constraint_id']}",
                                 "required-constraint-violation", constraint=failed["constraint_id"],
                                 body_groups=failed["body_groups"], requested=failed["requested"],
                                 measured=failed["measured"], residual=failed["residual"],
                                 tolerance=failed["tolerance"], value_unit=failed["value_unit"],
                                 residual_unit=failed["residual_unit"])
        frames = solution["frames"]
        report = measure_pose(self.model.profile, self.model.mobility, frames, beat,
                              solution["actions"], root)
        if report["status"] != "pass":
            failed = [c["id"] for c in report["checks"] if c["status"] != "pass"]
            raise PostureFailure(f"Anatomical mobility or coupling failed at beat {beat}: {failed}",
                                 "required-constraint-violation", constraint=failed[0] if failed else "mobility",
                                 body_groups=[], measured=None)
        observed = attachments(self.model.profile, frames)
        for check in contact_checks(self.model.profile, self.contacts, observed, beat):
            if check["status"] != "pass":
                raise PostureFailure(f"Contact failed at beat {beat}: {check['id']}", "required-contact-loss",
                                     constraint=check["id"], body_groups=["leg_L", "leg_R"],
                                     measured=check.get("measured"), requested=check.get("expected"),
                                     residual=check.get("residual"), tolerance=check.get("tolerance"),
                                     value_unit=check.get("unit", "m"), residual_unit=check.get("unit", "m"))
        if any(frame["position_m"][2] < -1e-4*self.height for frame in frames.values()):
            raise PostureFailure(f"Floor penetration at beat {beat}", "required-contact-loss",
                                 constraint="stance.floor", value_unit="m", residual_unit="m")
        for body, primitive, vertices, low, high in self.geometry_bounds:
            frame = frames[body]
            direction = frame["rotation"][2]
            z = frame["position_m"][2]
            lower = z + sum(direction[i]*(low[i] if direction[i] >= 0 else high[i]) for i in range(3))
            if lower >= -1e-4*self.height:
                continue
            points = solution["guides"].get(primitive["id"])
            current = primitive_mesh(primitive, points)[0] if points is not None else vertices
            if z + min(m.dot(direction, vertex) for vertex in current) < -1e-4*self.height:
                raise ValueError(f"Geometry floor penetration at beat {beat}: {primitive['id']}")
        for side in ("L", "R"):
            sign = 1 if side == "R" else -1
            expected = m.mm(m.qmatrix(root["orientation"]), m.rz(-sign*self.stance["toe_out_deg"][side]))
            for body in ("hindfoot.", "mtp."):
                id = body + side
                actual = m.mm(frames[id]["rotation"], m.transpose(self.bodies[id]["basis"]))
                if m.angle_error(actual, expected) > .5:
                    raise ValueError(f"Flat foot orientation failed at beat {beat}: {id}")
            for a, b in (("femur.", "knee."), ("knee.", "talus."), ("humerus.", "elbow.")):
                a, b = a+side, b+side
                # Knee rollback changes the first distance. Compare the
                # measured length to the same coupled translation in neutral axes.
                expected_vector = m.sub(self.point(b), self.point(a))
                if b.startswith("knee."):
                    _, shift = knee(self.model.couplings[f"knee.{side}.tracking"],
                                    solution["actions"][f"knee.{side}.flexion"], self.height, side)
                    expected_vector = m.add(expected_vector, shift)
                actual_vector = m.sub(frames[b]["position_m"], frames[a]["position_m"])
                if abs(m.norm(actual_vector)-m.norm(expected_vector)) > 1e-6*self.height:
                    raise ValueError(f"Rigid length failed at beat {beat}: {a}, {b}")
        balance = static_balance(self.model.profile, mass_observations(self.model.profile, frames),
                                 observed, self.contacts)
        if (balance["variants"]["reference"]["margin_h"] < .010 or
                balance["perturbation_lower_bound_h"] < .005):
            raise ValueError(f"Static support margin failed at beat {beat}")

    def measure(self, solution, targets, root, beat):
        frames = solution["frames"]
        observed = attachments(self.model.profile, frames)
        root_rotation = m.qmatrix(root["orientation"])
        def pos(id):
            return frames[id]["position_m"]
        records = []
        def record(id, kind, side, requested, measured, residual, tolerance, unit, frame, groups, target_kind="geometric-target"):
            records.append({"constraint_id": id, "kind": kind, "side": side, "body_groups": groups,
                            "target_kind": target_kind, "reference_frame": frame, "comparison_frame": frame,
                            "requested": requested, "measured": measured, "residual": residual,
                            "tolerance": tolerance, "value_unit": unit,
                            "residual_unit": "degrees" if unit=="unit-vector" else unit,
                            "status": "pass" if residual<=tolerance else "fail"})
        for constraint, side, target in targets:
            kind = constraint["kind"]
            if kind == "arm_direction":
                value = m.unit(m.sub(pos("elbow."+side), pos("humerus."+side)))
                record(constraint["id"], kind, side, target, value, angle(target,value), .5, "unit-vector", "world", ["arm_"+side])
                records[-1]["reference_frame"] = constraint["frame"]
                if constraint["frame"] == "previous_key_pose":
                    keys = constraint["keys"]
                    index = next((i for i, key in enumerate(keys) if key["beat"] >= beat), len(keys)-1)
                    indices = [max(0, index-1), index] if index else [0]
                    records[-1]["reference_key_beats"] = [keys[i-1]["beat"] if i else 0 for i in indices]
                    records[-1]["initial_fallback"] = 0 in indices
            elif kind == "geometric_knee_flexion":
                value = angle(m.sub(pos("knee."+side),pos("femur."+side)),m.sub(pos("talus."+side),pos("knee."+side)))
                record(constraint["id"], kind, side, target, value, abs(target-value), .1, "degrees", "world", ["leg_"+side])
            else:
                humerus = m.mm(frames["humerus."+side]["rotation"], m.transpose(self.bodies["humerus."+side]["basis"]))
                elbow = m.mm(frames["elbow."+side]["rotation"], m.transpose(self.bodies["elbow."+side]["basis"]))
                relative = m.mm(m.transpose(humerus), elbow)
                value = math.degrees(math.atan2(relative[2][1], relative[1][1]))
                record(constraint["id"], kind, side, target, value, abs(target-value), .1, "degrees", "anatomical", ["arm_"+side], "anatomical-action")
        local = [m.mv(m.transpose(root_rotation),m.sub(pos("talus."+s),root["translation_m"])) for s in ("L","R")]
        width = abs(local[1][0]-local[0][0])
        record("stance.width","width","bilateral",self.width,width,abs(width-self.width),.001*self.height,"m","initial",["leg_L","leg_R"])
        if self.stance["knee_tracking"]:
            if beat == 0:
                self.initial_tracking = {
                    side: m.mv(m.transpose(root_rotation),m.sub(pos("knee."+side),pos("talus."+side)))
                    for side in ("L","R")
                }
            elif self.initial_tracking is None:
                self.solve(0)
        for contact in self.contacts:
            side = contact["foot"]
            for id, target in zip(contact["anchors"],contact["targets_m"]):
                value = observed[id]["position_m"]
                record("stance."+id,"contact",side,target,value,m.norm(m.sub(target,value)),.001*self.height,"m","world",["leg_"+side])
            heel, medial, lateral = [observed[id]["position_m"] for id in contact["anchors"]]
            neutral_heel, neutral_medial, neutral_lateral = [self.anchors[id]["position_m"] for id in contact["anchors"]]
            forward = m.sub(m.scale(m.add(medial,lateral),.5),heel)
            neutral_forward = m.sub(m.scale(m.add(neutral_medial,neutral_lateral),.5),neutral_heel)
            initial_forward = m.mv(m.transpose(root_rotation),forward)
            heading = (signed_heading(initial_forward)-signed_heading(neutral_forward)) * (1 if side=="R" else -1)
            heading = (heading+180)%360-180
            target = self.stance["toe_out_deg"][side]
            record("stance.foot-heading."+side,"foot-heading",side,target,heading,abs((heading-target+180)%360-180),.5,"degrees","initial",["leg_"+side])
            if not self.stance["knee_tracking"]:
                continue
            knee_offset = m.mv(m.transpose(root_rotation),m.sub(pos("knee."+side),pos("talus."+side)))
            initial = self.initial_tracking[side]
            displacement = m.sub(knee_offset,initial)
            foot_rotation = m.mm(frames["hindfoot."+side]["rotation"], m.transpose(self.bodies["hindfoot."+side]["basis"]))
            foot_axes = m.mm(m.transpose(root_rotation), foot_rotation)
            initial_across = m.mv(m.transpose(foot_axes), initial)[0]
            record("stance.knee-track-initial-offset."+side,"knee-track-initial-offset",side,
                   initial_across, initial_across, 0, 1e-6*self.height,"m","foot",["leg_"+side])
            travel = m.mv(m.transpose(foot_axes),displacement)
            across, along = abs(travel[0]), travel[1]
            record("stance.knee-track-across."+side,"knee-track-across",side,.022*self.height,across,max(0,across-.022*self.height),0,"m","foot",["leg_"+side])
            records[-1]["allowed_range"] = [0, .022*self.height]
            record("stance.knee-track-forward."+side,"knee-track-forward",side,-.001*self.height,along,max(0,-.001*self.height-along),0,"m","foot",["leg_"+side])
            records[-1]["allowed_range"] = [-.001*self.height, None]
            if along >= .040*self.height:
                deviation = abs(math.degrees(math.atan2(travel[0],along)))
                record("stance.knee-track-direction."+side,"knee-track-direction",side,15,deviation,max(0,deviation-15),0,"degrees","foot",["leg_"+side])
                records[-1]["allowed_range"] = [0, 15]
        pelvis = m.mv(m.transpose(root_rotation), m.sub(pos("pelvis"), root["translation_m"]))
        record("stance.pelvis-plane", "pelvis-plane", "bilateral", 0, pelvis[0],
               abs(pelvis[0]), 1e-4*self.height, "m", "initial", ["pelvis"])
        records[-1]["solved_placement_m"] = pelvis
        for side in ("L", "R"):
            for start, end in (("femur", "knee"), ("knee", "talus"), ("humerus", "elbow")):
                a, b = start+"."+side, end+"."+side
                expected = m.sub(self.point(b), self.point(a))
                if start == "femur":
                    _, shift = knee(self.model.couplings[f"knee.{side}.tracking"],
                                    solution["actions"][f"knee.{side}.flexion"], self.height, side)
                    expected = m.add(expected, shift)
                actual = m.norm(m.sub(pos(b), pos(a)))
                record("rigidity."+start+"."+side, "rigid-length", side, m.norm(expected), actual,
                       abs(m.norm(expected)-actual), 1e-6*self.height, "m", "world",
                       ["arm_"+side if start == "humerus" else "leg_"+side])
        anatomical = measure_pose(self.model.profile, self.model.mobility, frames, beat,
                                  solution["actions"], root)
        for check in anatomical["checks"]:
            name = check["id"]
            if not (name.startswith(("knee.L.", "knee.R.", "patella.L.", "patella.R.",
                                     "shoulder.L.", "shoulder.R.")) and
                    name.endswith(("dependent_twist", "rollback", "tracking", "rotation", "intent", "coupling"))):
                continue
            side = "L" if ".L." in name else "R"
            record("anatomy."+name, "anatomical-coupling", side, check["expected"], check["measured"],
                   check["residual"], check["tolerance"], check["unit"], "anatomical",
                   ["leg_"+side if name.startswith(("knee.", "patella.")) else "arm_"+side],
                   "anatomical-action")
        balance = static_balance(self.model.profile, mass_observations(self.model.profile, frames),
                                 observed, self.contacts)
        for name, variant in balance["variants"].items():
            minimum = .010
            value = variant["margin_h"]
            record("stance.balance."+name, "static-support-margin", "bilateral", minimum, value,
                   max(0, minimum-value), 0, "H", "world", ["pelvis", "torso", "leg_L", "leg_R"])
            records[-1].update(allowed_range=[minimum, None], assessment=balance["assessment"],
                               com_m=variant["com_m"])
        lower = balance["perturbation_lower_bound_h"]
        record("stance.balance.perturbation", "static-support-margin", "bilateral", .005, lower,
               max(0, .005-lower), 0, "H", "world", ["pelvis", "torso", "leg_L", "leg_R"])
        records[-1].update(allowed_range=[.005, None], assessment=balance["assessment"])
        return records
