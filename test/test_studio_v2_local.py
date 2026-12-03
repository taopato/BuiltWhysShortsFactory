import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from PIL import Image, ImageDraw

V2 = Path(__file__).resolve().parents[1] / "studio_pkg" / "studio" / "v2"


def load(name):
    spec = importlib.util.spec_from_file_location(f"studio_v2_{name}", V2 / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StudioV2Tests(unittest.TestCase):
    def test_hook_rejects_motion_in_title_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hook = load("hook_qa")
            for i, stamp in enumerate(("000.00", "000.60", "001.20", "002.10")):
                img = Image.new("L", (108, 192), 12)
                d = ImageDraw.Draw(img)
                d.rectangle((10, 10, 95, 20), fill=250 if i else 150)
                d.rectangle((12, 70, 90, 88), fill=165)
                img.save(root / f"t{stamp}.jpg")
            result = hook.check_hook(root)
            self.assertFalse(result["pass"])
            self.assertTrue(any("does not move" in issue for issue in result["issues"]))

    def test_local_catalog_does_not_repick_used_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = load("local_catalog")
            seen = []
            while True:
                picked = catalog.choose(root)
                if picked is None:
                    break
                self.assertNotIn(picked[0], seen)
                seen.append(picked[0])
                (root / picked[0]).mkdir()
            self.assertEqual(len(seen), len(catalog.LOCAL_TOPICS))

    def test_tape_storyboard_requires_both_measurement_modes(self):
        validate = load("catalog").validate
        sample = json.loads((V2 / "examples/tape_hook.json").read_text(encoding="utf-8"))
        self.assertEqual(validate(sample), [])
        sample["chapters"][2]["beat"]["mode"] = "pull"
        self.assertTrue(any("pull, push" in issue for issue in validate(sample)))

    def test_lock_requires_its_own_hook_and_its_own_visual_family(self):
        validate = load("catalog").validate
        sample = json.loads((V2 / "examples/door_lock.json").read_text(encoding="utf-8"))
        self.assertEqual(validate(sample), [])
        alt = copy.deepcopy(sample)
        alt["chapters"][0]["beat"] = {"type": "stat", "value": "5", "label": "PINS"}
        alt["chapters"][1]["beat"] = {"type": "window"}
        violations = validate(alt)
        self.assertTrue(any("first chapter" in v for v in violations))
        self.assertTrue(any("does not belong" in v for v in violations))


class ElevatorFamilyTests(unittest.TestCase):
    def test_elevator_example_is_valid_and_rejects_foreign_beats(self):
        validate = load("catalog").validate
        sb = json.loads((V2 / "examples" / "elevator_brake.json").read_text(encoding="utf-8"))
        self.assertEqual(validate(sb), [])
        bad = copy.deepcopy(sb)
        bad["chapters"][1]["beat"] = {"type": "lock_turn"}
        self.assertTrue(any("does not belong" in v for v in validate(bad)))
        bad2 = copy.deepcopy(sb)
        bad2["chapters"][0]["beat"] = {"type": "elev_governor", "event_line": 0}
        self.assertTrue(any("first chapter" in v for v in validate(bad2)))


class ReviseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.rev = load("revise")
        self.rev.JOBS = str(root / "jobs")
        self.rev.REV = str(root / "revisions")
        (root / "jobs" / "p1").mkdir(parents=True)
        (root / "revisions").mkdir()
        self.sb = json.loads((V2 / "examples" / "elevator_brake.json").read_text(encoding="utf-8"))
        (root / "jobs" / "p1" / "storyboard.json").write_text(json.dumps(self.sb), encoding="utf-8")
        self.req = root / "revisions" / "rev1.json"
        self.req.write_text(json.dumps({"rev_id": "rev1", "parent_job": "p1", "type": "hook", "note": "x",
                                        "state": "queued"}), encoding="utf-8")
        self.rev.llm.spent = lambda job=None: {"video": 0.0, "day": 0.0, "month": 0.0}

    def tearDown(self):
        self.tmp.cleanup()

    def test_infeasible_request_is_reported_not_rendered(self):
        rendered = []
        out = self.rev.run(str(self.req), propose_fn=lambda r, sb: {"feasible": False, "reason": "Yeni çizim gerekir"},
                           render_fn=lambda *a: rendered.append(a))
        self.assertEqual(out["state"], "needs_developer")
        self.assertEqual(rendered, [])

    def test_feasible_request_renders_new_job_marked_as_revision(self):
        new = copy.deepcopy(self.sb)
        new["chapters"][0]["lines"][0] = "What if every single elevator cable snapped?"
        seen = {}

        def fake_render(job_dir, sb, speed):
            seen["status"] = json.loads((Path(job_dir) / "status.json").read_text(encoding="utf-8"))
            return 0, {"state": "ready_for_review"}
        out = self.rev.run(str(self.req), propose_fn=lambda r, sb: {"feasible": True, "storyboard": new, "changed": "kanca"},
                           render_fn=fake_render)
        self.assertEqual((out["state"], out["job"]), ("done", "p1-r1"))
        self.assertEqual(seen["status"]["revision_of"], "rev1")

    def test_invalid_model_output_fails_cleanly(self):
        bad = copy.deepcopy(self.sb)
        bad["chapters"] = bad["chapters"][:2]
        out = self.rev.run(str(self.req), propose_fn=lambda r, sb: {"feasible": True, "storyboard": bad},
                           render_fn=lambda *a: (0, {}))
        self.assertEqual(out["state"], "failed")


class UnwrapTests(unittest.TestCase):
    def test_wrapped_storyboards_are_unwrapped(self):
        sys_path = str(V2)
        import sys as _s
        if sys_path not in _s.path:
            _s.path.insert(0, sys_path)
        pv = load("pipeline_v2")
        sb = json.loads((V2 / "examples" / "elevator_brake.json").read_text(encoding="utf-8"))
        self.assertEqual(pv.unwrap({"storyboard": sb}), sb)
        self.assertEqual(pv.unwrap({"topic": "x", "result": {"storyboard": sb}}), sb)
        self.assertEqual(pv.unwrap(sb), sb)
        self.assertEqual(pv.unwrap({"error": "no_fit"}), {"error": "no_fit"})
