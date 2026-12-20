# SPDX-License-Identifier: Apache-2.0
"""Selected consumer native evidence retains complete legacy coverage rules."""

from copy import deepcopy
import unittest

from humanmotionlib.character_verification import (
    _consumer_fixture_scope, _fixture_coverage, _required_dense_grid)
from humanmotionlib.posture_preflight import event_grid
from humanmotionlib.sampling import delivered_beats, rational
from humanmotionlib.validate import load_sources
from test_posture_source import ROOT, example_source


class NativeFixtureScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources, _ = load_sources("adult-reference-v1", ROOT)

    def selected(self, version):
        source = deepcopy(example_source()["motion"])
        if version == 1:
            source = deepcopy(next(d for d in self.sources["diagnostics"] if d["id"] == "squat"))
            source["id"] = "consumer-selected-squat-depth"
        identifier = source["id"]
        return {
            "sources": self.sources | {"diagnostics": self.sources["diagnostics"] + [source]},
            "consumer_motion": {"document": {"format": f"hml-consumer-motion/v{version}"},
                                "resolved_definition": source},
            "samples": [{"id": f"{identifier}/{i:05d}", "fixture": identifier, "beat": rational(b)}
                        for i, b in enumerate(delivered_beats(source["duration_beats"], (48,)))],
            "sampling": {identifier: [{"bpm": 48}]},
        }

    def test_selected_posture_and_v1_do_not_claim_bundled_fixtures(self):
        for version in (1, 2):
            with self.subTest(version=version):
                prepared = self.selected(version)
                scope = _consumer_fixture_scope(prepared)
                identifier, = scope
                self.assertEqual(_fixture_coverage(prepared, scope)["status"], "pass")
                self.assertEqual(_fixture_coverage(prepared)["status"], "incomplete")
                grid = _required_dense_grid(prepared, scope)
                self.assertEqual(set(grid), scope)
                if version == 2:
                    definition = prepared["consumer_motion"]["resolved_definition"]
                    self.assertEqual(grid[identifier], [float(b) for b in event_grid(definition, (48,))])

    def test_bad_selection_cannot_pass(self):
        prepared = self.selected(2)
        scope = _consumer_fixture_scope(prepared)
        prepared["sampling"]["neutral"] = [{"bpm": 48}]
        self.assertNotEqual(_fixture_coverage(prepared, scope)["status"], "pass")
        del prepared["sampling"]["neutral"]
        prepared["samples"][0]["fixture"] = "neutral"
        self.assertNotEqual(_fixture_coverage(prepared, scope)["status"], "pass")
        self.assertNotEqual(_fixture_coverage(prepared, {"missing"})["status"], "pass")

    def test_packaged_default_still_requires_all(self):
        prepared = {"sources": self.sources, "samples": [
            {"fixture": d["id"]} for d in self.sources["diagnostics"]]}
        self.assertIsNone(_consumer_fixture_scope(prepared))
        self.assertEqual(_fixture_coverage(prepared)["status"], "pass")
        prepared["samples"].pop()
        self.assertEqual(_fixture_coverage(prepared)["status"], "incomplete")
