# SPDX-License-Identifier: Apache-2.0
"""Small synthetic review media and inventory controls."""

from fractions import Fraction
import hashlib
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw
from tools.posture_review import assemble, checked_images, validate_links


class PostureReviewTests(unittest.TestCase):
    def test_inventory_media_and_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "sources"
            root.mkdir()
            entries, keys = [], []
            for beat in range(4):
                path = root / f"{beat}.png"
                image = Image.new("RGB", (48, 48), "white")
                position = (beat % 3) * 8
                ImageDraw.Draw(image).rectangle((position, 8, position + 5, 30), fill="black")
                image.save(path)
                key = ["trial", "skeleton", "front", str(beat)]
                keys.append(key)
                entries.append(dict(zip(("fixture", "character", "view", "beat"), key),
                                    path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            manifest = {
                "root": str(root), "images": entries, "expected": keys,
                "media": [
                    {"kind": "comparison", "path": "comparison.png",
                     "samples": keys[:2] + keys[:2], "beats": [0, 1]},
                    {"kind": "overlay", "path": "overlay.png", "samples": keys[:3]},
                    {"kind": "gif", "path": "motion.gif", "samples": keys,
                     "interval": "1/5"},
                ],
                "residuals": [{"constraint_id": "width", "measured": 0.3, "beat": "1"}],
            }
            output = Path(temporary) / "review"
            assemble(manifest, output)
            self.assertIn('"status": "pass"', (output / "timing.json").read_text())
            self.assertTrue((output / "residuals.csv").is_file())
            with self.assertRaises(ValueError):
                assemble(manifest, output)
            with self.assertRaises(ValueError):
                validate_links(output, ["../sources/0.png"])
            with self.assertRaises(ValueError):
                checked_images(root, entries[:-1], [
                    ("trial", "skeleton", "front", Fraction(i)) for i in range(4)])
            (root / "0.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                assemble(manifest, Path(temporary) / "fresh")
