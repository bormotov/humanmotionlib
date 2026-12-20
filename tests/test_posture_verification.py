# SPDX-License-Identifier: Apache-2.0
"""Small independent posture evidence controls."""

from copy import deepcopy
import unittest

from humanmotionlib.diagnostics import DiagnosticEvaluator
from humanmotionlib.posture_verification import verify_posture_records
from humanmotionlib.validate import load_sources
from test_posture_source import ROOT, example_source


class PostureVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sources, _ = load_sources("adult-reference-v1", ROOT)
        cls.definition = example_source()["motion"]
        cls.evaluator = DiagnosticEvaluator(sources | {"diagnostics": sources["diagnostics"] + [cls.definition]})

    def test_independent_measurements_and_forgery(self):
        evaluator = self.evaluator
        definition = self.definition
        solved = evaluator.evaluate(definition["id"], 1.5)
        pose_at = lambda beat: evaluator.evaluate(definition["id"], beat)
        self.assertEqual(verify_posture_records(evaluator.model, definition, solved, 1.5, pose_at), [])
        forged = deepcopy(solved)
        record = next(r for r in forged["posture_constraints"] if r["constraint_id"] == "depth")
        record["measured"] = record["requested"] + 10
        self.assertTrue(verify_posture_records(evaluator.model, definition, forged, 1.5, pose_at))
        missing = deepcopy(solved)
        missing["posture_constraints"].pop(0)
        self.assertTrue(verify_posture_records(evaluator.model, definition, missing, 1.5, pose_at))

    def test_moved_anchor_and_mass_evidence(self):
        evaluator = self.evaluator
        definition = self.definition
        solved = evaluator.evaluate(definition["id"], 2)
        pose_at = lambda beat: evaluator.evaluate(definition["id"], beat)
        for identifier in ("stance.contact.heel.L", "stance.balance.reference"):
            forged = deepcopy(solved)
            record = next(r for r in forged["posture_constraints"] if r["constraint_id"] == identifier)
            record["measured"] = [0, 0, 1] if isinstance(record["measured"], (list, tuple)) else -1
            self.assertTrue(verify_posture_records(evaluator.model, definition, forged, 2, pose_at))

    def test_disabled_shoulder_coupling(self):
        from humanmotionlib import math3d as m

        evaluator = self.evaluator
        definition = self.definition
        solved = deepcopy(evaluator.evaluate(definition["id"], 2))
        solved["frames"]["scapula.R"]["rotation"] = m.mm(m.rx(25), solved["frames"]["scapula.R"]["rotation"])
        failures = verify_posture_records(evaluator.model, definition, solved, 2,
                                          lambda beat: evaluator.evaluate(definition["id"], beat))
        self.assertTrue(any(f["code"] == "posture-anatomy" for f in failures))

    def test_nonfinite_surface_is_rejected(self):
        from humanmotionlib.character_verification import _audit_surface_sample

        components = [{"id": "foot.L", "vertices_m": [[float("nan"), 0, 0]],
                       "vertex_ids": ["vertex"], "faces": []}]
        with self.assertRaisesRegex(ValueError, "non-finite"):
            _audit_surface_sample({}, {"frames": {}, "contacts": []}, [], {}, 1.7,
                                  posed_components=components)

    def test_changed_mass_profile_is_rejected(self):
        from copy import copy

        evaluator = self.evaluator
        model = copy(evaluator.model)
        model.profile = deepcopy(model.profile)
        model.profile["mass_model"]["segments"][0]["weight_kg"] += 1
        solved = evaluator.evaluate(self.definition["id"], 2)
        with self.assertRaisesRegex(ValueError, "mass coefficient"):
            verify_posture_records(model, self.definition, solved, 2,
                                   lambda beat: evaluator.evaluate(self.definition["id"], beat))

    def test_missing_native_interior_is_rejected(self):
        from humanmotionlib.character_midpoints import expected_midpoint_inventory, validate_native_midpoint_samples

        fixture = self.definition["id"]
        prepared = {"sources": {"diagnostics": [self.definition]},
                    "samples": [{"fixture": fixture, "beat": {"numerator": n, "denominator": 1}}
                                for n in range(5)]}
        inventory = expected_midpoint_inventory(prepared)
        self.assertEqual(inventory, [(fixture, n+.5) for n in range(4)])
        with self.assertRaisesRegex(ValueError, "inventory count"):
            validate_native_midpoint_samples(prepared, [])

    def test_moved_actual_anchor_is_rejected(self):
        evaluator = self.evaluator
        solved = deepcopy(evaluator.evaluate(self.definition["id"], 2))
        from humanmotionlib.contacts import attachments
        carrier = attachments(evaluator.model.profile, solved["frames"])["contact.heel.L"]["structure"]
        solved["frames"][carrier]["position_m"][0] += .01
        failures = verify_posture_records(evaluator.model, self.definition, solved, 2,
                                          lambda beat: evaluator.evaluate(self.definition["id"], beat))
        self.assertTrue(any(f.get("constraint") == "stance.contact.heel.L" for f in failures))

    def test_metadata_and_extra_records_are_rejected(self):
        evaluator = self.evaluator
        solved = evaluator.evaluate(self.definition["id"], 2)
        pose_at = lambda beat: evaluator.evaluate(self.definition["id"], beat)
        for field, value in (("value_unit", "mm"), ("tolerance", 100),
                             ("body_groups", ["head_neck"]), ("comparison_frame", "torso")):
            forged = deepcopy(solved)
            record = next(r for r in forged["posture_constraints"] if r["constraint_id"] == "stance.width")
            record[field] = value
            self.assertTrue(verify_posture_records(evaluator.model, self.definition, forged, 2, pose_at))
        forged = deepcopy(solved)
        forged["posture_constraints"].append(forged["posture_constraints"][0] | {"constraint_id": "extra"})
        self.assertTrue(verify_posture_records(evaluator.model, self.definition, forged, 2, pose_at))

    def test_benchmark_loop_and_native_midpoint(self):
        from humanmotionlib.posture_verification import verify_benchmark_loop
        from humanmotionlib.character_verification import _verify_posture_native_midpoints
        evaluator = self.evaluator
        definition = self.definition
        pose_at = lambda beat: evaluator.evaluate(definition["id"], beat)
        self.assertEqual(verify_benchmark_loop(definition, pose_at, evaluator.height), [])

        def altered(beat):
            solved = deepcopy(pose_at(beat))
            if beat == definition["duration_beats"]:
                solved["frames"]["pelvis"]["position_m"][0] += .1
            return solved

        self.assertTrue(verify_benchmark_loop(definition, altered, evaluator.height))
        sources, _ = load_sources("adult-reference-v1", ROOT)
        prepared = {"sources": sources | {"diagnostics": [definition]},
                    "samples": [{"id": f"{definition['id']}/{n:05d}", "fixture": definition["id"],
                                 "beat": {"numerator": n, "denominator": 1}}
                                for n in range(5)]}
        self.assertEqual(_verify_posture_native_midpoints(prepared, {"dense_samples": []})["status"], "fail")
        rows = [{"id": f"{definition['id']}/native-midpoint/{n:05d}",
                 "frames": pose_at(n+.5)["frames"]} for n in range(4)]
        self.assertEqual(_verify_posture_native_midpoints(prepared, {"dense_samples": rows})["status"], "fail")
        active = {body["id"] for body in sources["profile"]["structures"]
                  if body["representation"] != "omitted"}
        for row in rows:
            row["frames"] = {key: frame for key, frame in row["frames"].items() if key in active}
        # The synthetic records exercise native carrier and posture checks. Backend
        # geometry has its own independent tests and is absent from these records.
        from unittest.mock import patch
        with patch("humanmotionlib.backend_measurements.verify_backend", return_value={"status": "pass"}), \
             patch("humanmotionlib.verify_skeleton.verify_transforms", return_value={}):
            self.assertEqual(_verify_posture_native_midpoints(
                prepared, {"metadata": {}, "dense_samples": rows})["status"], "pass")
        rows[0] = deepcopy(rows[0])
        rows[0]["frames"]["pelvis"]["position_m"][0] += .1
        self.assertEqual(_verify_posture_native_midpoints(
            prepared, {"metadata": {}, "dense_samples": rows})["status"], "fail")
