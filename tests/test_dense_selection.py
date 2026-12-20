# SPDX-License-Identifier: Apache-2.0
"""Prepared fixture selection limits independent dense verification."""

import unittest
from unittest.mock import patch

from humanmotionlib.dense_verification import audit_dense, selected_fixtures
from humanmotionlib.validate import load_sources
from test_posture_source import ROOT, example_source


class DenseSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources, _ = load_sources("adult-reference-v1", ROOT)
        cls.definition = example_source()["motion"]
        cls.sources = sources | {"diagnostics": sources["diagnostics"] + [cls.definition]}

    def test_selected_posture_is_independently_verified(self):
        fixture_id = self.definition["id"]
        with patch("humanmotionlib.dense_verification.dense_beats", return_value=[0]):
            report = audit_dense(self.sources, sampling_plans={fixture_id: [{"bpm": 48}]})
        self.assertEqual(report["status"], "pass")
        self.assertEqual([row["fixture"] for row in report["fixtures"]], [fixture_id])
        self.assertTrue(report["fixtures"][0]["observations"][0]["records"])

    def test_legacy_default_and_multiple_selected_fixtures(self):
        legacy = {"diagnostics": [{"id": "b"}, {"id": "a"}, {"id": "c"}]}
        self.assertEqual([x["id"] for x in selected_fixtures(legacy)], ["a", "b", "c"])
        self.assertEqual([x["id"] for x in selected_fixtures(legacy, {"c": [], "a": []})], ["a", "c"])
        for invalid in ({}, {"missing": []}):
            with self.assertRaisesRegex(ValueError, "fixture selection"):
                selected_fixtures(legacy, invalid)
