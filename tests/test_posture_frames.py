# SPDX-License-Identifier: Apache-2.0
"""Focused stance and direction reference controls."""
from copy import deepcopy
import math
import unittest

from humanmotionlib import math3d as m
from humanmotionlib.kinematics import KinematicModel
from humanmotionlib.posture import PostureFailure, PostureSolver, angle, direction_between
from humanmotionlib.validate import load_sources
from test_posture_source import ROOT, example_source


class PostureFrameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources, _ = load_sources("adult-reference-v1", ROOT)
        cls.model = KinematicModel(sources["profile"], sources["mobility"])

    def standing(self):
        motion = example_source()["motion"]
        motion["tracks"] = []
        motion["posture"]["stance"]["width"] = {"kind": "preset", "value": "hip_width"}
        motion["posture"]["stance"]["toe_out_deg"] = {"L": 0, "R": 0}
        motion["posture"]["constraints"][2]["keys"] = [{"beat": 0, "value": 0}]
        return motion

    def test_widths_and_signed_heading(self):
        for width in ("feet_together", "hip_width", "shoulder_width", "wide"):
            motion = self.standing()
            motion["posture"]["stance"]["width"]["value"] = width
            solver = PostureSolver(self.model, motion)
            result = solver.solve(0)
            self.assertTrue(all(r["status"] == "pass" for r in result["posture_constraints"]))
        motion = self.standing()
        motion["posture"]["stance"]["toe_out_deg"] = {"L": 6, "R": 12}
        result = PostureSolver(self.model, motion).solve(0)
        headings = {r["side"]: r["measured"] for r in result["posture_constraints"]
                    if r["kind"] == "foot-heading"}
        self.assertAlmostEqual(headings["L"], 6)
        self.assertAlmostEqual(headings["R"], 12)
        motion["posture"]["stance"]["width"] = {"kind": "absolute-m", "value": 0}
        with self.assertRaises(PostureFailure):
            PostureSolver(self.model, motion)

    def test_reference_frames_and_causality(self):
        motion = self.standing()
        motion["tracks"] = [{"channel": "lumbar.flexion", "easing": "ease_in_out",
                             "keys": [{"beat": b, "value": v} for b, v in enumerate((0, 20, 0))]}]
        motion["duration_beats"] = 2
        for frame in ("world", "initial", "torso", "previous_key_pose"):
            candidate = deepcopy(motion)
            arm = candidate["posture"]["constraints"][0]
            arm["frame"] = frame
            arm["keys"] = [{"beat": b, "value": "forward"} for b in range(3)]
            result = PostureSolver(self.model, candidate).solve(1)
            records = [r for r in result["posture_constraints"] if r["kind"] == "arm_direction"]
            self.assertEqual(len(records), 2)
            self.assertTrue(all(r["status"] == "pass" for r in records))
            if frame == "torso":
                self.assertGreater(abs(records[0]["measured"][2]), .3)
            if frame == "world":
                self.assertAlmostEqual(records[0]["measured"][2], 0)
        keys = [{"beat": 0, "value": [0, 1, 0]}, {"beat": 1, "value": [0, -1, 0]}]
        with self.assertRaises(PostureFailure):
            direction_between(keys, .5, "linear", lambda index, value: value)

    def test_overhead_operating_range(self):
        motion = self.standing()
        motion["posture"]["constraints"][0]["keys"][0]["value"] = "overhead"
        with self.assertRaises(PostureFailure) as failure:
            PostureSolver(self.model, motion).solve(0)
        self.assertEqual(failure.exception.consumer_details["reason"], "unreachable-target")
        motion["tracks"] = [{"channel": "thoracic.flexion", "easing": "linear",
                             "keys": [{"beat": 0, "value": -15}]}]
        result = PostureSolver(self.model, motion).solve(0)
        self.assertAlmostEqual(result["actions"]["shoulder.R.elevation"], 165)

    def test_width_units_yaw_and_signed_toes(self):
        motion = self.standing()
        motion["posture"]["stance"]["width"] = {
            "kind": "anatomical-ratio", "relative_to": "hip_width", "value": 1.2}
        motion["posture"]["stance"]["toe_out_deg"] = {"L": -3, "R": 6}
        motion["world_root"]["orientation"] = [math.cos(math.pi/8), 0, 0, math.sin(math.pi/8)]
        motion["world_root"]["translation_m"] = [.2, -.1, 0]
        motion["posture"]["constraints"][0]["frame"] = "initial"
        solver = PostureSolver(self.model, motion)
        self.assertAlmostEqual(solver.width, 1.2*.110*self.model.height)
        result = solver.solve(0)
        headings = {r["side"]: r["measured"] for r in result["posture_constraints"]
                    if r["kind"] == "foot-heading"}
        self.assertAlmostEqual(headings["L"], -3)
        self.assertAlmostEqual(headings["R"], 6)
        motion["posture"]["stance"]["width"] = {"kind": "absolute-m", "value": .23}
        self.assertEqual(PostureSolver(self.model, motion).width, .23)

    def test_previous_key_uses_authored_time(self):
        keys = [{"beat": 0, "value": [0, 1, 0]}, {"beat": 1, "value": [0, 1, 0]},
                {"beat": 2, "value": [0, 1, 0]}]
        def transform(index, value):
            return m.mv(m.rx(max(0, index-1)*20), value)
        first = direction_between(keys, .5, "linear", transform)
        second = direction_between(keys, 1.5, "linear", transform)
        self.assertAlmostEqual(angle(first, [0, 1, 0]), 0)
        self.assertAlmostEqual(angle(second, [0, 1, 0]), 10)

    def test_independent_arms_and_fixed_ankle_failure(self):
        motion = self.standing()
        arms = motion["posture"]["constraints"][0]
        arms["side"] = "L"
        arms["keys"] = [{"beat": 0, "value": [0, 1, 0]}]
        motion["posture"]["constraints"].append(
            {"id": "right-side", "kind": "arm_direction", "side": "R", "frame": "world",
             "easing": "linear", "keys": [{"beat": 0, "value": "side"}]})
        result = PostureSolver(self.model, motion).solve(0)
        directions = {r["side"]: r["measured"] for r in result["posture_constraints"]
                      if r["kind"] == "arm_direction"}
        self.assertLess(angle(directions["L"], [0, 1, 0]), .5)
        self.assertLess(angle(directions["R"], [1, 0, 0]), .5)
        solver = PostureSolver(self.model, self.standing())
        with self.assertRaises(PostureFailure) as failure:
            solver.reduced_legs({"L": 0, "R": 100}, {"L": 0, "R": 0}, {"L", "R"}, m.I)
        self.assertEqual(failure.exception.consumer_details["reason"], "solver-exhausted")

    def test_stance_failure_evidence(self):
        motion = self.standing()
        motion["posture"]["stance"]["width"] = {"kind": "absolute-m", "value": 0}
        with self.assertRaises(PostureFailure) as overlap:
            PostureSolver(self.model, motion)
        details = overlap.exception.consumer_details
        self.assertEqual(details["constraint"], "stance.foot-clearance")
        self.assertEqual(details["requested"]["width_m"], 0)
        solver = PostureSolver(self.model, self.standing())
        with self.assertRaises(PostureFailure) as unreachable:
            solver.knee_action("R", 200)
        details = unreachable.exception.consumer_details
        self.assertEqual(details["reason"], "unreachable-target")
        self.assertEqual(details["requested"], 200)
        self.assertLess(details["allowed_range"][1], 200)
        self.assertEqual(details["value_unit"], "degrees")
        ankles = {"L": 0, "R": 0}
        with self.assertRaises(PostureFailure) as exhausted:
            solver.reduced_legs({"L": 0, "R": 100}, ankles, {"L", "R"}, m.I)
        details = exhausted.exception.consumer_details
        self.assertEqual(ankles, {"L": 0, "R": 0})
        self.assertEqual(details["reason"], "solver-exhausted")
        self.assertGreater(max(abs(v) for v in details["residual"]), 1e-9)
        self.assertEqual(details["residual_unit"], "H")

    def test_direction_poles_and_explicit_interpolation(self):
        motion = self.standing()
        arm = motion["posture"]["constraints"][0]
        arm["keys"] = [{"beat": 0, "value": "down"}]
        result = PostureSolver(self.model, motion).solve(0)
        for side in ("L", "R"):
            self.assertAlmostEqual(result["actions"][f"shoulder.{side}.elevation"], 0)
            self.assertAlmostEqual(result["actions"][f"shoulder.{side}.plane"], 0)
        arm["keys"] = [{"beat": 0, "value": [0, 1, 0]},
                       {"beat": 2, "value": [1, 0, 0]}]
        arm["side"] = "R"
        result = PostureSolver(self.model, motion).solve(1)
        record = next(r for r in result["posture_constraints"] if r["kind"] == "arm_direction")
        self.assertLess(angle(record["measured"], [math.sqrt(.5), math.sqrt(.5), 0]), .5)
        arm["keys"][1]["value"] = [0, -1, 0]
        with self.assertRaises(PostureFailure) as antipodal:
            PostureSolver(self.model, motion).solve(1)
        self.assertEqual(antipodal.exception.consumer_details["reason"], "unresolved-reference")
