import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"
SPEC = importlib.util.spec_from_file_location("studio_fact_pipeline", V2 / "pipeline_v2.py")
PIPE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PIPE)


class StudioFactcheckTests(unittest.TestCase):
    def setUp(self):
        self.sb = json.loads((V2 / "examples/tape_hook.json").read_text(encoding="utf-8"))
        self.original = copy.deepcopy(self.sb)
        self.patch = {"index": 0, "text": "This tape measure has a sliding metal tip. That's on purpose."}

    def test_one_small_patch_keeps_beats_and_uses_only_two_cheap_checks(self):
        answers = [json.dumps({"line_fixes": [{**self.patch, "problem": "x"}]}), '{"line_fixes":[],"claim_fixes":[],"label_fixes":[]}']
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(PIPE, "excerpt", return_value="Readable source evidence about the sliding end hook. " * 5), \
             patch.object(PIPE.llm, "ask", side_effect=answers) as api:
            revised = PIPE.step_factcheck(temp, self.sb)
            self.assertEqual(self.sb, self.original)
            self.assertEqual(revised["chapters"][0]["lines"][0], self.patch["text"])
            self.assertEqual(revised["claims"], self.sb["claims"])
            self.assertEqual([c["beat"] for c in revised["chapters"]], [c["beat"] for c in self.sb["chapters"]])
            self.assertEqual([c.kwargs["step"] for c in api.call_args_list], ["factcheck", "factcheck2"])
            self.assertTrue(all(c.kwargs["model"] == PIPE.llm.HAIKU for c in api.call_args_list))
            self.assertTrue(json.loads(Path(temp, "factcheck.json").read_text())["ok"])

    def test_unreadable_sources_do_not_trigger_paid_check(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(PIPE, "excerpt", return_value="(could not fetch: TimeoutError)"), \
             patch.object(PIPE.llm, "ask") as api:
            with self.assertRaisesRegex(ValueError, "two readable"):
                PIPE.step_factcheck(temp, self.sb)
            api.assert_not_called()

    def test_unfixable_visual_stops_after_one_check(self):
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(PIPE, "excerpt", return_value="Readable evidence about the sliding end hook. " * 5), \
             patch.object(PIPE.llm, "ask", return_value='{"ok":false,"issues":["visual unsupported"],"edits":[]}') as api:
            with self.assertRaisesRegex(ValueError, "could not fix"):
                PIPE.step_factcheck(temp, self.sb)
            self.assertEqual(api.call_count, 1)
            self.assertFalse(Path(temp, "factcheck.json").exists())
            self.assertTrue(Path(temp, "factcheck.json.failed").exists())

    def test_second_failed_check_does_not_save_a_revised_storyboard(self):
        answers = [json.dumps({"line_fixes": [{**self.patch, "problem": "x"}]}), '{"line_fixes":[{"index":1,"problem":"still","text":"Still wrong."}]}']
        with tempfile.TemporaryDirectory() as temp, \
             patch.object(PIPE, "excerpt", return_value="Readable evidence about the sliding end hook. " * 5), \
             patch.object(PIPE.llm, "ask", side_effect=answers) as api:
            with self.assertRaisesRegex(ValueError, "still found errors"):
                PIPE.step_factcheck(temp, self.sb)
            self.assertEqual(api.call_count, 2)
            self.assertFalse(Path(temp, "storyboard.json").exists())
            self.assertFalse(Path(temp, "factcheck.json").exists())
            self.assertEqual(self.sb, self.original)

    def test_bad_patch_cannot_change_visuals_or_reuse_line_index(self):
        for edits in ([{**self.patch, "beat": {}}], [self.patch, self.patch], [{"index": True, "text": "x"}]):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                PIPE.apply_narration_edits(self.sb, edits)

    def test_fixes_relabel_visuals_and_correct_claims(self):
        label = next(v for ch in self.sb["chapters"] for v in [ch.get("beat", {}).get("label")] if isinstance(v, str))             if any(isinstance(ch.get("beat", {}).get("label"), str) for ch in self.sb["chapters"]) else None
        fc = {"claim_fixes": [{"index": 0, "text": "Corrected claim from the source."}],
              "label_fixes": ([{"old": label, "new": "SAFE LABEL"}] if label else [])}
        out = PIPE.apply_factcheck_fixes(self.sb, fc)
        self.assertEqual(out["claims"][0]["text"], "Corrected claim from the source.")
        self.assertEqual(out["claims"][0]["source"], self.sb["claims"][0]["source"])
        self.assertEqual(self.sb, self.original)

    def test_too_many_line_fixes_fail(self):
        with self.assertRaisesRegex(ValueError, "too many"):
            PIPE.apply_factcheck_fixes(self.sb, {"line_fixes": [{"index": i, "text": "x"} for i in range(7)]})
