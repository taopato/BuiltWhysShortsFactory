import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
V2 = ROOT / "studio_pkg" / "studio" / "v2"
sys.path.insert(0, str(V2))

from automation.studio_research import score_rows  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(f"tp_{name}", V2 / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def vid(vid_id, title, views, days, channel="c1"):
    return {"id": vid_id, "statistics": {"viewCount": str(views)},
            "snippet": {"title": title, "channelId": channel, "channelTitle": channel,
                        "publishedAt": (NOW - timedelta(days=days)).isoformat().replace("+00:00", "Z")}}


class ResearchScoringTests(unittest.TestCase):
    def test_small_channel_outlier_beats_big_channel_average(self):
        videos = {"a": vid("a", "Why elevators never fall", 900_000, 10, "small"),
                  "b": vid("b", "Random big channel short", 900_000, 10, "big")}
        rows = score_rows(videos, {"small": 5_000, "big": 5_000_000}, NOW)
        self.assertEqual(rows[0]["id"], "a")
        self.assertEqual(rows[0]["views_per_day"], 90_000)
        self.assertGreater(rows[0]["multiple"], rows[1]["multiple"])


class TopicPoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Path(self.tmp.name)
        self.tp = load("topic_pool")
        (self.studio / "research").mkdir()
        research = {"fetched_at": "2026-12-03T10:00:00+00:00", "videos": [
            {"id": "e1", "title": "Elevator cable snapped?", "views": 2_000_000, "views_per_day": 200_000, "multiple": 80,
             "signal": 4.0, "url": "u1"},
            {"id": "l1", "title": "How keys open locks", "views": 50_000, "views_per_day": 2_000, "multiple": 2,
             "signal": 2.2, "url": "u2"},
            {"id": "s1", "title": "Seatbelt locks when you yank it", "views": 3_000_000, "views_per_day": 300_000,
             "multiple": 120, "signal": 4.2, "url": "u3"}]}
        (self.studio / "research" / "latest.json").write_text(json.dumps(research), encoding="utf-8")
        self.ideas = {"topics": [
            {"topic": "Why don't elevators fall when cables snap?", "family": "elevator", "fit": 0.95, "stakes": 0.9, "evidence": ["e1"]},
            {"topic": "How does a key lift lock pins?", "family": "locks", "fit": 0.9, "stakes": 0.85, "evidence": ["l1"]},
            {"topic": "Why does a seatbelt lock when you yank it?", "family": "none", "fit": 0,
             "needed_family": "seatbelt retractor", "stakes": 0.9, "evidence": ["s1"]},
            {"topic": "Invented topic with no evidence", "family": "locks", "fit": 1, "evidence": ["nope"]}]}

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, **kw):
        return self.tp.build(self.studio, ask=lambda s, u: json.dumps(self.ideas), **kw)

    def test_scores_come_from_measured_demand_and_undrawable_goes_to_wishlist(self):
        pool = self.build()
        topics = [t["topic"] for t in pool["topics"]]
        self.assertEqual(topics[0], "Why don't elevators fall when cables snap?")
        self.assertNotIn("Invented topic with no evidence", topics)  # no evidence, no place
        self.assertEqual(pool["wishlist"][0]["family"], "seatbelt retractor")
        self.assertGreater(pool["topics"][0]["score"], pool["topics"][1]["score"])

    def test_already_made_is_dropped_and_rejected_topic_loses_novelty(self):
        (self.studio / "topic_feedback.jsonl").write_text(
            json.dumps({"title": "Your key is just five tiny heights", "note": "key lift lock pins boring"}) + "\n",
            encoding="utf-8")
        job = self.studio / "jobs" / "j1"
        job.mkdir(parents=True)
        (job / "storyboard.json").write_text(json.dumps({"family": "elevator", "metadata": {
            "title": "What if the elevator cable snapped?"}, "chapters": [{"title": "CABLES SNAP?", "lines": [
                "What if every elevator cable snapped?", "The car drops, then it stops. Elevators don't fall."]}]}),
            encoding="utf-8")
        pool = self.build()
        by = {t["topic"]: t for t in pool["topics"]}
        self.assertNotIn("Why don't elevators fall when cables snap?", by)  # reworded copy of a made video
        self.assertLess(by["How does a key lift lock pins?"]["novelty"], 100)

    def test_choose_mark_and_state_survives_rebuild(self):
        self.build()
        first = self.tp.choose(self.studio)
        self.tp.mark(first["topic"], "ready_for_review", "job-1", self.studio)
        self.assertNotEqual(self.tp.choose(self.studio)["topic"], first["topic"])
        pool = self.build(force=True)
        kept = next(t for t in pool["topics"] if t["topic"] == first["topic"])
        self.assertEqual((kept["state"], kept["job"]), ("ready_for_review", "job-1"))

    def test_no_rebuild_without_new_research(self):
        calls = []
        self.tp.build(self.studio, ask=lambda s, u: calls.append(1) or json.dumps(self.ideas))
        self.tp.build(self.studio, ask=lambda s, u: calls.append(1) or json.dumps(self.ideas))
        self.assertEqual(len(calls), 1)

    def test_whole_family_rejection_and_duplicate_angles(self):
        (self.studio / "topic_feedback.jsonl").write_text(
            json.dumps({"family": "locks", "whole_family": True, "title": "tape", "note": "owner disliked"}) + "\n",
            encoding="utf-8")
        self.ideas["topics"].append({"topic": "Why don't elevators fall when the cables snap at all?", "family": "elevator",
                                     "fit": 0.9, "evidence": ["e1"]})
        pool = self.build()
        self.assertFalse(any(t["family"] == "locks" for t in pool["topics"]))  # paused family is out
        self.assertEqual(sum(1 for t in pool["topics"] if t["family"] == "elevator"), 1)  # near-duplicate merged
        for i in range(4):
            self.ideas["topics"].append({"topic": f"Elevator angle number {i} about ropes {i}x", "family": "elevator",
                                         "fit": 0.9, "stakes": 0.85, "evidence": ["e1"]})
        pool = self.build(force=True)
        self.assertLessEqual(sum(1 for t in pool["topics"] if t["family"] == "elevator"), 2)

    def test_rejected_and_never_approved_family_is_dropped(self):
        rej = self.studio / "jobs" / "lock1"
        rej.mkdir(parents=True)
        (rej / "storyboard.json").write_text(json.dumps({"family": "locks", "metadata": {"title": "Key heights"}}), encoding="utf-8")
        (rej / "status.json").write_text(json.dumps({"state": "rejected_by_owner"}), encoding="utf-8")
        ok = self.studio / "jobs" / "elev1"
        ok.mkdir(parents=True)
        (ok / "storyboard.json").write_text(json.dumps({"family": "elevator", "metadata": {"title": "Governor"}}), encoding="utf-8")
        (ok / "status.json").write_text(json.dumps({"state": "approved"}), encoding="utf-8")
        (self.studio / "topic_feedback.jsonl").write_text(
            json.dumps({"family": "locks", "studio_job": "lock1", "source": "panel_reject", "title": "Key heights"}) + "\n"
            + json.dumps({"family": "elevator", "studio_job": "elev0", "source": "panel_reject", "title": "Old"}) + "\n",
            encoding="utf-8")
        pool = self.build()
        fams = {t["family"] for t in pool["topics"]}
        self.assertNotIn("locks", fams)      # rejected, never approved
        self.assertIn("elevator", fams)      # rejected once, but the owner approved an elevator video

    def test_low_stakes_trivia_is_dropped(self):
        self.ideas["topics"].append({"topic": "How does a stapler fold a staple?", "family": "elevator", "fit": 0.9,
                                     "stakes": 0.2, "evidence": ["e1"]})
        pool = self.build()
        self.assertNotIn("How does a stapler fold a staple?", [t["topic"] for t in pool["topics"]])


if __name__ == "__main__":
    unittest.main()
