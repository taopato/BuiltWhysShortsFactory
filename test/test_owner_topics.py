import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from automation import owner_topics as ot  # noqa: E402

spec = importlib.util.spec_from_file_location("studio_owner_topics", ROOT / "studio_pkg" / "studio" / "v2" / "owner_topics.py")
studio_side = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio_side)

AI_ANSWER = """Here you go:
```json
{"topics": [
 {"topic_en": "What happens if an elevator cable snaps mid-ride?", "topic_tr": "Asansör halatı yolculukta koparsa ne olur?",
  "hook": "Every cable just snapped.", "why": "Herkes asansöre biner, kimse bunu bilmez."},
 {"topic_en": "How does a seatbelt pretensioner save you in a crash?", "topic_tr": "Kemer gergisi kazada seni nasıl kurtarır?"},
 {"topic_en": "Why are pencils hexagonal?", "topic_tr": "Kalemler neden altıgen?"},
 {"topic_en": "How does a dam hold back a whole lake?", "topic_tr": "Baraj koca bir gölü nasıl tutar?"}
]}
```"""


class OwnerTopicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Path(self.tmp.name)
        (self.studio / "research").mkdir()
        (self.studio / "research" / "latest.json").write_text(json.dumps({"videos": [
            {"id": "a", "title": "Elevator cable snaps: what happens next", "signal": 4.0, "views_per_day": 90000},
            {"id": "b", "title": "Random cooking short", "signal": 2.0, "views_per_day": 10}]}), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parses_ai_json_with_surrounding_text_and_plain_lines(self):
        items = ot.parse(AI_ANSWER)
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0]["tr"], "Asansör halatı yolculukta koparsa ne olur?")
        lines = ot.parse("1. Why do planes not explode in lightning? | Uçaklar yıldırımda neden patlamaz?\n- How a fuse stops a fire")
        self.assertEqual([i["en"] for i in lines], ["Why do planes not explode in lightning?", "How a fuse stops a fire"])
        self.assertEqual(lines[0]["tr"], "Uçaklar yıldırımda neden patlamaz?")

    def test_scoring_orders_scary_drawable_topics_first_and_flags_missing_families(self):
        r = ot.add(self.studio, AI_ANSWER)
        self.assertEqual(r, {"added": 4, "duplicates": 0, "removed": []})
        v = ot.view(self.studio)
        names = [t["en"] for t in v["queue"]]
        self.assertTrue(names[0].startswith("What happens if an elevator"))  # stakes + demand + drawable
        by = {t["en"]: t for t in v["queue"]}
        self.assertEqual(by["How does a dam hold back a whole lake?"]["state_tr"], "Yeni çizim türü gerekli")
        self.assertLess(by["Why are pencils hexagonal?"]["score"], by["What happens if an elevator cable snaps mid-ride?"]["score"])
        self.assertEqual(v["current"]["en"], names[0])
        self.assertEqual(ot.add(self.studio, AI_ANSWER)["duplicates"], 4)  # pasting twice does not duplicate

    def test_owner_order_wins_and_worker_follows_it(self):
        ot.add(self.studio, AI_ANSWER)
        belt = next(t for t in ot.view(self.studio)["queue"] if "seatbelt" in t["en"])
        ot.act(self.studio, belt["id"], "top")
        self.assertIn("seatbelt", ot.view(self.studio)["queue"][0]["en"])
        picked = studio_side.choose(self.studio)
        self.assertIn("seatbelt", picked["en"])
        studio_side.mark(picked["id"], "producing", "pool-x", self.studio)
        job = self.studio / "jobs" / "pool-x"
        job.mkdir(parents=True)
        (job / "status.json").write_text(json.dumps({"state": "ready_for_review"}), encoding="utf-8")
        done = {t["en"]: t for t in ot.view(self.studio)["done"]}
        self.assertEqual(done[picked["en"]]["state_tr"], "Videosu hazır · panelde onay bekliyor")
        self.assertNotIn("seatbelt", (studio_side.choose(self.studio) or {}).get("en", ""))

    def test_paused_family_is_not_drawable(self):
        (self.studio / "topic_feedback.jsonl").write_text(json.dumps({"family": "elevator", "whole_family": True}) + "\n",
                                                          encoding="utf-8")
        ot.add(self.studio, AI_ANSWER)
        elev = next(t for t in ot.view(self.studio)["queue"] if "elevator" in t["en"])
        self.assertEqual(elev["state"], "needs_family")


if __name__ == "__main__":
    unittest.main()


class SimilarTopicTests(unittest.TestCase):
    def test_same_question_is_removed_but_a_new_angle_on_the_same_object_stays(self):
        from automation.owner_topics import similar
        made = ["What Stops an Elevator When the Power Dies?", "Why Padlocks Have a Small Drain Hole Underneath"]
        self.assertTrue(similar("What Stops an Elevator When Power Is Lost?", made))
        self.assertTrue(similar("Why Does a Padlock Have a Drain Hole?", made))
        self.assertEqual(similar("What Happens If an Elevator Cable Snaps?", made), "")
        self.assertEqual(similar("How Do Elevator Buttons Work?", made), "")
