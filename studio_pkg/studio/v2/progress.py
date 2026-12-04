"""Step-by-step progress of one studio job, read by the Control Center (automation/studio_progress.py).

<job>/progress.json   {"steps": {key: {"state": pending|active|done|failed, "started": ts, "ended": ts}}, ...}
<job>/render_progress.json  written by common.render every few frames: {"frame": i, "total": n, "started": ts}
"""
import json, os, time

STEPS = [("script", "Senaryo ve doğruluk"), ("voice", "Seslendirme"), ("timeline", "Zaman çizelgesi"),
         ("hook", "Açılış kontrolü"), ("render", "Görüntü çizimi"), ("mix", "Ses miksajı"), ("qa", "Kalite kontrolü")]
_job = None


def _path():
    return os.path.join(_job, "progress.json")


def _load():
    try:
        return json.load(open(_path(), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(d):
    d["updated"] = time.time()
    tmp = _path() + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, _path())


def begin(job_dir, title="", kind="new"):
    global _job
    _job = job_dir
    d = {"title": title, "kind": kind, "started": time.time(), "result": "",
         "steps": {k: {"state": "pending"} for k, _ in STEPS}}
    old = _load()
    if old.get("steps"):  # resumed job: keep finished steps
        for k, v in old["steps"].items():
            if v.get("state") == "done":
                d["steps"][k] = v
        d["started"] = old.get("started", d["started"])
    _save(d)


def step(key):
    if not _job:
        return
    d = _load()
    now = time.time()
    for k, v in d.get("steps", {}).items():
        if v.get("state") == "active":
            v.update(state="done", ended=now)
    d.setdefault("steps", {})[key] = {"state": "active", "started": now}
    _save(d)


def finish(result, reason=""):
    if not _job:
        return
    d = _load()
    now = time.time()
    for v in d.get("steps", {}).values():
        if v.get("state") == "active":
            v.update(state="done" if result == "ready_for_review" else "failed", ended=now)
    d.update(result=result, reason=reason[:300], finished=now)
    _save(d)
