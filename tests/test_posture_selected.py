# SPDX-License-Identifier: Apache-2.0
"""Bounded Trial A and matched baseline checks for the development preview."""

from fractions import Fraction
import unittest

from humanmotionlib.consumer_motion import _variant
from humanmotionlib.diagnostics import DiagnosticEvaluator
from humanmotionlib.kinematics import KinematicModel
from humanmotionlib.posture import PostureSolver, angle, validate_selected_baseline
from humanmotionlib import math3d as m
from humanmotionlib.validate import load_sources
from test_posture_source import ROOT, example_source


class SelectedPostureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources, _ = load_sources("adult-reference-v1", ROOT)

    def test_standing_landmarks_and_trial_a(self):
        model = KinematicModel(self.sources["profile"], self.sources["mobility"])
        solver = PostureSolver(model, example_source()["motion"])
        self.assertAlmostEqual(solver.width, .210 * model.height)
        self.assertEqual(sum(len(c["anchors"]) for c in solver.contacts), 6)
        for contact in solver.contacts:
            for target in contact["targets_m"]:
                self.assertLessEqual(abs(target[2]), 1e-4 * model.height)
        for index in range(29):
            result = solver.solve(Fraction(index, 7))
            self.assertTrue(all(c["status"] == "pass" for c in result["posture_constraints"]))
            for side in ("L", "R"):
                frames = result["frames"]
                thigh = m.sub(frames["knee."+side]["position_m"], frames["femur."+side]["position_m"])
                shank = m.sub(frames["talus."+side]["position_m"], frames["knee."+side]["position_m"])
                target = next(c for c in result["posture_constraints"]
                              if c["constraint_id"] == "depth" and c["side"] == side)
                self.assertLessEqual(abs(angle(thigh, shank) - target["requested"]), .1)
        bottom = solver.solve(2)
        self.assertGreater(bottom["actions"]["knee.R.flexion"], 60)
        self.assertLess(bottom["actions"]["knee.R.flexion"], 61)

    def test_matched_baseline_counts(self):
        guide = (ROOT / "docs/usage.md").read_text()
        example = guide.split("def shallow_squat_source(", 1)[1].split("\nfor attempt,", 1)[0]
        namespace = {}
        exec("def shallow_squat_source(" + example, namespace)
        source = namespace["shallow_squat_source"](60)
        base = next(f for f in self.sources["diagnostics"] if f["id"] == "squat")
        resolved = _variant(base, source["motion"])
        sources = self.sources | {"diagnostics": self.sources["diagnostics"] + [resolved]}
        evaluator = DiagnosticEvaluator(sources)
        for beat in range(5):
            result = evaluator.evaluate(resolved["id"], beat)
            validate_selected_baseline(evaluator.model, result, beat)
            self.assertEqual(len(result["contacts"]), 2)
            self.assertTrue(all(frame["position_m"][2] >= -1e-4 * evaluator.height
                                for frame in result["frames"].values()))
