import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"
sys.path.insert(0, str(V2.parent))


def load(name):
    spec = importlib.util.spec_from_file_location(f"test_stapler_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StaplerFamilyTests(unittest.TestCase):
    def test_example_valid_hook_required_and_catalogued(self):
        sb = json.loads((V2 / "examples" / "stapler_how.json").read_text(encoding="utf-8"))
        validate = load("catalog").validate
        self.assertEqual(validate(sb), [])
        bad = copy.deepcopy(sb)
        bad["chapters"][0]["beat"] = {"type": "stapler", "mode": "press"}
        self.assertTrue(any("hook" in p for p in validate(bad)))
        self.assertIn("stapler_how.json", {f for _, f in load("local_catalog").LOCAL_TOPICS})

    def test_legs_fold_inward_or_outward(self):
        import families.stapler as ST
        left_in = ST._leg(380, 690, 260, -1, 1.0, outward=False)
        left_out = ST._leg(380, 690, 260, -1, 1.0, outward=True)
        self.assertGreater(left_in[-1][0], 380)   # inward: the left leg ends towards the centre
        self.assertLess(left_out[-1][0], 380)     # pinning: it ends away from the centre


if __name__ == "__main__":
    unittest.main()
