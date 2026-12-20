# SPDX-License-Identifier: Apache-2.0
"""Physical v2 placement and mirror controls at different statures."""
from copy import deepcopy
import math
from pathlib import Path
import tempfile
import unittest

from humanmotionlib.api import prepare
from humanmotionlib.mirror import mirror_fixture
from test_posture_source import example_source


class PhysicalRootTests(unittest.TestCase):
    def test_physical_root_and_width(self):
        document = example_source()
        motion = document["motion"]
        motion["duration_beats"] = 1
        motion["tracks"] = []
        motion["world_root"]["translation_m"] = [.2, -.1, 0]
        motion["world_root"]["orientation"] = [math.cos(math.pi/12), 0, 0, math.sin(math.pi/12)]
        motion["posture"]["stance"]["width"] = {"kind": "absolute-m", "value": .25}
        motion["posture"]["stance"]["toe_out_deg"] = {"L": 0, "R": 0}
        for constraint in motion["posture"]["constraints"]:
            constraint["keys"] = [{"beat": 0, "value": "forward" if constraint["kind"] == "arm_direction" else 0}]
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary).resolve()
            (workspace / "build").mkdir()
            for index, height in enumerate((1.50, 1.90)):
                result = prepare(workspace=workspace, output=f"build/physical-root_r1_test_try-{index+1}_prepare/input.json",
                                 motion=document, stature=height, bpms=(60,))
                import json
                payload = json.loads(result.prepared_path.read_text())
                self.assertEqual(payload["sources"]["diagnostics"][-1]["world_root"], motion["world_root"])
                self.assertEqual(payload["consumer_motion"]["derived_posture"]["stance_width_m"], .25)
                for sample in payload["samples"]:
                    self.assertEqual(sample["world_root"], motion["world_root"])

    def test_mirror_unequal_stance(self):
        motion = deepcopy(example_source()["motion"])
        motion["posture"]["stance"]["toe_out_deg"] = {"L": 6, "R": 12}
        mirrored = mirror_fixture(motion)
        self.assertEqual(mirrored["posture"]["stance"]["toe_out_deg"], {"L": 12, "R": 6})
        self.assertEqual(mirror_fixture(mirrored), motion)

    def test_mirror_bilateral_world_side_at_yaw(self):
        from humanmotionlib import math3d as m
        from humanmotionlib.posture import direction

        motion = deepcopy(example_source()["motion"])
        motion["world_root"]["orientation"] = [math.cos(math.pi/12), 0, 0, math.sin(math.pi/12)]
        constraint = next(c for c in motion["posture"]["constraints"] if c["kind"] == "arm_direction")
        constraint.update(side="bilateral", frame="world", keys=[{"beat": 0, "value": "side"}])
        result = mirror_fixture(motion)
        rotation = m.qmatrix(motion["world_root"]["orientation"])
        for side in ("L", "R"):
            mirrored = next(c for c in result["posture"]["constraints"] if c["id"] == constraint["id"]+"-"+side.lower())
            old_side = "R" if side == "L" else "L"
            expected = m.mv(rotation, m.mirror_position(m.mv(m.transpose(rotation), direction("side", old_side))))
            actual = direction(mirrored["keys"][0]["value"], side)
            self.assertLess(m.norm(m.sub(actual, expected)), 1e-10)

    def test_asymmetric_yawed_stance_is_independent_of_evaluation_order(self):
        from humanmotionlib.diagnostics import DiagnosticEvaluator
        from humanmotionlib.posture_verification import verify_posture_records
        from humanmotionlib.validate import load_sources
        from test_posture_source import ROOT

        sources, _ = load_sources("adult-reference-v1", ROOT)
        motion = deepcopy(example_source()["motion"])
        motion["tracks"] = []
        motion["world_root"] = {"translation_m": [.2, -.1, 0],
                                "orientation": [math.cos(math.pi/8), 0, 0, math.sin(math.pi/8)]}
        motion["posture"]["stance"]["width"] = {"kind": "absolute-m", "value": .23}
        motion["posture"]["stance"]["toe_out_deg"] = {"L": 6, "R": 12}
        motion["posture"]["constraints"][0]["frame"] = "initial"
        for constraint in motion["posture"]["constraints"]:
            constraint["keys"] = [{"beat": 0, "value": "forward" if constraint["kind"] == "arm_direction" else 0}]
        def evaluator():
            return DiagnosticEvaluator(sources | {"diagnostics": sources["diagnostics"] + [motion]})
        first = evaluator()
        initial = first.evaluate(motion["id"], 0)
        repeated = first.evaluate(motion["id"], 0)
        self.assertEqual(initial, repeated)
        self.assertEqual(verify_posture_records(first.model, motion, repeated, 0,
                         lambda beat: first.evaluate(motion["id"], beat)), [])
        second = evaluator()
        second.evaluate(motion["id"], 1)
        self.assertEqual(initial, second.evaluate(motion["id"], 0))
