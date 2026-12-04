from __future__ import annotations

import argparse
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from control_center_store import ControlCenterStore
from review_queue import DEFAULT_DB


ROOT = Path(__file__).resolve().parents[1]


def _older_than(path: Path, cutoff: datetime) -> bool:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) < cutoff
    except OSError:
        return False


def cleanup(store: ControlCenterStore) -> tuple[int, int]:
    """Remove reproducible temporary files and expired failed production packs."""
    if store.setting("storage_cleanup_enabled", "true").lower() != "true":
        return 0, 0
    now = datetime.now(timezone.utc)
    rules = (
        (ROOT / "storage" / "local_videos", now - timedelta(hours=24), ("*.mp4", "*.part")),
        (ROOT / "storage" / "archives", now - timedelta(days=2), ("*-metadata.json", "*.part")),
        (ROOT / "storage", now - timedelta(days=2), ("**/*.part",)),
    )
    removed = bytes_freed = 0
    seen: set[Path] = set()
    for directory, cutoff, patterns in rules:
        if not directory.exists():
            continue
        for pattern in patterns:
            for path in directory.glob(pattern):
                if path in seen or not path.is_file() or not _older_than(path, cutoff):
                    continue
                seen.add(path)
                try:
                    size = path.stat().st_size
                    path.unlink()
                    removed += 1
                    bytes_freed += size
                except OSError:
                    continue

    pilots_root = (ROOT / "automation" / "pilots").resolve()
    protected: set[Path] = set()
    for row in store.connection.execute(
        """SELECT DISTINCT pilot_dir FROM jobs
           WHERE pilot_dir<>'' AND status NOT IN ('failed','rejected')"""
    ):
        try:
            protected.add(Path(str(row["pilot_dir"])).resolve())
        except OSError:
            continue
    expired_dirs: set[Path] = set()
    failed_cutoff = now - timedelta(hours=6)
    rejected_cutoff = now - timedelta(
        days=max(1, int(store.setting("rejected_local_retention_days", "7")))
    )
    for row in store.connection.execute(
        """SELECT j.pilot_dir,j.video_path,j.status,j.updated_at,
                  COALESCE(d.status,'') archive_status
           FROM jobs j LEFT JOIN drive_archives d ON d.job_id=j.id
           WHERE j.pilot_dir<>'' AND j.status IN ('failed','rejected')"""
    ):
        try:
            updated = datetime.fromisoformat(str(row["updated_at"]).replace("Z", "+00:00"))
            candidate = Path(str(row["pilot_dir"])).resolve()
        except (OSError, ValueError):
            continue
        cutoff = failed_cutoff if row["status"] == "failed" else rejected_cutoff
        final_video_exists = bool(
            str(row["video_path"] or "") and Path(str(row["video_path"])).is_file()
        )
        if (
            updated >= cutoff
            or (final_video_exists and row["archive_status"] not in {"archived", "skipped_no_media"})
            or candidate in protected
            or candidate == pilots_root
            or pilots_root not in candidate.parents
            or not candidate.is_dir()
        ):
            continue
        expired_dirs.add(candidate)
    for directory in expired_dirs:
        try:
            size = sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())
            file_count = sum(1 for path in directory.rglob("*") if path.is_file())
            shutil.rmtree(directory)
            removed += max(1, file_count)
            bytes_freed += size
        except OSError:
            continue
    return removed, bytes_freed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=21600)
    args = parser.parse_args()
    while True:
        store = ControlCenterStore(args.db)
        try:
            removed, freed = cleanup(store)
            detail = f"{removed} temporary files; {freed / (1024 * 1024):.1f} MiB freed"
            store.heartbeat("storage-cleanup-worker", detail=detail)
            if removed:
                store.event("info", "storage_cleanup", detail)
        except Exception as exc:
            store.heartbeat("storage-cleanup-worker", "error", str(exc))
            store.event("error", "storage_cleanup_failed", str(exc))
        finally:
            store.close()
        if args.once:
            return 0
        time.sleep(max(3600, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
