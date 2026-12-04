"""Studio -> Control Center bridge.

Runs next to the Control Center (same image, same storage volume) and every minute:
  1. ingests studio jobs whose status.json says ready_for_review into the approval queue (pending_review),
     with a truthful originality manifest, measured scores and a ranking score;
  2. auto-approves the best-ranked pending studio videos ONLY if the owner has not acted on them for
     `studio_auto_approve_after_hours` (owner approval / rejection / hold always wins, see below);
  3. mirrors the Control Center status back into the studio job's status.json so the studio worker knows
     how many finished videos are waiting.

Owner always wins: a video that is approved, rejected, held or revision-requested by the owner is never touched.
A video the owner pulled back from the reserve (approval_source='withdrawn') is never auto-approved again.
Publishing stays behind the existing double lock; this service never publishes anything.
Settings (Control Center `settings` table, defaults created on first run, never overwritten):
  studio_auto_approve_enabled=true   studio_auto_approve_after_hours=12
  studio_auto_approve_min_score=60   studio_reserve_target=6
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from automation.control_center_store import ControlCenterStore
    from automation.review_queue import QueueError, utc_now
    import automation.studio_scoring as scoring
except ImportError:  # running as a script inside the container working dir
    from control_center_store import ControlCenterStore
    from review_queue import QueueError, utc_now
    import studio_scoring as scoring

DEFAULT_SETTINGS = {
    "studio_auto_approve_enabled": "true",
    "studio_auto_approve_after_hours": "12",
    "studio_auto_approve_min_score": "60",
    "studio_reserve_target": "6",
}
FAMILY_BEATS = {
    "pressure_shape": {"airplane", "window", "panel", "compare", "vessel", "crack_stop"},
    "locks": {"lock_intro", "lock_pins", "lock_turn"},
    "measuring": {"tape_hook"},
    "elevator": {"elev_shaft", "elev_governor", "elev_brake"},
    "plumbing": {"drain_trap"},
    "engine": {"engine"},
    "gears": {"gears"},
    "stapler": {"stapler"},
    "seatbelt": {"seatbelt"},
}
OPENERS = {"elev_shaft", "lock_intro", "tape_hook", "airplane", "vessel", "drain_trap", "engine", "gears", "stapler", "seatbelt"}
DEFAULT_TAGS = ["shorts", "howitworks", "engineering", "science"]
# A studio row is recognised by its manifest living in a studio job folder. `source_job_id` alone is NOT enough:
# the legacy pipeline also uses it for localized copies.
STUDIO_ROW = "source_job_id<>'' AND replace(manifest_path, char(92), '/') LIKE '%/studio/jobs/%/manifest.json'"
STATUS_BACK = {"approved": "approved", "published": "published", "publish_pending": "approved",
               "rejected": "rejected_by_owner", "failed": "rejected_by_owner"}


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def probe_duration(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, timeout=45)
    return float((out.stdout or "0").strip() or 0)


def make_thumbnail(video: Path, out: Path) -> str:
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.4", "-i", str(video), "-frames:v", "1",
                        "-q:v", "3", str(out)], check=True, timeout=60)
        return str(out) if out.is_file() else ""
    except Exception:
        return ""


def hashtags(tags: list[str]) -> str:
    seen, out = set(), []
    for t in [*tags, *DEFAULT_TAGS]:
        t = re.sub(r"[^A-Za-z0-9]", "", str(t)).lower()
        if t and t not in seen:
            seen.add(t)
            out.append("#" + t)
    return " ".join(out[:8])


def description(sb: dict[str, Any]) -> str:
    meta = sb.get("metadata", {})
    sources = []
    for claim in sb.get("claims", []):
        url = claim.get("source")
        if url and url not in sources:
            sources.append(url)
    body = [str(meta.get("description", "")).strip(), "", "What you just saw: " + str(sb.get("closer", {}).get("line", "")),
            "", "BuiltWhys explains why everyday objects are built the way they are.", "", "Sources:"]
    body += [f"- {u}" for u in sources]
    return "\n".join(line for line in body)


def factual_score(factcheck: dict[str, Any], sources: int) -> int:
    if not factcheck.get("ok"):
        return 0
    return 80 if "hand-made" in str(factcheck.get("note", "")) else 88 if sources >= 2 else 70


def family_of(job_dir: Path) -> str:
    return str((read_json(job_dir / "storyboard.json", {}) or {}).get("family", ""))


def ingest_one(store: ControlCenterStore, studio_jobs: Path, name: str, now: datetime,
               existing_job_id: str = "") -> str:
    job_dir = studio_jobs / name
    sb = read_json(job_dir / "storyboard.json", {})
    auto_qa = read_json(job_dir / "auto_qa.json", {})
    hook_qa = read_json(job_dir / "hook_qa.json", {})
    factcheck = read_json(job_dir / "factcheck.json", {})
    video = job_dir / "final.mp4"
    if not (sb and video.is_file()):
        return "skipped: incomplete job folder"
    duration = probe_duration(video)
    defects = scoring.hard_defects(auto_qa, hook_qa, duration)
    sources = [c for c in sb.get("claims", []) if c.get("source")]
    if len({c["source"] for c in sources}) < 2:
        defects.append("fewer than 2 distinct fact sources")
    if defects:
        write_json(job_dir / "ingest_rejected.json", {"defects": defects, "at": utc_now()})
        store.event("warning", "studio_rejected", "Studio video not ingested: " + "; ".join(defects[:3]), existing_job_id)
        status = read_json(job_dir / "status.json", {})
        status.update(state="rejected_auto", reasons=defects)
        write_json(job_dir / "status.json", status)
        return "rejected: " + "; ".join(defects[:2])

    meta = sb.get("metadata", {})
    script = " ".join(l for c in sb.get("chapters", []) for l in c.get("lines", [])) + " " + sb.get("closer", {}).get("line", "")
    if existing_job_id:  # a revision row already exists and is in 'rendering'
        job_id = existing_job_id
        store.update_job(job_id, {"title": str(meta.get("title") or name), "script": script})
    else:
        job = store.queue.create_job(topic=str(meta.get("title") or sb.get("topic_label") or name),
                                     title=str(meta.get("title") or name), script=script)
        job_id = job["id"]
    manifest_path = job_dir / "manifest.json"
    assets = [{
        "type": "procedural_animation", "source_url": f"local://studio/jobs/{name}#chapter-{i}",
        "license": "Original work by BuiltWhys (project renderer, no third-party footage)",
        "commercial_use": True, "description": str(c.get("title", "")),
    } for i, c in enumerate(sb["chapters"])]
    manifest = {"studio_original": True, "ai_disclosure_required": True, "assets": assets,
                "fact_sources": [{"url": c["source"], "claim": c.get("text", "")} for c in sources],
                "voice": "Kokoro (Apache-2.0) synthetic voice", "studio_job": name,
                "studio_scores": scoring.studio_scores_for_gate(
                    {"technical": 0, "hook": 0, "visual_relevance": 0, "alignment": 0, "visual_interest": 0,
                     "topic_interest": 0, "originality": 0})}
    write_json(manifest_path, manifest)
    if not existing_job_id:
        store.queue.start_render(job_id)
    store.queue.attach_render(job_id, video, manifest_path)
    thumb = make_thumbnail(video, job_dir / "thumbnail.jpg")
    store.update_job(job_id, {
        "description": description(sb), "hashtags": hashtags(meta.get("tags", [])), "language": "en-US",
        "platforms": "youtube", "youtube_privacy": "private", "source_job_id": name, "channel_key": "builtwhys",
        "metadata_path": str(job_dir / "metadata.json"), "thumbnail_path": thumb,
    })
    policy = store.refresh_policy(job_id)
    components = scoring.build_components(
        auto_qa=auto_qa, hook_qa=hook_qa, storyboard=sb, duration=duration, originality=int(policy["score"]),
        family_beats=FAMILY_BEATS.get(sb.get("family", ""), {sb.get("family", "")}),  # owner drawing: beat = family
        distinctive_openers=OPENERS | ({sb.get("family", "")} - {""}))
    manifest["studio_scores"] = scoring.studio_scores_for_gate(components, factual_score(factcheck, len(sources)))
    manifest["studio_components"] = components
    write_json(manifest_path, manifest)
    quality = store.refresh_quality(job_id)
    recent = recent_families(store, studio_jobs)
    seen_week = families_since(store, studio_jobs, now, days=7, exclude=job_id)
    rank = scoring.ranking_score(components, recent, str(sb.get("family", "")), seen_week)
    viral = scoring.viral_estimate(components=components, timeline=read_json(job_dir / "timeline.json", {}) or {},
                                   storyboard=sb, duration=duration, auto_qa=auto_qa)
    write_json(job_dir / "viral.json", viral)
    rank = round(0.7 * rank + 0.3 * viral["score"])
    store.update_job(job_id, {"candidate_score": rank,
                              "candidate_report": json.dumps({"components": components, "ranking": rank,
                                                              "viral": viral, "formula": scoring.WEIGHTS},
                                                             ensure_ascii=False)})
    store.event("info", "studio_ingested",
                f"Studio video ingested: rank {rank}, policy {policy['status']}, quality {quality['status']}", job_id)
    status = read_json(job_dir / "status.json", {})
    status.update(control_center_job=job_id, ranking=rank)
    write_json(job_dir / "status.json", status)
    return f"ingested {name} -> {job_id} rank={rank} policy={policy['status']} quality={quality['status']}"


def _studio_rows(store: ControlCenterStore, statuses: tuple[str, ...]) -> list[dict[str, Any]]:
    marks = ",".join("?" for _ in statuses)
    rows = store.connection.execute(
        f"SELECT * FROM jobs WHERE {STUDIO_ROW} AND status IN ({marks}) ORDER BY updated_at DESC", statuses).fetchall()
    return [dict(r) for r in rows]


def recent_families(store: ControlCenterStore, studio_jobs: Path, limit: int = 3) -> list[str]:
    rows = _studio_rows(store, ("approved", "publish_pending", "published"))
    return [family_of(studio_jobs / r["source_job_id"]) for r in rows[:limit]]


def families_since(store: ControlCenterStore, studio_jobs: Path, now: datetime, days: int, exclude: str = "") -> set[str]:
    out = set()
    for r in _studio_rows(store, ("pending_review", "approved", "publish_pending", "published")):
        if r["id"] == exclude:
            continue
        try:
            age = (now - datetime.fromisoformat(r["created_at"])).days
        except ValueError:
            continue
        if age < days:
            out.add(family_of(studio_jobs / r["source_job_id"]))
    return out


NOT_FOR_STUDIO = {"stock_only": "Studio videoları stok görüntü kullanmaz; bu revizyon türü uygulanamaz."}


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _restore_parent(store: ControlCenterStore, parent_id: str) -> None:
    if parent_id:
        try:
            if store.queue.get_job(parent_id)["status"] == "held":
                store.queue._transition(parent_id, "pending_review")
        except QueueError:
            pass


def handle_revisions(store: ControlCenterStore, studio_dir: Path, now: datetime) -> list[str]:
    """Owner revision requests -> studio queue; finished revisions -> back onto the same Control Center row."""
    log: list[str] = []
    rev_dir = studio_dir / "revisions"
    for r in _studio_rows(store, ("revision_requested",)):
        kind = str(r.get("review_action") or "full")
        note = str(r.get("revision_note") or r.get("decision_note") or "").strip()
        parent_id = str(r.get("parent_job_id") or "")
        if kind == "topic":
            store.queue.decide(r["id"], "rejected", "Konu sahibi tarafından beğenilmedi: " + note)
            try:
                if store.queue.get_job(parent_id)["status"] == "held":
                    store.queue.decide(parent_id, "rejected", "Konu sahibi tarafından beğenilmedi")
            except QueueError:
                pass
            _append_jsonl(studio_dir / "topic_feedback.jsonl", {"at": utc_now(), "studio_job": r["source_job_id"],
                          "family": family_of(studio_dir / "jobs" / r["source_job_id"]), "title": r["title"], "note": note})
            store.event("info", "studio_topic_rejected", "Konu reddedildi; benzer konular öne çıkarılmayacak", r["id"])
            log.append(f"topic rejected {r['id']}")
        elif kind in NOT_FOR_STUDIO:
            store.queue.decide(r["id"], "rejected", NOT_FOR_STUDIO[kind])
            _restore_parent(store, parent_id)
            log.append(f"revision not applicable {r['id']}")
        else:
            rev_dir.mkdir(parents=True, exist_ok=True)
            write_json(rev_dir / f"{r['id']}.json", {"rev_id": r["id"], "parent_job": r["source_job_id"], "type": kind,
                                                    "note": note, "state": "queued", "requested_at": utc_now()})
            store.queue.start_render(r["id"])
            store.event("info", "studio_revision_queued", f"Revizyon studio'ya gönderildi ({kind})", r["id"])
            log.append(f"revision queued {r['id']} ({kind})")
    if rev_dir.is_dir():
        for p in sorted(rev_dir.glob("*.json")):
            rev = read_json(p, {}) or {}
            state = rev.get("state")
            if state not in {"done", "needs_developer", "failed"} or rev.get("applied"):
                continue
            rev_id = rev["rev_id"]
            try:
                row = store.queue.get_job(rev_id)
            except QueueError:
                rev["applied"] = "row missing"
                write_json(p, rev)
                continue
            parent_id = str(row.get("parent_job_id") or "")
            if state == "done" and row["status"] == "rendering":
                result = ingest_one(store, studio_dir / "jobs", rev["job"], now, existing_job_id=rev_id)
                if result.startswith("ingested"):
                    store.update_job(rev_id, {"revision_note": (row.get("revision_note") or "") +
                                              (f"\nYapılan: {rev.get('changed')}" if rev.get("changed") else "")})
                    store.event("info", "studio_revision_ready", "Revizyon hazır: " + str(rev.get("changed", ""))[:200], rev_id)
                else:
                    _restore_parent(store, parent_id)
                log.append(f"revision {rev_id}: {result}")
            elif row["status"] == "rendering":
                reason = str(rev.get("reason") or "Revizyon tamamlanamadı")
                store.queue.mark_failed(rev_id, reason)
                _restore_parent(store, parent_id)
                if state == "needs_developer":
                    _append_jsonl(studio_dir / "developer_requests.jsonl", {"at": utc_now(), "rev_id": rev_id,
                                  "studio_job": rev.get("parent_job"), "note": rev.get("note"), "reason": reason})
                store.event("warning", "studio_revision_" + state, reason[:240], rev_id)
                log.append(f"revision {rev_id}: {state}")
            rev["applied"] = utc_now()
            write_json(p, rev)
    return log


def setting_bool(store: ControlCenterStore, key: str) -> bool:
    return store.setting(key, DEFAULT_SETTINGS[key]).strip().lower() in {"1", "true", "yes", "on"}


def auto_approve(store: ControlCenterStore, now: datetime) -> list[str]:
    if not setting_bool(store, "studio_auto_approve_enabled"):
        return []
    after = float(store.setting("studio_auto_approve_after_hours", DEFAULT_SETTINGS["studio_auto_approve_after_hours"]))
    floor = int(store.setting("studio_auto_approve_min_score", DEFAULT_SETTINGS["studio_auto_approve_min_score"]))
    target = int(store.setting("studio_reserve_target", DEFAULT_SETTINGS["studio_reserve_target"]))
    reserve = len([r for r in _studio_rows(store, ("approved",)) if r["is_reserve"]])
    done: list[str] = []
    if reserve >= target:
        return done
    pending = _studio_rows(store, ("pending_review",))
    eligible = []
    for r in pending:
        if r.get("approval_source") == "withdrawn":
            continue
        if "not_checked" in (r["policy_status"], r["quality_status"]):  # owner edited title/script in the panel
            store.refresh_policy(r["id"])
            store.refresh_quality(r["id"])
            r = dict(store.queue.get_job(r["id"]))
        if r["policy_status"] != "pass" or r["quality_status"] != "pass":
            continue
        if int(r["candidate_score"] or 0) < floor:
            continue
        try:
            age_h = (now - datetime.fromisoformat(r["created_at"])).total_seconds() / 3600
        except ValueError:
            continue
        if age_h >= after:
            eligible.append(r)
    eligible.sort(key=lambda r: (-int(r["candidate_score"] or 0), r["created_at"]))
    for r in eligible:
        if reserve >= target:
            break
        store.queue.decide(r["id"], "approved", "Automatically approved: best-ranked studio video, owner did not act in time")
        store.connection.execute(
            """UPDATE jobs SET is_reserve=1,human_reviewed=0,approval_source='quality_gate',
               human_review_note='Automated: ranked among the best, owner had not acted within the waiting period',
               updated_at=? WHERE id=?""", (utc_now(), r["id"]))
        store.connection.commit()
        # 'quality_gate' is the label the scheduler and publisher accept for automated approvals; the event kind
        # below records that the studio waiting-period rule (not the old instant rule) approved it.
        store.event("info", "studio_auto_approved",
                    f"Auto-approved (rank {r['candidate_score']}) after {after:g}h without owner action", r["id"])
        reserve += 1
        done.append(r["id"])
    return done


def _rejected_studio_rows(store: ControlCenterStore, studio_jobs: Path) -> list[dict[str, Any]]:
    """The panel clears manifest_path when the owner rejects, so rejected studio rows are found by their studio folder."""
    rows = store.connection.execute(
        "SELECT * FROM jobs WHERE source_job_id<>'' AND status IN ('rejected','failed')").fetchall()
    return [dict(r) for r in rows if (studio_jobs / str(r["source_job_id"]) / "storyboard.json").is_file()]


def sync_back(store: ControlCenterStore, studio_jobs: Path) -> int:
    changed = 0
    rows = {r["id"]: r for r in _studio_rows(store, tuple(STATUS_BACK))}
    rows.update({r["id"]: r for r in _rejected_studio_rows(store, studio_jobs)})
    for r in rows.values():
        p = studio_jobs / r["source_job_id"] / "status.json"
        st = read_json(p)
        if st and st.get("state") != STATUS_BACK[r["status"]]:
            st["state"] = STATUS_BACK[r["status"]]
            write_json(p, st)
            changed += 1
            note = str(r.get("decision_note", ""))
            if r["status"] == "rejected" and not note.startswith(("Konu sahibi", "[system]")):
                # an owner rejection is a topic signal for the viral pool (topic revisions already log their own)
                _append_jsonl(studio_jobs.parent / "topic_feedback.jsonl", {
                    "at": utc_now(), "studio_job": r["source_job_id"], "family": family_of(studio_jobs / r["source_job_id"]),
                    "title": r["title"], "note": str(r.get("decision_note", ""))[:200], "source": "panel_reject"})
    return changed


def run_once(store: ControlCenterStore, studio_dir: Path, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc)
    jobs_dir = studio_dir / "jobs"
    log: list[str] = []
    for key, value in DEFAULT_SETTINGS.items():
        if not store.settings().get(key):
            store.set_setting(key, value)
    known = {r["source_job_id"] for r in store.connection.execute(
        f"SELECT source_job_id FROM jobs WHERE {STUDIO_ROW}").fetchall()}
    if jobs_dir.is_dir():
        for p in sorted(jobs_dir.iterdir()):
            st = read_json(p / "status.json", {})
            if (st.get("state") == "ready_for_review" and p.name not in known and not st.get("control_center_job")
                    and not st.get("revision_of")):
                try:
                    log.append(ingest_one(store, jobs_dir, p.name, now))
                except (QueueError, OSError, KeyError, ValueError) as exc:
                    log.append(f"error {p.name}: {exc}")
                    store.event("error", "studio_ingest_failed", f"{p.name}: {exc}"[:300], "")
        log.extend(handle_revisions(store, studio_dir, now))
        for job_id in auto_approve(store, now):
            log.append(f"auto-approved {job_id}")
        if sync_back(store, jobs_dir):
            log.append("status mirrored back to studio")
    store.heartbeat("studio-ingest", "ok", f"{len(log)} actions")
    return log


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--studio-dir", default=os.environ.get("BW_STUDIO_DIR", "/MoneyPrinterTurbo/storage/studio"))
    ap.add_argument("--interval", type=int, default=60)
    a = ap.parse_args()
    store = ControlCenterStore()
    while True:
        try:
            for line in run_once(store, Path(a.studio_dir)):
                print(line, flush=True)
        except Exception as exc:  # keep the loop alive; the reason lands in the heartbeat
            print("ingest error:", exc, file=sys.stderr, flush=True)
            try:
                store.heartbeat("studio-ingest", "error", str(exc)[:200])
            except Exception:
                pass
        if a.once:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
