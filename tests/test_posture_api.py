# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from dataclasses import replace
from fractions import Fraction

from humanmotionlib.api import PoseSample, GenerationError, _translate_error
from humanmotionlib.source_validation import SourceValidationError


class PostureApiTests(unittest.TestCase):
    def test_optional_evidence_is_detached_and_omitted_for_v1(self):
        sample = PoseSample("sample", "motion", Fraction(1), {"knee": 30}, {},
                            {}, (), {}, ())
        self.assertNotIn("requested_actions", sample.to_dict())
        self.assertNotIn("posture_constraints", sample.to_dict())
        posture = replace(sample, requested_actions={"pelvis.pitch": 5},
                          posture_constraints=({"requested": [0, 1, 0], "measured": [0, 1, 0]},))
        projected = posture.to_dict()
        json.dumps(projected)
        projected["posture_constraints"][0]["measured"][1] = 0
        self.assertEqual(posture.posture_constraints[0]["measured"], [0, 1, 0])

    def test_error_details_are_detached(self):
        details = {"reason": "unreachable-target", "requested": [1, 2]}
        error = GenerationError("source-validation", "prepare", "failed", details=details)
        details["requested"][0] = 9
        error.to_dict()["details"]["requested"][1] = 9
        self.assertEqual(error.details["requested"], [1, 2])

    def test_source_error_preserves_structured_constraint_details(self):
        source_error = SourceValidationError("constraint failed")
        source_error.consumer_details = {
            "source_id": "trial", "field": "posture.constraints",
            "reason": "required-constraint-violation", "constraint": "depth",
            "beat": 2.5, "exact_beat": {"numerator": 5, "denominator": 2},
            "requested": 60, "measured": 58, "residual": 2, "tolerance": .1,
            "value_unit": "degrees", "residual_unit": "degrees",
        }
        error = _translate_error(source_error, "prepare")
        self.assertEqual(error.code, "source-validation")
        self.assertEqual(error.details, source_error.consumer_details)
        source_error.consumer_details["exact_beat"]["numerator"] = 0
        self.assertEqual(error.details["exact_beat"]["numerator"], 5)
