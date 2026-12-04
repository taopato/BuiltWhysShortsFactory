"""One-off repair (2026-12-04), ingest side of studio/v2/rerender_openings.py.

For every studio job that was re-drawn, refresh the EXISTING Control Center row in place (new video, thumbnail,
scores) and keep the owner's decision: an approved video stays approved, a pending one stays pending.
No new rows, so the pool never shows the same topic twice. Run inside the studio-ingest container.
"""
import json, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/MoneyPrinterTurbo")
from automation.control_center_store import ControlCenterStore  # noqa: E402
from automation.studio_ingest import ingest_one  # noqa: E402

JOBS = Path("/MoneyPrinterTurbo/storage/studio/jobs")
KEEP = ("status", "approval_source", "human_reviewed", "human_reviewed_at", "human_review_note", "is_reserve",
        "review_action", "decision_note")


def refresh(store, job_dir):
    marker = json.loads((job_dir / "rerender_openings.json").read_text(encoding="utf-8"))
    row_id = marker.get("control_center_job")
    if not row_id:
        return "no control center row"
    st = json.loads((job_dir / "status.json").read_text(encoding="utf-8"))
    if st.get("state") != "ready_for_review":
        return f"render ended as {st.get('state')}: row left as it was"
    store.connection.row_factory = sqlite3.Row
    row = dict(store.connection.execute("SELECT * FROM jobs WHERE id=?", (row_id,)).fetchone())
    store.connection.execute("UPDATE jobs SET status='rendering' WHERE id=?", (row_id,))
    store.connection.commit()
    try:
        result = ingest_one(store, JOBS, job_dir.name, datetime.now(timezone.utc), existing_job_id=row_id)
    finally:  # whatever happened, the owner's decision comes back
        store.connection.execute(f"UPDATE jobs SET {', '.join(k + '=?' for k in KEEP)} WHERE id=?",
                                 [row[k] for k in KEEP] + [row_id])
        store.connection.commit()
    store.refresh_quality(row_id)
    return result


def main():
    store = ControlCenterStore()
    deadline = time.time() + 4 * 3600
    while time.time() < deadline:
        todo = [p for p in sorted(JOBS.iterdir()) if (p / "rerender_openings.json").is_file()
                and not (p / "rerender_refreshed.json").is_file()]
        for p in todo:
            try:
                msg = refresh(store, p)
            except Exception as exc:
                msg = f"error: {exc}"
            (p / "rerender_refreshed.json").write_text(json.dumps({"result": msg}), encoding="utf-8")
            print(p.name, "->", msg, flush=True)
        if len(sys.argv) > 1 and sys.argv[1] == "--once":
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
