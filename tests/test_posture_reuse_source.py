# SPDX-License-Identifier: Apache-2.0
"""Check the documented torso pair and stance authoring boundaries."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import unittest

from humanmotionlib.consumer_motion import delivered_count, posture_ownership
from humanmotionlib.source_validation import SourceValidationError, validate_document
from humanmotionlib.validate import load_sources
from tests.test_posture_source import example_source, ROOT


def torso_source(frame):
    guide = (ROOT / "docs/usage.md").read_text()
    code = guide.split("def torso_reference_source(", 1)[1].split("\n```", 1)[0]
    namespace = {"posture_squat_source": lambda peak: deepcopy(example_source())}
    exec("def torso_reference_source(" + code, namespace)
    return namespace["torso_reference_source"](frame)


class PostureReuseSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources, _ = load_sources("adult-reference-v1", ROOT)

    def test_pair_and_timing(self):
        world, torso = torso_source("world"), torso_source("torso")
        for document in (world, torso):
            validate_document(document, "consumer-posture", ROOT)
            motion = document["motion"]
            self.assertEqual(delivered_count(motion, (60,)), 11)
            self.assertEqual(posture_ownership(motion, self.sources)["shoulder.L.elevation"],
                             "arms-forward")
        torso["motion"]["id"] = world["motion"]["id"]
        torso["motion"]["posture"]["constraints"][0]["frame"] = "world"
        self.assertEqual(world, torso)

    def test_width_and_ownership(self):
        for width in ({"kind": "preset", "value": "feet_together"},
                      {"kind": "preset", "value": "wide"},
                      {"kind": "absolute-m", "value": 0.35},
                      {"kind": "anatomical-ratio", "relative_to": "hip_width", "value": 1.5}):
            document = torso_source("world")
            document["motion"]["posture"]["stance"]["width"] = width
            validate_document(document, "consumer-posture", ROOT)
        motion = torso_source("world")["motion"]
        constraints = motion["posture"]["constraints"]
        right = deepcopy(constraints[0])
        constraints[0]["side"] = "L"
        right.update(id="right-arm", side="R")
        constraints.append(right)
        writers = posture_ownership(motion, self.sources)
        self.assertEqual(writers["shoulder.R.elevation"], "right-arm")
        right["side"] = "bilateral"
        with self.assertRaises(SourceValidationError):
            posture_ownership(motion, self.sources)
        constraints[0].pop("frame")
        with self.assertRaises(SourceValidationError):
            validate_document({"format": "hml-consumer-motion/v2", "materials": [],
                               "motion": motion}, "consumer-posture", ROOT)

    def test_pair_measured_at_peak(self):
        from humanmotionlib.kinematics import KinematicModel
        from humanmotionlib.posture import PostureSolver, angle

        model = KinematicModel(self.sources["profile"], self.sources["mobility"])
        solvers = [PostureSolver(model, torso_source(frame)["motion"])
                   for frame in ("world", "torso")]
        for solver in solvers:
            for index in range(11):
                sample = solver.solve(Fraction(index, 5))
                self.assertTrue(all(record["status"] == "pass"
                                    for record in sample["posture_constraints"]))
        results = [solver.solve(1) for solver in solvers]
        def arm_vector(result, side):
            frames = result["frames"]
            return [a - b for a, b in zip(frames[f"elbow.{side}"]["position_m"],
                                          frames[f"humerus.{side}"]["position_m"])]
        for side in ("L", "R"):
            self.assertAlmostEqual(angle(*(arm_vector(result, side) for result in results)),
                                   20, delta=0.1)
