"""Studio side of the owner's topic list (automation/owner_topics.py writes it from the Control Center).
The worker takes the owner's topics before the research pool: same file, same ids, same order rules."""
import json, os
from pathlib import Path

STUDIO = Path(os.environ.get("BW_STUDIO_DIR", "/data/storage/studio"))


def _load(studio=STUDIO):
    try:
        return json.loads((studio / "owner_topics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"topics": []}


def _save(data, studio=STUDIO):
    p = studio / "owner_topics.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def choose(studio=STUDIO):
    def key(t):
        mr = t.get("manual_rank")
        return (mr if mr is not None else 10_000, -t.get("score", 0), t.get("added_at", 0))
    ready = [t for t in _load(studio).get("topics", []) if t.get("state") == "pending" and t.get("family")]
    return sorted(ready, key=key)[0] if ready else None


def mark(tid, state, job="", studio=STUDIO):
    data = _load(studio)  # re-read: the owner may have edited the list meanwhile
    for t in data.get("topics", []):
        if t["id"] == tid:
            t["state"] = state
            if job:
                t["job"] = job
    _save(data, studio)
