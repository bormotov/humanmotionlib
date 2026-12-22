# SPDX-License-Identifier: Apache-2.0
"""Small controls for posture acceptance and review utilities."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from tools.posture_acceptance import (
    compare_native_surfaces, compare_preview, decoded_hash, max_difference, stage_guide, verify_host_dense,
)
from tools.posture_review import annotated_view, detail_sheet, validate_final_manifest


class PostureAcceptanceToolTests(unittest.TestCase):
    def test_preview_compares_both_clocks_and_geometry(self):
        from copy import deepcopy
        from fractions import Fraction
        from types import SimpleNamespace

        def rational(value):
            return {"numerator": value.numerator, "denominator": value.denominator}

        samples, selected, animation = [], [], []
        for i in range(29):
            beat = Fraction(i, 7)
            sample = {"id": f"sample/{i}", "fixture": "consumer-posture-squat",
                      "beat": rational(beat), "frame_id": i, "expected_actions": {},
                      "frames": {}, "fk_deltas": {}, "world_root": [], "contacts": [], "guides": {}}
            samples.append({**sample, "seconds": rational(beat / 2)})
            selected.append({**sample, "seconds": rational(beat * Fraction(5, 4))})
            animation.append({"sample_id": sample["id"], "beat": rational(beat), "frame_id": i,
                              "seconds": rational(beat * Fraction(5, 4))})
        timeline = {"bpm": 48, "animation": animation, "static": deepcopy(animation[::7])}
        production = {"primary_bpm": 120, "samples": samples,
                      "sampling": {"consumer-posture-squat": [timeline]}}
        preview = {"bpm": 48, "content_sha256": "preview-id", "scene_payload": {"samples": selected}}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepared = SimpleNamespace(prepared_path=root / "prepared.json")
            preview_path = root / "preview.json"
            preview_path.write_text(json.dumps(preview))
            prepared.prepared_path.write_text(json.dumps(production))
            self.assertEqual(compare_preview(prepared, preview_path)["samples"], 29)
            for field in ("sample_seconds", "animation_seconds", "static_seconds", "geometry"):
                broken = deepcopy(production)
                track = broken["sampling"]["consumer-posture-squat"][0]
                if field == "sample_seconds":
                    broken["samples"][1]["seconds"] = rational(Fraction(1))
                elif field == "geometry":
                    broken["samples"][1]["frames"] = {"changed": True}
                else:
                    track[field.split("_")[0]][1]["seconds"] = rational(Fraction(1))
                prepared.prepared_path.write_text(json.dumps(broken))
                with self.subTest(field=field), self.assertRaises(ValueError):
                    compare_preview(prepared, preview_path)

    def test_independent_host_verifier_uses_sibling_run_and_checks_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            def execute(command, **kwargs):
                self.assertEqual(command[1:4], ["-I", "-m", "humanmotionlib"])
                self.assertIn("--transforms-only", command)
                self.assertIn("--dense", command)
                output = Path(command[command.index("--output") + 1])
                self.assertEqual(output.parent.parent, root / "build")
                self.assertIn("_reviewer_try-2_", output.parent.name)
                output.parent.mkdir(parents=True)
                output.write_text(json.dumps({"status": "pass", "dense": {"status": "pass"}}))
            with patch("tools.posture_acceptance.subprocess.run", side_effect=execute):
                report = verify_host_dense(root, root / "build/input/input.json", "reviewer", 2,
                                           "h150-a-verify")
            self.assertEqual(report["dense_status"], "pass")

    def test_native_surface_repeat_limits(self):
        from copy import deepcopy

        component = {"id": "foot", "vertex_ids": ["v1"], "vertices_m": [[0, 0, 0]],
                     "native_rest_vertices_m": [[0, 0, 0]]}
        sample = {"sample_id": "s", "beat": 0, "components": [component]}
        first = {"reference": {"components": [component]},
                 "evaluated": {"samples": [sample], "dense_samples": [sample]}}
        second = deepcopy(first)
        self.assertEqual(max(compare_native_surfaces(first, second, 1.7).values()), 0)
        second["evaluated"]["dense_samples"][0]["components"][0]["vertices_m"][0][0] = .01
        with self.assertRaises(ValueError):
            compare_native_surfaces(first, second, 1.7)
        second = deepcopy(first)
        second["reference"]["components"][0]["native_rest_vertices_m"][0][0] = .01
        with self.assertRaises(ValueError):
            compare_native_surfaces(first, second, 1.7)

    def test_guide_and_native_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            guide = root / "guide.py"
            stage_guide(Path(__file__).resolve().parents[1] / "docs" / "usage.md", guide)
            namespace = {}
            exec(guide.read_text(), namespace)
            self.assertEqual(namespace["posture_squat_source"](60)["format"],
                             "hml-consumer-motion/v2")
            self.assertEqual(namespace["shallow_squat_source"](60)["format"],
                             "hml-consumer-motion/v1")
            self.assertEqual(max_difference({"x": [1, 2]}, {"x": [1, 3]}), 1)
            with self.assertRaises(ValueError):
                max_difference({"x": [1]}, {"x": [float("nan")]})
            with self.assertRaises(ValueError):
                max_difference({"x": [1]}, {"y": [1]})

    def test_fixed_detail_and_annotation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            Image.new("RGB", (1024, 1024), "white").save(source)
            detail_sheet([source, source], [0], "knees", root / "detail.png")
            annotated_view(source, [{"pixel": [400, 600], "constraint_id": "knee",
                                     "measured": 30, "value_unit": "degrees"}],
                           root / "annotated.png")
            self.assertNotEqual(decoded_hash(source), decoded_hash(root / "annotated.png"))
            with self.assertRaises(ValueError):
                annotated_view(source, [{"pixel": [1024, 0]}], root / "invalid.png")
            with self.assertRaises((ValueError, KeyError)):
                validate_final_manifest({"scope": "final", "images": [], "media": []})
