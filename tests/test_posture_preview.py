# SPDX-License-Identifier: Apache-2.0
"""Focused checks for private preview inventory and the public replay boundary."""

from copy import deepcopy
from fractions import Fraction
import importlib.util
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


def preview_module():
    path = Path(__file__).resolve().parents[1] / "tools" / "posture_preview.py"
    spec = importlib.util.spec_from_file_location("posture_preview_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PreviewBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.preview = preview_module()

    def test_inventory_rejects_missing_or_reordered_samples(self):
        samples = []
        for fixture, beats in sorted(((self.preview.PRIMARY, [Fraction(i, 7) for i in range(29)]),
                                      (self.preview.BASELINE, [Fraction(i) for i in range(5)]))):
            for index, beat in enumerate(beats):
                samples.append({"fixture": fixture, "frame_id": index, "id": f"{fixture}/{index:05d}",
                                "beat": {"numerator": beat.numerator, "denominator": beat.denominator}})
        payload = {"format": self.preview.FORMAT, "characters": list(self.preview.CHARACTERS),
                   "views": list(self.preview.VIEWS), "bpm": 48,
                   "scene_payload": {"sources": {"profile": {"stature_m": 1.7}}, "samples": samples}}
        self.preview.validate_inventory(payload)
        invalid = deepcopy(payload)
        invalid["scene_payload"]["samples"].pop()
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.preview.validate_inventory(invalid)
        invalid = deepcopy(payload)
        invalid["scene_payload"]["samples"].reverse()
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.preview.validate_inventory(invalid)

    def test_public_render_rejects_preview_before_backend(self):
        from humanmotionlib.api import GenerationError, render

        with TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            source = workspace / "build" / "preview_r1_dev_try-1_input" / "preview.json"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({"format": self.preview.FORMAT}))
            with patch("humanmotionlib.api.inspect_blender", create=True) as probe:
                with self.assertRaises(GenerationError) as raised:
                    render(source, workspace=workspace, output="build/preview_r1_dev_try-1_render")
            self.assertEqual(raised.exception.code, "input-integrity")
            probe.assert_not_called()
            self.assertFalse((workspace / "build" / "preview_r1_dev_try-1_render").exists())

    def test_transport_rejects_changed_payload_and_package(self):
        from humanmotionlib.prepared import seal, content_hash

        samples = []
        for fixture, beats in sorted(((self.preview.PRIMARY, [Fraction(i, 7) for i in range(29)]),
                                      (self.preview.BASELINE, [Fraction(i) for i in range(5)]))):
            for index, beat in enumerate(beats):
                samples.append({"fixture": fixture, "frame_id": index, "id": f"{fixture}/{index:05d}",
                                "beat": {"numerator": beat.numerator, "denominator": beat.denominator}})
        package = {"version": "test", "manifest_sha256": "a" * 64, "implementation": {}}
        scene = seal({"format": "hml-posture-preview-scene/v1", "package_identity": package,
                      "sources": {"profile": {"stature_m": 1.7}}, "samples": samples})
        request = {"prepared_sha256": scene["content_sha256"],
                   "character_ids": list(self.preview.CHARACTERS), "package_identity": package,
                   "backend_contract": {}, "native_midpoint_samples": []}
        request["render_identity"] = content_hash(request)
        payload = seal({"format": self.preview.FORMAT, "characters": list(self.preview.CHARACTERS),
                        "views": list(self.preview.VIEWS), "bpm": 48, "scene_payload": scene,
                        "wheel_identity": {"manifest_sha256": "a" * 64, "version": "test"},
                        "character_request": request})
        with patch("humanmotionlib.package_resources.verify_runtime_integrity", return_value=package), \
             patch("humanmotionlib.package_resources.manifest_sha256", return_value="a" * 64), \
             patch("humanmotionlib.runtime.backend_contract", return_value={}):
            self.preview.verify_transport(payload, payload["content_sha256"])
            altered = deepcopy(payload)
            altered["bpm"] = 49
            with self.assertRaisesRegex(ValueError, "identity"):
                self.preview.verify_transport(altered, payload["content_sha256"])
            altered = deepcopy(payload)
            altered["wheel_identity"]["version"] = "other"
            altered = seal(altered)
            with self.assertRaisesRegex(ValueError, "package identity"):
                self.preview.verify_transport(altered, altered["content_sha256"])

    def test_wheel_binding_checks_implementation_and_resources(self):
        digest = lambda value: hashlib.sha256(value).hexdigest()
        manifest_bytes = b"manifest"
        manifest = {"version": "test", "resources": {"schema/example.json": digest(b"schema")},
                    "implementation": {"humanmotionlib/example.py": digest(b"implementation")}}
        with TemporaryDirectory() as temporary:
            wheel = Path(temporary) / "candidate.whl"

            def write_wheel(implementation):
                with ZipFile(wheel, "w") as archive:
                    archive.writestr("humanmotionlib/resources/runtime-manifest.json", manifest_bytes)
                    archive.writestr("humanmotionlib/resources/schema/example.json", b"schema")
                    archive.writestr("humanmotionlib/example.py", implementation)

            with patch("humanmotionlib.package_resources.verify_runtime_integrity", return_value=manifest), \
                 patch("humanmotionlib.package_resources.manifest_sha256", return_value=digest(manifest_bytes)):
                write_wheel(b"implementation")
                self.assertEqual(self.preview.verify_wheel(wheel)["wheel_sha256"], digest(wheel.read_bytes()))
                write_wheel(b"changed")
                with self.assertRaisesRegex(ValueError, "implementation mismatch"):
                    self.preview.verify_wheel(wheel)

    def test_launcher_supervises_and_checks_completion(self):
        from humanmotionlib.prepared import seal

        samples = [{"id": f"fixture/{i:05d}", "fixture": "fixture", "frame_id": i,
                    "beat": {"numerator": i, "denominator": 1}} for i in range(34)]
        scene = {"samples": samples}
        payload = seal({"wheel_identity": {"version": "test"}, "scene_payload": scene})
        with TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            source = workspace / "build" / "preview_r1_dev_try-1_input" / "preview.json"
            output = workspace / "build" / "preview_r1_dev_try-1_render"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps(payload))

            def supervised(command, **kwargs):
                self.assertIn("--factory-startup", command)
                self.assertIn("--python-exit-code", command)
                self.assertEqual(kwargs["source_sha256"], payload["content_sha256"])
                self.assertEqual(len(kwargs["expected_outputs"]), 205)
                records = []
                for sample in samples:
                    for character in self.preview.CHARACTERS:
                        prefix = Path() if character == "skeleton" else Path(character)
                        for view in self.preview.VIEWS:
                            relative = Path("frames") / prefix / "fixture" / view / f"{sample['frame_id']:05d}.png"
                            path = output / relative
                            path.parent.mkdir(parents=True, exist_ok=True)
                            path.write_bytes(b"test image")
                            records.append({"sample_id": sample["id"], "beat": sample["beat"],
                                            "character": character, "view": view, "path": str(relative),
                                            "sha256": hashlib.sha256(b"test image").hexdigest()})
                (output / "preview-manifest.json").write_text(json.dumps({
                    "preview_sha256": payload["content_sha256"], "image_count": 204, "images": records}))
                return {"phases": [{"phase": "script_complete", "preview_sha256": payload["content_sha256"]}]}

            with patch.object(self.preview, "verify_transport", return_value=(scene, {})), \
                 patch.object(self.preview, "verify_wheel", return_value={"version": "test"}), \
                 patch("humanmotionlib.runtime.inspect_blender",
                       return_value={"receipt": {"executable": "blender"}}), \
                 patch("humanmotionlib.runtime.invocation", side_effect=supervised) as invocation:
                self.preview.launch(source, output, "candidate.whl", workspace)
                invocation.assert_called_once()
            failed_output = workspace / "build" / "preview_r1_dev_try-2_render"
            with patch.object(self.preview, "verify_transport", return_value=(scene, {})), \
                 patch.object(self.preview, "verify_wheel", return_value={"version": "test"}), \
                 patch("humanmotionlib.runtime.inspect_blender",
                       return_value={"receipt": {"executable": "blender"}}), \
                 patch("humanmotionlib.runtime.invocation", return_value={"phases": []}), \
                 patch("humanmotionlib.runtime.update_receipt") as update:
                with self.assertRaisesRegex(ValueError, "completion identity"):
                    self.preview.launch(source, failed_output, "candidate.whl", workspace)
                update.assert_called_once()


if __name__ == "__main__":
    unittest.main()
