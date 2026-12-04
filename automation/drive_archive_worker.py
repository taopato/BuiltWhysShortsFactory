from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

import requests

from control_center_store import ControlCenterStore
from google_auth import headers
from notifier import notify
from review_queue import DEFAULT_DB, utc_now


ROOT = Path(__file__).resolve().parents[1]
TERMINAL_STATUSES = {"rejected", "failed"}


def ensure_table(store: ControlCenterStore) -> None:
    store.connection.execute(
        """CREATE TABLE IF NOT EXISTS drive_archives(
        job_id TEXT PRIMARY KEY, folder_id TEXT NOT NULL DEFAULT '', video_file_id TEXT NOT NULL DEFAULT '',
        metadata_file_id TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, error TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL)"""
    )
    store.connection.commit()


def create_folder(name: str, parent: str) -> str:
    metadata: dict[str, Any] = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent:
        metadata["parents"] = [parent]
    response = requests.post(
        "https://www.googleapis.com/drive/v3/files",
        params={"fields": "id"}, headers={**headers(), "Content-Type": "application/json"},
        json=metadata, timeout=60,
    )
    response.raise_for_status()
    return str(response.json()["id"])


def upload(path: Path, name: str, parent: str, mime: str | None = None) -> str:
    boundary = "builtwhys_" + uuid.uuid4().hex
    metadata = json.dumps({"name": name, "parents": [parent]}).encode()
    content = path.read_bytes()
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode() + metadata
        + f"\r\n--{boundary}\r\nContent-Type: {mime or mimetypes.guess_type(name)[0] or 'application/octet-stream'}\r\n\r\n".encode()
        + content + f"\r\n--{boundary}--\r\n".encode()
    )
    response = requests.post(
        "https://www.googleapis.com/upload/drive/v3/files",
        params={"uploadType": "multipart", "fields": "id"},
        headers={**headers(), "Content-Type": f"multipart/related; boundary={boundary}"}, data=body, timeout=1200,
    )
    response.raise_for_status()
    return str(response.json()["id"])


def ensure_drive_capacity(required_bytes: int) -> None:
    response = requests.get(
        "https://www.googleapis.com/drive/v3/about",
        params={"fields": "storageQuota"},
        headers=headers(),
        timeout=60,
    )
    response.raise_for_status()
    quota = response.json().get("storageQuota") or {}
    limit = int(quota.get("limit") or 0)
    usage = int(quota.get("usage") or 0)
    reserve = 1024 * 1024 * 1024
    if limit and limit - usage < required_bytes + reserve:
        raise RuntimeError(
            "Google Drive archive paused: less than 1 GiB would remain after this upload"
        )


def _category_folder(store: ControlCenterStore, root_folder: str, status: str) -> str:
    category = "Rejected and Failed" if status in TERMINAL_STATUSES else "Published"
    setting_key = (
        "google_drive_terminal_folder_id"
        if status in TERMINAL_STATUSES
        else "google_drive_published_folder_id"
    )
    folder_id = store.setting(setting_key)
    if not folder_id:
        folder_id = create_folder(category, root_folder)
        store.set_setting(setting_key, folder_id)
    return folder_id


