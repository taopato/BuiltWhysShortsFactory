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

    def test_drain_sample_goes_to_owner_review_with_sources_and_priority(self):
        # 2026-12-03: owner asked to continue production; the catalog only sends a video to the panel's review
        # queue (owner decides, or the owner's own 12 h auto-approval rule), it never publishes directly.
        self.assertIn("drain_trap.json", {file for _, file in load("local_catalog").LOCAL_TOPICS})
        storyboard = json.loads((V2 / "examples/drain_trap.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len({c["source"] for c in storyboard["claims"]}), 2)
        self.assertIn("topic_score", storyboard["pool"])
