import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "studio_pkg" / "studio" / "v2"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(V2.parent))
sys.path.insert(0, str(V2))

from automation import drawings as dw  # noqa: E402
from automation import owner_topics as ot  # noqa: E402


def load(name, tag="dw"):
    spec = importlib.util.spec_from_file_location(f"test_{tag}_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CF = load("custom_families")

BAD = {
    "import os\n": "import os",
    "from bp import os\n": "from bp import os",
    "x = (1).__class__\n": "__class__",
    "def draw(dr, mode, t, event):\n    open('/etc/passwd')\n": "'open'",
    "def draw(dr, mode, t, event):\n    return getattr(dr, 'img')\n": "'getattr'",
    "print('hi')\n": "top level",
    "def draw(:\n": "syntax error",
}


class DrawingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_both_checkers_agree_and_example_is_valid(self):
        meta, problems = dw.check_source(dw.EXAMPLE)
        self.assertEqual(problems, [])
        self.assertEqual(meta["FAMILY"], "fuse")
        self.assertEqual(CF.check_source(dw.EXAMPLE), (meta, problems))
        for src, needle in BAD.items():
            a, b = dw.check_source(dw.EXAMPLE + src), CF.check_source(dw.EXAMPLE + src)
            self.assertEqual(a, b, src)
            self.assertTrue(any(needle in p for p in a[1]), (src, a[1]))
        no_hook = dw.EXAMPLE.replace('"hook": "HOOK ONLY', '"start": "HOOK ONLY')
        self.assertTrue(any("hook" in p for p in dw.check_source(no_hook)[1]))
        taken = dw.EXAMPLE.replace('FAMILY = "fuse"', 'FAMILY = "seatbelt"')
        self.assertTrue(any("already used" in p for p in dw.check_source(taken)[1]))

    def test_paste_extracts_the_code_block_from_a_chat_answer(self):
        answer = "Sure! Here is the file:\n```python\n" + dw.EXAMPLE + "```\nLet me know if you need changes."
        self.assertEqual(dw.extract_code(answer).strip(), dw.EXAMPLE.strip())
        p = dw.prompt(["What happens if your airbag fires?"])
        self.assertIn("What happens if your airbag fires?", p)
        self.assertIn('FAMILY = "fuse"', p)

    def _preview_ready(self, did, version):
        d = self.studio / "drawings" / did
        (d / f"preview_v{version}.mp4").write_bytes(b"\0\0\0\x18ftypmp42")
        (d / "result.json").write_text(json.dumps({"version": version, "state": "preview_ready"}), encoding="utf-8")

    def test_flow_paste_preview_approve_moves_waiting_topics_into_production(self):
        ot.add(self.studio, "How does a fuse save your house from a fire? | Sigorta evini yangından nasıl kurtarır?\n"
                            "Why does the power trip when the kettle and heater run together?")
        topics = ot.load(self.studio)["topics"]
        self.assertTrue(all(t["state"] == "needs_family" for t in topics))
        trip = next(t for t in topics if "trip" in t["en"])  # no keyword match: only the drawing's topic list links it
        r = dw.add(self.studio, "```python\n" + dw.EXAMPLE + "```", topic_ids=[trip["id"]])
        self.assertTrue(r["ok"])
        self.assertEqual(r["problems"], [])
        v = dw.view(self.studio)
        self.assertEqual(v["drawings"][0]["state"], "checking")
        self.assertTrue(v["busy"])
        self.assertEqual(len(v["waiting"]), 2)
        with self.assertRaises(ValueError):  # cannot approve before the preview exists
            dw.act(self.studio, r["id"], "approve")
        self._preview_ready(r["id"], 1)
        self.assertEqual(dw.view(self.studio)["drawings"][0]["state"], "preview_ready")
        self.assertIsNotNone(dw.preview_path(self.studio, r["id"]))
        dw.act(self.studio, r["id"], "approve")
        topics = {t["en"]: t for t in ot.load(self.studio)["topics"]}
        self.assertTrue(all(t["state"] == "pending" and t["family"] == "fuse" for t in topics.values()))
        self.assertEqual(ot.view(self.studio)["queue"][0]["family_tr"], "Sigorta")
        self.assertEqual(dw.view(self.studio)["waiting"], [])
        # the studio sees it too (metadata only) and the script writer may use it
        active = CF.active(self.studio)
        self.assertEqual([a["family"] for a in active], ["fuse"])
        self.assertIn("fuse: FUSE family", active[0]["catalog"])
        self.assertEqual(CF.files_for("fuse", self.studio)[0][0], "fuse")
        self.assertEqual(CF.files_for("seatbelt", self.studio), [])

    def test_catalog_accepts_an_approved_drawing_and_requires_its_hook(self):
        r = dw.add(self.studio, dw.EXAMPLE)
        self._preview_ready(r["id"], 1)
        dw.act(self.studio, r["id"], "approve")
        old = os.environ.get("BW_STUDIO_DIR")
        os.environ["BW_STUDIO_DIR"] = str(self.studio)
        try:
            sys.modules.pop("custom_families", None)
            catalog = load("catalog", "cat")
        finally:
            if old is None:
                os.environ.pop("BW_STUDIO_DIR")
            else:
                os.environ["BW_STUDIO_DIR"] = old
            sys.modules.pop("custom_families", None)
        self.assertIn("fuse", catalog.SCHEMA)
        self.assertIn("FUSE family", catalog.CATALOG)
        line = "A fuse is a thin wire that melts before your cables can overheat and start a fire in the wall."
        sb = {"family": "fuse", "chapters": [
            {"chip": "", "title": "T", "accent": [], "lines": [line, line], "beat": {"type": "fuse", "mode": m}}
            for m in ("hook", "flow", "heat", "melt")],
            "closer": {"title": "X", "accent": [], "line": "Thin wire, safe house."},
            "claims": [{"source": "a"}, {"source": "b"}], "metadata": {"title": "t"}}
        problems = catalog.validate(sb)
        self.assertFalse([p for p in problems if any(k in p for k in ("family", "unknown", "belong", "must be", "hook"))],
                         problems)
        sb["chapters"][0]["beat"]["mode"] = "flow"  # a multi-mechanism drawing may open with the topic's own mode
        self.assertFalse([p for p in catalog.validate(sb) if "open with" in p])
        sb["chapters"][0]["beat"] = {"type": "stat", "value": "1", "label": "x"}
        self.assertTrue(any("open with one of its own modes" in p for p in catalog.validate(sb)))
        sb["chapters"][0]["beat"] = {"type": "fuse", "mode": "flow"}
        sb["chapters"][0]["beat"]["mode"] = "explode"
        self.assertTrue(any("must be one of" in p for p in catalog.validate(sb)))

    def test_fix_request_keeps_the_approved_version_working(self):
        r = dw.add(self.studio, dw.EXAMPLE)
        self._preview_ready(r["id"], 1)
        dw.act(self.studio, r["id"], "approve")
        dw.act(self.studio, r["id"], "fix", "Make the spark bigger")
        row = dw.view(self.studio)["drawings"][0]
        self.assertEqual(row["state"], "fix_needed")
        self.assertIn("Make the spark bigger", row["fix_prompt"])
        self.assertEqual([a["family"] for a in CF.active(self.studio)], ["fuse"])  # v1 still produces videos
        r2 = dw.add(self.studio, dw.EXAMPLE.replace("THIN WIRE", "THIN WIRE!"), drawing_id=r["id"])
        self.assertEqual(r2["id"], r["id"])
        self.assertEqual(dw.view(self.studio)["drawings"][0]["state"], "checking")
        self.assertTrue(CF.active(self.studio)[0]["path"].endswith("v1.py"))
        bad = dw.add(self.studio, "import os\n" + dw.EXAMPLE, drawing_id=r["id"])
        self.assertTrue(bad["problems"])
        row = dw.view(self.studio)["drawings"][0]
        self.assertEqual(row["state"], "fix_needed")
        self.assertIn("import os", row["fix_prompt"])
        dw.act(self.studio, r["id"], "off")
        self.assertEqual(CF.active(self.studio), [])

    def test_beat_wrapper_draws_every_mode_and_pending_render_is_detected(self):
        from bp import seg
        from common import D
        from PIL import Image
        folder = self.studio / "custom"
        folder.mkdir()
        (folder / "fuse.py").write_text(dw.EXAMPLE, encoding="utf-8")
        beats = {}
        CF.load_into(beats, seg, str(folder))

        class Ctx:
            dur = 4.0
            hook = False

            def ev(self, b):
                return 1.0
        for mode in ("hook", "flow", "heat", "melt"):
            for t in (0.0, 1.2, 3.9):
                res = beats["fuse"](D(Image.new("RGB", (2160, 3840))), t, {"type": "fuse", "mode": mode}, Ctx())
                self.assertEqual(len(res["cam"]), 3)
        (folder / "evil.py").write_text("import os\n" + dw.EXAMPLE.replace('"fuse"', '"evil"'), encoding="utf-8")
        with self.assertRaises(SystemExit):
            CF.load_into({}, seg, str(folder))
        r = dw.add(self.studio, dw.EXAMPLE)
        seen, orig = [], CF.render_preview
        CF.render_preview = lambda did, studio=None: seen.append(did)  # the sandbox render itself runs on the server
        try:
            CF.process_pending(self.studio)
        finally:
            CF.render_preview = orig
        self.assertEqual(seen, [r["id"]])
        sb = CF.preview_storyboard(dw.check_source(dw.EXAMPLE)[0])
        self.assertEqual([c["beat"]["mode"] for c in sb["chapters"]], ["hook", "flow", "heat", "melt"])


    def test_long_narration_is_trimmed_for_free(self):
        pipe = load("pipeline_v2", "pipe")
        long = "one two three four five six seven eight nine ten eleven twelve."
        sb = {"chapters": [{"lines": [long, long], "beat": {"type": "stat"}}] +
              [{"lines": [long, long, "short end."], "beat": {"type": "x", "event_line": 2}} for _ in range(3)],
              "closer": {"line": long}}
        out = pipe.trim_words(sb)
        self.assertLessEqual(pipe.narration_words(out), pipe.WORD_LIMIT)
        self.assertEqual(out["chapters"][0]["lines"], [long, long])  # the hook is never cut
        self.assertEqual(out["closer"], sb["closer"])
        for c in out["chapters"][1:]:
            self.assertEqual(c["lines"][c["beat"]["event_line"]], "short end.")  # the event line survives


if __name__ == "__main__":
    unittest.main()
