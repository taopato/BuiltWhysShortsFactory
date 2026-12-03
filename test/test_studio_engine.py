import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"
STUDIO = V2.parent
sys.path.insert(0, str(STUDIO))


def load(name):
    spec = importlib.util.spec_from_file_location(f"test_engine_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EngineFamilyTests(unittest.TestCase):
    def setUp(self):
        self.sb = json.loads((V2 / "examples" / "engine_four_stroke.json").read_text(encoding="utf-8"))
        self.validate = load("catalog").validate

    def test_example_is_valid_and_needs_the_spark_hook(self):
        self.assertEqual(self.validate(self.sb), [])
        bad = copy.deepcopy(self.sb)
        bad["chapters"][0]["beat"] = {"type": "engine", "mode": "cycle"}
        self.assertTrue(any("hook" in p for p in self.validate(bad)))

    def test_kinematics_and_stroke_order(self):
        import math
        import families.engine as EN
        self.assertLess(EN.pin_y(0), EN.pin_y(math.pi))          # top dead centre is higher than bottom
        self.assertEqual([EN.stroke_of(p) for p in (10, 190, 370, 550)], [0, 1, 2, 3])
        intake, exhaust = EN.valve_lift(90)
        self.assertGreater(intake, 0.5)
        self.assertEqual(exhaust, 0.0)
        self.assertEqual(EN.valve_lift(270), (0.0, 0.0))         # compression: both valves shut

    def test_engine_is_in_catalog_with_two_sources(self):
        self.assertIn("engine_four_stroke.json", {f for _, f in load("local_catalog").LOCAL_TOPICS})
        self.assertGreaterEqual(len({c["source"] for c in self.sb["claims"]}), 2)


if __name__ == "__main__":
    unittest.main()
