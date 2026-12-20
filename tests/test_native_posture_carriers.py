# SPDX-License-Identifier: Apache-2.0
"""Small native carrier inventory and transform controls."""

from copy import deepcopy
import unittest

from humanmotionlib.character_verification import _compare_posture_carriers


class NativePostureCarrierTests(unittest.TestCase):
    def test_active_inventory_and_transform_limits(self):
        profile = {"stature_m": 1.7, "structures": [
            {"id": "T1", "representation": "bone"},
            {"id": "omitted", "representation": "omitted"}]}
        frame = {"position_m": [0, 0, 1],
                 "rotation": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]}
        reference = {"T1": frame, "omitted": frame}
        actual = {"T1": deepcopy(frame)}
        self.assertEqual(_compare_posture_carriers(profile, actual, reference, {}), [])
        actual["T1"]["position_m"][0] = .01
        self.assertEqual(_compare_posture_carriers(profile, actual, reference, {})[0]["code"],
                         "native-posture-carrier-transform")
        actual["T1"] = deepcopy(frame)
        actual["T1"]["rotation"][0][0] = float("nan")
        self.assertEqual(_compare_posture_carriers(profile, actual, reference, {})[0]["code"],
                         "native-posture-carrier-invalid")
        self.assertEqual(_compare_posture_carriers(profile, {}, reference, {})[0]["code"],
                         "native-posture-carrier-inventory")
