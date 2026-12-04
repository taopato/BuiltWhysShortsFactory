import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from automation.studio_progress import snapshot  # noqa: E402


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class StudioProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.studio = Path(self.tmp.name)
        self.now = time.time()

    def tearDown(self):
        self.tmp.cleanup()

    def test_mid_render_job_shows_step_percent_and_eta(self):
        n = self.now
        steps = {k: {"state": "done", "started": n - 120, "ended": n - 100} for k in ("script", "voice", "timeline", "hook")}
        steps["render"] = {"state": "active", "started": n - 100}
        steps.update({k: {"state": "pending"} for k in ("mix", "qa")})
        write(self.studio / "jobs" / "j1" / "progress.json",
              {"title": "Elevator", "kind": "new", "started": n - 120, "updated": n - 2, "steps": steps, "result": ""})
        write(self.studio / "jobs" / "j1" / "render_progress.json", {"frame": 500, "total": 1000, "started": n - 100})
        write(self.studio / "studio_heartbeat.json", {"state": "producing", "spent": {"month": 0.02}})
        snap = snapshot(self.studio, self.now)
        self.assertEqual(snap["worker"]["label"], "Video üretiyor")
        job = snap["active"][0]
        render = next(s for s in job["steps"] if s["key"] == "render")
        self.assertEqual(render["pct"], 50)
        self.assertEqual(render["detail"], "500/1000 kare")
        self.assertTrue(40 <= job["overall"] <= 60, job["overall"])
        self.assertTrue(90 <= job["eta_seconds"] <= 200, job["eta_seconds"])
        self.assertFalse(job["stale"])

    def test_finished_and_failed_jobs_go_to_recent_and_stale_is_flagged(self):
        n = self.now
        write(self.studio / "jobs" / "ok" / "progress.json",
              {"title": "Lock", "started": n - 400, "finished": n - 10, "updated": n - 10, "result": "ready_for_review",
               "steps": {}})
        write(self.studio / "jobs" / "bad" / "progress.json",
              {"title": "Window", "started": n - 300, "finished": n - 5, "updated": n - 5, "result": "rejected_auto",
               "reason": "duration", "steps": {}})
        write(self.studio / "jobs" / "stuck" / "progress.json",
              {"title": "Stuck", "started": n - 4000, "updated": n - 3000, "result": "",
               "steps": {"voice": {"state": "active", "started": n - 3000}}})
        snap = snapshot(self.studio, self.now)
        self.assertEqual([j["job"] for j in snap["recent"]], ["bad", "ok"])
        self.assertEqual(snap["recent"][1]["overall"], 100)
        self.assertEqual(snap["recent"][0]["result_label"], "Kalite kontrolünde elendi")
        self.assertTrue(snap["active"][0]["stale"])

    def test_revisions_are_listed(self):
        write(self.studio / "revisions" / "r1.json",
              {"rev_id": "r1", "type": "hook", "note": "faster", "state": "queued"})
        snap = snapshot(self.studio, self.now)
        self.assertEqual(snap["queued_revisions"], 1)
        self.assertEqual(snap["revisions"][0]["type"], "hook")

    def test_plain_summary_for_the_owner(self):
        write(self.studio / "studio_heartbeat.json",
              {"state": "idle", "reason": "2 paid topic attempts failed today; paused until tomorrow (raw outputs saved)"})
        write(self.studio / "topic_pool.json", {"topics": [
            {"topic": "Why are portholes round?", "family": "pressure_shape", "score": 80, "state": "pending"},
            {"topic": "Done one", "family": "elevator", "score": 90, "state": "ready_for_review"}], "wishlist": []})
        snap = snapshot(self.studio, self.now, stock={"ready": 3, "approved": 1, "target": 25})
        self.assertEqual(snap["headline"], "Şu an beklemede. Bugün iki deneme başarısız oldu, yarın yeniden deneyecek.")
        self.assertEqual(snap["next_topics"], [{"topic": "Why are portholes round?", "family": "basınç ve şekil"}])
        self.assertEqual(snap["stock"]["target"], 25)

    def test_headline_names_the_video_and_the_step(self):
        n = self.now
        steps = {"script": {"state": "done", "started": n - 60, "ended": n - 50},
                 "voice": {"state": "active", "started": n - 10}}
        write(self.studio / "jobs" / "j2" / "progress.json",
              {"title": "Why portholes are round", "started": n - 60, "updated": n, "steps": steps, "result": ""})
        snap = snapshot(self.studio, self.now)
        self.assertIn("“Why portholes are round” videosu hazırlanıyor: Seslendirme (2/7)", snap["headline"])

    def test_api_budget_estimate_and_out_of_credit(self):
        from automation.studio_progress import api_budget
        (self.studio / "api_usage.jsonl").write_text(
            json.dumps({"day": "2026-12-03", "usd": 0.2}) + "\n" + json.dumps({"day": "2026-12-04", "usd": 0.04}) + "\n",
            encoding="utf-8")
        b = api_budget(self.studio, 5.0, 1.06, 4.0)
        self.assertEqual(b["remaining_est"], 3.70)
        self.assertEqual(b["state"], "unknown")
        write(self.studio / "api_status.json", {"state": "out_of_credit", "message": "credit balance is too low"})
        self.assertEqual(api_budget(self.studio, 5.0, 1.06, 4.0)["state"], "out_of_credit")


if __name__ == "__main__":
    unittest.main()
