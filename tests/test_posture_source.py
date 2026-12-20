# SPDX-License-Identifier: Apache-2.0
"""Focused offline checks for the authored posture source boundary."""

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from humanmotionlib.consumer_motion import posture_ownership, resolve_consumer_document
from humanmotionlib.source_validation import SourceValidationError, validate_document
from humanmotionlib.validate import load_sources


ROOT = Path(__file__).resolve().parents[1]


def example_source():
    guide = (ROOT / "docs/usage.md").read_text()
    example = guide.split("def posture_squat_source(", 1)[1].split("\n```", 1)[0]
    namespace = {}
    exec("def posture_squat_source(" + example, namespace)
    return namespace["posture_squat_source"](60)


class PostureSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources, _ = load_sources("adult-reference-v1", ROOT)

    def test_trial_a_schema_and_ownership(self):
        document = example_source()
        original = deepcopy(document)
        validate_document(document, "consumer-posture", ROOT)
        motion = document["motion"]
        writers = posture_ownership(motion, self.sources)
        self.assertEqual(writers["knee.L.flexion"], "depth")
        self.assertEqual(writers["shoulder.R.elevation"], "arms-forward")
        self.assertEqual(writers["ankle.L.dorsiflexion"], "track")
        self.assertEqual([key["value"] for key in motion["posture"]["constraints"][2]["keys"]],
                         [0, 30, 60, 30, 0])
        from humanmotionlib.consumer_motion import delivered_count
        self.assertEqual(delivered_count(motion, (48,)), 29)
        self.assertEqual(document, original)
        self.assertEqual(document["materials"], [])
        self.assertEqual(motion["rest_policy"]["base_fixture"], "neutral")

    def test_invalid_version_duplicate_writer_and_missing_frame(self):
        document = example_source()
        invalid = deepcopy(document)
        invalid["format"] = "hml-consumer-motion/v3"
        with self.assertRaises(SourceValidationError):
            validate_document(invalid, "consumer-posture", ROOT)
        invalid = deepcopy(document)
        invalid["motion"]["posture"]["constraints"][0].pop("frame")
        with self.assertRaises(SourceValidationError):
            validate_document(invalid, "consumer-posture", ROOT)
        invalid = deepcopy(document)
        invalid["motion"]["tracks"].append({
            "channel": "knee.L.flexion", "easing": "linear",
            "keys": [{"beat": 0, "value": 0}],
        })
        with self.assertRaisesRegex(SourceValidationError, "already owned"):
            posture_ownership(invalid["motion"], self.sources)

    def test_matched_v1_baseline_and_schema_registration(self):
        from hml_build_backend import _canonical_resources
        from humanmotionlib.consumer_motion import validate_resolved_motion

        guide = (ROOT / "docs/usage.md").read_text()
        example = guide.split("def shallow_squat_source(", 1)[1].split("\nfor attempt,", 1)[0]
        namespace = {}
        exec("def shallow_squat_source(" + example, namespace)
        baseline = namespace["shallow_squat_source"](60)
        validate_document(baseline, "consumer-motion", ROOT)
        from humanmotionlib.consumer_motion import _variant
        base = next(item for item in self.sources["diagnostics"] if item["id"] == "squat")
        resolved = _variant(base, baseline["motion"])
        with patch("humanmotionlib.consumer_motion.validate_document",
                   side_effect=lambda value, name: validate_document(value, name, ROOT)):
            validate_resolved_motion(resolved, self.sources, stature_m=1.7, bpms=(48,))
        self.assertEqual(len(resolved["tracks"]), len(base["tracks"]))
        self.assertIn("schema/consumer-posture.schema.json", _canonical_resources(ROOT))

    def test_resolution_is_detached(self):
        document = example_source()
        original = deepcopy(document)
        def local_validate(value, name):
            return validate_document(value, name, ROOT)
        with patch("humanmotionlib.consumer_motion.validate_document", side_effect=local_validate), \
             patch("humanmotionlib.consumer_motion.read_text",
                   side_effect=lambda path: (ROOT / path).read_text()):
            result = resolve_consumer_document(
                document, "adult-reference-v1", self.sources,
                {"rig/diagnostics/neutral.yaml": "0" * 64},
                stature_m=1.7, bpms=(48,))
        self.assertEqual(result["resolved"], document["motion"])
        self.assertEqual(result["delivered_count"], 29)
        self.assertEqual(result["snapshot"]["base_lineage"][0]["id"], "neutral")
        result["resolved"]["tracks"][0]["keys"][0]["value"] = 999
        self.assertEqual(document, original)
