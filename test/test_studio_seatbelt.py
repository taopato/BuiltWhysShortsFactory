import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"
sys.path.insert(0, str(V2.parent))


def load(name):
    spec = importlib.util.spec_from_file_location(f"test_belt_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SeatbeltFamilyTests(unittest.TestCase):
    def test_example_valid_hook_required_and_catalogued(self):
        sb = json.loads((V2 / "examples" / "seatbelt_lock.json").read_text(encoding="utf-8"))
        validate = load("catalog").validate
        self.assertEqual(validate(sb), [])
        bad = copy.deepcopy(sb)
        bad["chapters"][0]["beat"] = {"type": "seatbelt", "mode": "slow"}
        self.assertTrue(any("hook" in p for p in validate(bad)))
        self.assertIn("seatbelt_lock.json", {f for _, f in load("local_catalog").LOCAL_TOPICS})

    def test_ratchet_outline_has_one_sawtooth_per_tooth(self):
        import families.seatbelt as BELT
        self.assertEqual(len(BELT._ratchet(0, 0, 100, 0.0)), 2 * BELT.TEETH)


if __name__ == "__main__":
    unittest.main()
