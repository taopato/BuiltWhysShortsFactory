import copy
import importlib.util
import json
from pathlib import Path
import unittest

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"


def load(name):
    spec = importlib.util.spec_from_file_location(f"test_drain_{name}", V2 / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DrainStoryboardTests(unittest.TestCase):
    def test_plumbing_draws_flow_then_retained_seal(self):
        storyboard = json.loads((V2 / "examples/drain_trap.json").read_text(encoding="utf-8"))
        validate = load("catalog").validate
        self.assertEqual(validate(storyboard), [])
        wrong = copy.deepcopy(storyboard)
        wrong["chapters"][2]["beat"]["mode"] = "flow"
        self.assertTrue(any("retained water" in error for error in validate(wrong)))

    def test_review_sample_is_not_in_automatic_catalog(self):
        self.assertNotIn("drain_trap.json", {file for _, file in load("local_catalog").LOCAL_TOPICS})