def _safe_terminal_cleanup(store: ControlCenterStore, job: dict[str, Any]) -> tuple[int, int]:
    """Delete only archived terminal media that no active job still references."""
    if str(job.get("status") or "") not in TERMINAL_STATUSES:
        return 0, 0
    fields = ("video_path", "manifest_path", "thumbnail_path", "metadata_path", "pilot_dir")
    clauses: list[str] = []
    parameters: list[str] = [str(job["id"])]
    for field in fields:
        value = str(job.get(field) or "")
        if value:
            clauses.append(f"{field}=?")
            parameters.append(value)
    active_reference = (
        store.connection.execute(
            f"""SELECT 1 FROM jobs WHERE id<>? AND status NOT IN ('failed','rejected')
                AND ({' OR '.join(clauses)}) LIMIT 1""",
            parameters,
        ).fetchone()
        if clauses
        else None
    )
    if active_reference:
        # The active sibling remains the owner of the shared local files. The
        # terminal row is already archived, so detach its local pointers and
        # continue without deleting the shared media.
        store.connection.execute(
            """UPDATE jobs SET video_path='',manifest_path='',thumbnail_path='',
               metadata_path='',pilot_dir='',updated_at=? WHERE id=?""",
            (utc_now(), job["id"]),
        )
        store.connection.commit()
        return 0, 0

    allowed_roots = (
        (ROOT / "automation" / "pilots").resolve(),
        (ROOT / "storage" / "tasks").resolve(),
        (ROOT / "storage" / "local_videos").resolve(),
    )
    targets: set[Path] = set()
    pilot_value = str(job.get("pilot_dir") or "")
    if pilot_value:
        targets.add(Path(pilot_value).resolve())
    video_value = str(job.get("video_path") or "")
    if video_value:
        video = Path(video_value).resolve()
        targets.add(video.parent if (ROOT / "storage" / "tasks").resolve() in video.parents else video)
    for field in ("manifest_path", "thumbnail_path", "metadata_path"):
        value = str(job.get(field) or "")
        if value:
            targets.add(Path(value).resolve())

    removed = bytes_freed = 0
    for target in sorted(targets, key=lambda item: len(item.parts), reverse=True):
        if not target.exists() or not any(root == target or root in target.parents for root in allowed_roots):
            continue
        try:
            if target.is_dir():
                files = [path for path in target.rglob("*") if path.is_file()]
                bytes_freed += sum(path.stat().st_size for path in files)
                removed += len(files)
                shutil.rmtree(target)
            elif target.is_file():
                bytes_freed += target.stat().st_size
                target.unlink()
                removed += 1
        except OSError:
            continue
    store.connection.execute(
        """UPDATE jobs SET video_path='',manifest_path='',thumbnail_path='',
           metadata_path='',pilot_dir='',updated_at=? WHERE id=?""",
        (utc_now(), job["id"]),
    )
    store.connection.commit()
    return removed, bytes_freed


def _record_without_upload(
    store: ControlCenterStore,
    job: dict[str, Any],
    status: str,
    error: str = "",
    existing: sqlite3.Row | None = None,
) -> None:
    store.connection.execute(
        """INSERT INTO drive_archives(
             job_id,folder_id,video_file_id,metadata_file_id,status,error,updated_at
           ) VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(job_id) DO UPDATE SET
             folder_id=excluded.folder_id,video_file_id=excluded.video_file_id,
             metadata_file_id=excluded.metadata_file_id,status=excluded.status,
             error=excluded.error,updated_at=excluded.updated_at""",
        (
            job["id"],
            str(existing["folder_id"]) if existing else "",
            str(existing["video_file_id"]) if existing else "",
            str(existing["metadata_file_id"]) if existing else "",
            status,
            error[:2000],
            utc_now(),
        ),
    )
    store.connection.commit()


def archive(store: ControlCenterStore, job: dict[str, Any]) -> None:
    root_folder = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "").strip() or store.setting("google_drive_folder_id")
    if not root_folder:
        root_folder = create_folder("BuiltWhys Archive", "")
        store.set_setting("google_drive_folder_id", root_folder)
    ensure_drive_capacity(Path(job["video_path"]).stat().st_size)
    parent_folder = _category_folder(store, root_folder, str(job.get("status") or ""))
    folder = create_folder(
        f"{job['id']}-{job.get('language','en-US')}-{job.get('status','archive')}",
        parent_folder,
    )
    package_path = ROOT / "storage" / "archives" / f"{job['id']}-metadata.json"
    package_path.parent.mkdir(parents=True, exist_ok=True)
    package = dict(job)
    package["drive_archive_reason"] = str(job.get("status") or "")
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    video_id = upload(Path(job["video_path"]), f"{job['id']}-master.mp4", folder, "video/mp4")
    metadata_id = upload(package_path, "metadata.json", folder, "application/json")
    for field, target in (("manifest_path", "sources.json"), ("metadata_path", "social_metadata.json"),
                          ("thumbnail_path", "thumbnail.jpg")):
        candidate = Path(job.get(field) or "")
        if candidate.is_file():
            upload(candidate, target, folder)
    store.connection.execute(
        """INSERT INTO drive_archives(job_id,folder_id,video_file_id,metadata_file_id,status,updated_at)
           VALUES (?,?,?,?, 'archived', ?) ON CONFLICT(job_id) DO UPDATE SET folder_id=excluded.folder_id,
           video_file_id=excluded.video_file_id,metadata_file_id=excluded.metadata_file_id,status='archived',
           error='',updated_at=excluded.updated_at""",
        (job["id"], folder, video_id, metadata_id, utc_now()),
    )
    store.connection.commit()
    removed, freed = _safe_terminal_cleanup(store, job)
    store.event(
        "info",
        "drive_archived",
        f"{job.get('status','Video')} video archived to Google Drive; "
        f"{removed} local files and {freed / (1024 * 1024):.1f} MiB removed",
        job["id"],
        folder_id=folder,
    )
    package_path.unlink(missing_ok=True)


