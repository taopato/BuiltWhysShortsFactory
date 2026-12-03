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
