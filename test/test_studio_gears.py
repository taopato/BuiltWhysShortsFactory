import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"
sys.path.insert(0, str(V2.parent))


def load(name):
    spec = importlib.util.spec_from_file_location(f"test_gears_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GearsFamilyTests(unittest.TestCase):
    def setUp(self):
        self.sb = json.loads((V2 / "examples" / "gears_why_cars.json").read_text(encoding="utf-8"))
        self.validate = load("catalog").validate

    def test_example_valid_hook_required_and_catalogued(self):
        self.assertEqual(self.validate(self.sb), [])
        bad = copy.deepcopy(self.sb)
        bad["chapters"][0]["beat"] = {"type": "gears", "mode": "ratio"}
        self.assertTrue(any("hook" in p for p in self.validate(bad)))
        self.assertIn("gears_why_cars.json", {f for _, f in load("local_catalog").LOCAL_TOPICS})

    def test_meshing_geometry(self):
        import families.gears as GR
        # driven gear turns n1/n2 as fast, the other way
        a0, a1 = GR.mesh_angle(0.0, 12, 36), GR.mesh_angle(1.0, 12, 36)
        self.assertAlmostEqual(a1 - a0, -12 / 36)
        # at theta=direction the driven gear shows a gap (half a tooth off) back towards the driver
        self.assertAlmostEqual((GR.mesh_angle(math.pi / 2, 14, 21, math.pi / 2) - (math.pi / 2 + math.pi)) % (2 * math.pi / 21),
                               math.pi / 21)
        # both gearbox pairs have the same centre distance, so one pair of shafts fits both
        self.assertEqual(GR.pitch_r(14) + GR.pitch_r(21), GR.pitch_r(21) + GR.pitch_r(14))


if __name__ == "__main__":
    unittest.main()