def process_once(store: ControlCenterStore) -> bool:
    # A 'failed' job that already went out on some platform (e.g. YouTube ok, Instagram failed) or that has a retry
    # planned is NOT finished: archiving it cleared its local paths and made the retry impossible (2026-12-04).
    ensure_table(store)
    row = store.connection.execute(
        """SELECT j.* FROM jobs j LEFT JOIN drive_archives d ON d.job_id=j.id
           WHERE j.status IN ('published','rejected','failed')
             AND (d.status IS NULL OR d.status='failed')
             AND NOT (j.status='failed' AND (
                 EXISTS (SELECT 1 FROM publications p WHERE p.job_id=j.id AND p.status='published')
                 OR EXISTS (SELECT 1 FROM schedule_entries s WHERE s.job_id=j.id AND s.status='planned')))
           ORDER BY CASE j.status WHEN 'rejected' THEN 0 WHEN 'failed' THEN 1 ELSE 2 END,
                    j.updated_at LIMIT 1"""
    ).fetchone()
    if not row:
        cleanup_row = store.connection.execute(
            """SELECT j.* FROM jobs j JOIN drive_archives d ON d.job_id=j.id
               WHERE j.status IN ('rejected','failed')
                 AND d.status IN ('archived','skipped_no_media')
                 AND NOT (j.status='failed' AND (
                     EXISTS (SELECT 1 FROM publications p WHERE p.job_id=j.id AND p.status='published')
                     OR EXISTS (SELECT 1 FROM schedule_entries s WHERE s.job_id=j.id AND s.status='planned')))
                 AND (j.video_path<>'' OR j.manifest_path<>'' OR j.thumbnail_path<>''
                      OR j.metadata_path<>'' OR j.pilot_dir<>'')
               ORDER BY j.updated_at LIMIT 1"""
        ).fetchone()
        if not cleanup_row:
            return False
        cleanup_job = store.job(cleanup_row["id"])
        removed, freed = _safe_terminal_cleanup(store, cleanup_job)
        if removed:
            store.event(
                "info",
                "archived_local_cleanup",
                f"{removed} archived local files and {freed / (1024 * 1024):.1f} MiB removed",
                cleanup_job["id"],
            )
        return True
    job = store.job(row["id"])
    try:
        video_path = Path(str(job.get("video_path") or ""))
        if not video_path.is_file():
            _record_without_upload(
                store,
                job,
                "skipped_no_media",
                "No completed local MP4 existed; reproducible intermediates were removed",
            )
            removed, freed = _safe_terminal_cleanup(store, job)
            if removed:
                store.event(
                    "info",
                    "terminal_intermediates_removed",
                    f"No final MP4; {removed} intermediate files and "
                    f"{freed / (1024 * 1024):.1f} MiB removed",
                    job["id"],
                )
            return True
        existing = store.connection.execute(
            """SELECT d.* FROM drive_archives d JOIN jobs other ON other.id=d.job_id
               WHERE other.id<>? AND other.video_path=? AND d.status='archived'
               LIMIT 1""",
            (job["id"], str(job.get("video_path") or "")),
        ).fetchone()
        if existing:
            _record_without_upload(store, job, "archived", existing=existing)
            _safe_terminal_cleanup(store, job)
            return True
        archive(store, job)
    except Exception as exc:
        store.connection.execute(
            """INSERT INTO drive_archives(job_id,status,error,updated_at) VALUES (?,'failed',?,?)
               ON CONFLICT(job_id) DO UPDATE SET status='failed',error=excluded.error,updated_at=excluded.updated_at""",
            (job["id"], str(exc)[:2000], utc_now()),
        )
        store.connection.commit()
        raise
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=300)
    args = parser.parse_args()
    while True:
        store = ControlCenterStore(args.db)
        try:
            google_ready = all(os.environ.get(key, "").strip() for key in (
                "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN"
            ))
            if google_ready:
                store.heartbeat("drive-archive-worker")
                processed = process_once(store)
            else:
                store.heartbeat("drive-archive-worker", "disabled", "Google OAuth is not configured")
                processed = False
        except Exception as exc:
            store.heartbeat("drive-archive-worker", "error", str(exc))
            store.event("error", "drive_archive", str(exc))
            processed = False
            if args.once:
                return 2
        finally:
            store.close()
        if args.once:
            return 0
        if not processed:
            time.sleep(max(60, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
