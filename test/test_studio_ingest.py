"""End-to-end test of the studio bridge against the REAL Control Center store and quality gates."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from automation.control_center_store import ControlCenterStore  # noqa: E402
from automation import studio_ingest as ing  # noqa: E402
from automation import studio_scoring as sc  # noqa: E402

EXAMPLE = ROOT / "studio_pkg" / "studio" / "v2" / "examples" / "elevator_brake.json"
HAVE_FFMPEG = shutil.which("ffmpeg") is not None


def make_video(path: Path, seconds: int = 34) -> None:
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate=30:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    ], check=True)


GOOD_QA = {"pass": True, "issues": [], "duration": 34.0, "lufs": -14.9, "true_peak": -1.4,
           "coverage": [0.2, 0.12, 0.2, 0.06], "early_motion": 14.0, "longest_still_s": 0.5}
GOOD_HOOK = {"pass": True, "issues": [], "visible_fraction": 0.2753, "motion": 39.5}


def studio_job(jobs: Path, name: str, qa=None, family_title="CABLES SNAP?", sb=None):
    d = jobs / name
    d.mkdir(parents=True)
    sb = sb or json.loads(EXAMPLE.read_text(encoding="utf-8"))
    (d / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
    (d / "auto_qa.json").write_text(json.dumps(qa or GOOD_QA), encoding="utf-8")
    (d / "hook_qa.json").write_text(json.dumps(GOOD_HOOK), encoding="utf-8")
    (d / "factcheck.json").write_text(json.dumps({"ok": True, "note": "hand-made storyboard"}), encoding="utf-8")
    (d / "metadata.json").write_text(json.dumps(sb["metadata"]), encoding="utf-8")
    (d / "final.brand-layout.json").write_text(json.dumps(
        {"passed": True, "left": 300, "right": 780, "safe_margin": 90, "line_count": 1, "font_size": 92}), encoding="utf-8")
    (d / "status.json").write_text(json.dumps({"state": "ready_for_review"}), encoding="utf-8")
    make_video(d / "final.mp4")
    return d


class ScoringTests(unittest.TestCase):
    def test_loudness_and_stills_lower_technical_score_but_do_not_zero_it(self):
        base = sc.technical_score(GOOD_QA, 34.0)
        worse = sc.technical_score({**GOOD_QA, "lufs": -17.0, "longest_still_s": 2.0}, 34.0)
        self.assertGreaterEqual(base, 95)
        self.assertLess(worse, base)
        self.assertGreater(worse, 40)

    def test_same_family_streak_is_penalised_and_new_family_rewarded(self):
        comp = {k: 80 for k in sc.WEIGHTS}
        fresh = sc.ranking_score(comp, ["locks", "locks", "locks"], "elevator", set())
        repeat = sc.ranking_score(comp, ["elevator", "elevator", "locks"], "elevator", {"elevator"})
        self.assertGreater(fresh, repeat)

    def test_only_hard_defects_block(self):
        self.assertEqual(sc.hard_defects(GOOD_QA, GOOD_HOOK, 34.0), [])
        self.assertTrue(sc.hard_defects({**GOOD_QA, "pass": False, "issues": ["frozen"]}, GOOD_HOOK, 34.0))
        self.assertTrue(sc.hard_defects(GOOD_QA, GOOD_HOOK, 12.0))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg required")
class IngestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.jobs = self.root / "studio" / "jobs"
        self.jobs.mkdir(parents=True)
        self.store = ControlCenterStore(self.root / "queue.sqlite3")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def run_ingest(self, now=None):
        return ing.run_once(self.store, self.root / "studio", now)

    def test_full_path_ingest_gates_pass_then_auto_approve_after_waiting_period(self):
        studio_job(self.jobs, "j1")
        log = self.run_ingest()
        self.assertTrue(any(line.startswith("ingested") for line in log), log)
        job = self.store.connection.execute("SELECT * FROM jobs WHERE source_job_id='j1'").fetchone()
        job = dict(job)
        self.assertEqual(job["status"], "pending_review")
        self.assertEqual(job["policy_status"], "pass", job["policy_report"])
        self.assertEqual(job["quality_status"], "pass", job["quality_report"])
        self.assertEqual(job["youtube_privacy"], "private")
        self.assertGreater(job["candidate_score"], 60)
        # inside the waiting period: nothing happens
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=3))
        self.assertEqual(self.store.queue.get_job(job["id"])["status"], "pending_review")
        # after the waiting period: best-ranked video is approved by the studio rule, not as a human review
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=13))
        approved = self.store.queue.get_job(job["id"])
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["approval_source"], "studio_auto")
        self.assertEqual(approved["human_reviewed"], 0)
        status = json.loads((self.jobs / "j1" / "status.json").read_text(encoding="utf-8"))
        self.assertEqual(status["state"], "approved")

    def test_owner_decision_always_wins(self):
        studio_job(self.jobs, "j2")
        self.run_ingest()
        job_id = dict(self.store.connection.execute("SELECT id FROM jobs WHERE source_job_id='j2'").fetchone())["id"]
        self.store.queue.hold(job_id)
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=30))
        self.assertEqual(self.store.queue.get_job(job_id)["status"], "held")

    def test_withdrawn_video_is_not_auto_approved_again(self):
        studio_job(self.jobs, "j3")
        self.run_ingest()
        job_id = dict(self.store.connection.execute("SELECT id FROM jobs WHERE source_job_id='j3'").fetchone())["id"]
        self.store.connection.execute("UPDATE jobs SET approval_source='withdrawn' WHERE id=?", (job_id,))
        self.store.connection.commit()
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=30))
        self.assertEqual(self.store.queue.get_job(job_id)["status"], "pending_review")

    def test_hard_defect_is_rejected_and_not_ingested(self):
        studio_job(self.jobs, "j4", qa={**GOOD_QA, "pass": False, "issues": ["frozen video"]})
        log = self.run_ingest()
        self.assertTrue(any(line.startswith("rejected") for line in log), log)
        self.assertIsNone(self.store.connection.execute("SELECT 1 FROM jobs WHERE source_job_id='j4'").fetchone())
        self.assertEqual(json.loads((self.jobs / "j4" / "status.json").read_text(encoding="utf-8"))["state"], "rejected_auto")

    def test_reserve_target_limits_auto_approvals_and_best_first(self):
        self.store.set_setting("studio_reserve_target", "1")
        weak = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        weak["pool"] = {"topic_score": 40}
        studio_job(self.jobs, "weak", sb=weak)
        strong = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        strong["pool"] = {"topic_score": 95}
        studio_job(self.jobs, "strong", sb=strong)
        self.run_ingest()
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=13))
        rows = {r["source_job_id"]: r["status"] for r in self.store.connection.execute(
            "SELECT source_job_id,status FROM jobs WHERE source_job_id<>''")}
        self.assertEqual(rows["strong"], "approved")
        self.assertEqual(rows["weak"], "pending_review")

    def test_legacy_rows_with_source_job_id_are_never_touched(self):
        legacy = self.store.queue.create_job("legacy localized copy", "Legacy", "x")
        self.store.connection.execute(
            "UPDATE jobs SET source_job_id='abc123', status='pending_review', policy_status='pass', quality_status='pass', "
            "candidate_score=99, created_at='2026-01-01T00:00:00+00:00' WHERE id=?", (legacy["id"],))
        self.store.connection.commit()
        self.run_ingest(datetime.now(timezone.utc) + timedelta(hours=30))
        self.assertEqual(self.store.queue.get_job(legacy["id"])["status"], "pending_review")


if __name__ == "__main__":
    unittest.main()
