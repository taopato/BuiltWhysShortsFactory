"""End-to-end check of every Control Center route and job action, against a COPY of the live database.

Run inside a throwaway container built from the panel image (same code + the studio mounts):
    python3 automation/e2e_control_center.py
Nothing reaches YouTube/Meta: publishing only writes a schedule row in the copy; external refresh routes are skipped.
Prints one line per check and exits 1 if anything failed.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import automation.control_center_api as api  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((ok, name, detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  -- {detail}" if detail else ""), flush=True)


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    db = tmp / "queue.sqlite3"
    src = sqlite3.connect(str(api.DB_PATH))
    dst = sqlite3.connect(str(db))
    src.backup(dst)
    src.close()
    dst.close()
    api.DB_PATH = db
    api.app.dependency_overrides[api.authenticate] = lambda: "e2e"
    c = TestClient(api.app)

    def get(path, expect=200, name=None):
        r = c.get(path)
        check(name or f"GET {path}", r.status_code == expect, f"{r.status_code} {r.text[:160] if r.status_code != expect else ''}")
        return r

    for p in ("/healthz", "/about", "/privacy", "/terms", "/data-deletion", "/", "/api/me", "/api/dashboard",
              "/api/factory", "/api/schedule", "/api/slots", "/api/settings", "/api/analytics",
              "/api/studio/progress", "/assets/app.js", "/assets/production.js", "/assets/policy-ui.js"):
        get(p)
    for f in ("pending", "pool", "rejected", "published"):
        for so in ("score_desc", "newest", "views_desc"):
            get(f"/api/jobs?view={f}&sort={so}", name=f"GET /api/jobs view={f} sort={so}")

    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    studio = [dict(r) for r in con.execute(
        "SELECT * FROM jobs WHERE source_job_id<>'' AND replace(manifest_path,char(92),'/') LIKE '%/studio/jobs/%' "
        "AND status IN ('pending_review','approved') ORDER BY created_at")]
    check("studio videos present in copy", len(studio) >= 2, f"{len(studio)} found")
    if len(studio) < 2:
        return report()
    a, b = studio[0], studio[-1]
    for j in (a, b):
        r = get(f"/api/jobs/{j['id']}", name=f"GET job detail {j['title'][:30]}")
        if r.status_code == 200:
            d = r.json()
            check(f"detail media_available {j['title'][:30]}", bool(d.get("media_available")), str(d.get("media_error", "")))
        r = c.get(f"/api/jobs/{j['id']}/video", headers={"Range": "bytes=0-1023"})
        check(f"video streams {j['title'][:30]}", r.status_code in (200, 206) and len(r.content) > 0, str(r.status_code))
        get(f"/api/jobs/{j['id']}/thumbnail", name=f"thumbnail {j['title'][:30]}")

    def act(job_id, action, expect=200, **kw):
        body = {"action": action, **kw}
        r = c.post(f"/api/jobs/{job_id}/action", json=body)
        check(f"action {action} {json.dumps(kw)[:60]}", r.status_code == expect, f"{r.status_code} {r.text[:200]}")
        return r

    def status(job_id):
        return con.execute("SELECT status,is_reserve,human_reviewed FROM jobs WHERE id=?", (job_id,)).fetchone()

    jid = a["id"] if a["status"] == "pending_review" else b["id"]
    if status(jid)["status"] == "approved":
        act(jid, "unreserve")
    # what the browser sends today (no human_confirmed) vs. with confirmation
    r = c.post(f"/api/jobs/{jid}/action", json={"action": "approve", "note": ""})
    check("approve without the 'I watched it' tick is refused (the UI sends it when ticked)", r.status_code == 409,
          f"{r.status_code}")
    if status(jid)["status"] != "approved":
        act(jid, "approve", human_confirmed=True)
    check("approved after approve", status(jid)["status"] == "approved", str(dict(status(jid))))
    act(jid, "publish_now")
    row = con.execute("SELECT scheduled_at,source FROM schedule_entries WHERE job_id=? AND status='planned' "
                      "ORDER BY scheduled_at LIMIT 1", (jid,)).fetchone()
    check("publish_now creates an immediate schedule row", bool(row), str(dict(row) if row else None))
    act(jid, "unreserve")
    check("unreserve -> back to review", status(jid)["status"] == "pending_review", str(dict(status(jid))))
    act(jid, "approve", human_confirmed=True)
    act(jid, "reserve")
    # metadata edit
    r = c.patch(f"/api/jobs/{jid}", json={"title": "E2E edited title for the copy", "hashtags": "#a #b #c"})
    check("PATCH job title/hashtags", r.status_code == 200, f"{r.status_code} {r.text[:160]}")
    # revision + reject on the other video
    other = b["id"] if jid == a["id"] else a["id"]
    if status(other)["status"] == "approved":
        act(other, "unreserve")
    r = act(other, "revision", revision_type="hook", note="E2E: faster opening")
    rev_id = r.json().get("id") if r.status_code == 200 else ""
    check("revision creates a new row", bool(rev_id) and status(rev_id)["status"] == "revision_requested",
          str(rev_id))
    if rev_id:
        act(rev_id, "reject", note="E2E reject")
    # editing the title sends an approved video back to review (by design); approve again before scheduling
    if status(jid)["status"] != "approved":
        act(jid, "approve", human_confirmed=True)
    # schedule + slots + settings
    r = c.post("/api/schedule", json={"job_id": jid, "scheduled_at": "2030-01-01T20:00:00+03:00", "platforms": "youtube"})
    check("POST /api/schedule", r.status_code == 200, f"{r.status_code} {r.text[:160]}")
    sid = con.execute("SELECT id FROM schedule_entries WHERE job_id=? AND scheduled_at LIKE '2030-01-01%'", (jid,)).fetchone()
    if sid:
        r = c.delete(f"/api/schedule/{sid['id']}")
        check("DELETE /api/schedule/{id}", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    r = c.post("/api/slots", json={"weekday": 6, "local_time": "09:15", "platforms": "youtube"})
    check("POST /api/slots", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    r = c.delete("/api/slots/6/09:15")
    check("DELETE /api/slots", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    r = c.patch("/api/settings", json={"values": {"max_publications_per_day": "2"}})
    check("PATCH /api/settings", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    failed = con.execute("SELECT id FROM jobs WHERE status='failed' ORDER BY updated_at DESC LIMIT 1").fetchone()
    if failed:
        r = c.post(f"/api/jobs/{failed['id']}/action", json={"action": "retry_publish"})
        check("retry_publish on a failed job answers", r.status_code in (200, 409), f"{r.status_code} {r.text[:160]}")
    # owner topics page (works on a temporary studio dir so the live list is untouched)
    import automation.owner_topics as ot
    real_view, real_add, real_act = ot.view, ot.add, ot.act
    tdir = tmp / "studio"
    tdir.mkdir(exist_ok=True)
    ot.view = lambda _d: real_view(tdir)
    ot.add = lambda _d, text: real_add(tdir, text)
    ot.act = lambda _d, tid, action: real_act(tdir, tid, action)
    r = c.post("/api/studio/topics", json={"text": "What happens if a seatbelt fails in a crash? | Kazada kemer koparsa ne olur?"})
    check("POST /api/studio/topics", r.status_code == 200 and r.json().get("added") == 1, f"{r.status_code} {r.text[:120]}")
    r = c.get("/api/studio/topics")
    ok = r.status_code == 200 and r.json()["queue"] and r.json()["queue"][0]["tr"].startswith("Kazada")
    check("GET /api/studio/topics shows Turkish", ok, f"{r.status_code} {r.text[:120]}")
    if ok:
        tid = r.json()["queue"][0]["id"]
        for action in ("up", "skip", "restore", "delete"):
            r = c.post(f"/api/studio/topics/{tid}", json={"action": action})
            check(f"topic action {action}", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
    get("/assets/topics.js")
    get("/assets/simple.js")
    get("/assets/drawings.js")
    # owner drawings ("Çizim ekle") on the same temporary studio dir
    import json as _json
    import automation.drawings as dw
    real = {k: getattr(dw, k) for k in ("view", "add", "act", "preview_path")}
    dw.view = lambda _d: real["view"](tdir)
    dw.add = lambda _d, *a: real["add"](tdir, *a)
    dw.act = lambda _d, *a: real["act"](tdir, *a)
    dw.preview_path = lambda _d, did: real["preview_path"](tdir, did)
    real_add(tdir, "Why does a fuse blow before your house burns? | Sigorta neden atar?")
    r = c.post("/api/studio/drawings/prompt", json={"topic_ids": [t["id"] for t in ot.load(tdir)["topics"]]})
    check("drawing prompt", r.status_code == 200 and "def draw(dr, mode, t, event)" in r.json().get("prompt", ""),
          f"{r.status_code} {r.text[:120]}")
    r = c.post("/api/studio/drawings", json={"text": "Here:\n```python\n" + dw.EXAMPLE + "```", "topic_ids": []})
    ok = r.status_code == 200 and r.json().get("ok") and not r.json().get("problems")
    check("paste a drawing", ok, f"{r.status_code} {r.text[:160]}")
    r2 = c.post("/api/studio/drawings", json={"text": "import os\n" + dw.EXAMPLE})
    check("unsafe drawing rejected with a fix prompt", r2.status_code == 200 and r2.json().get("problems"), r2.text[:160])
    if ok:
        did = r.json()["id"]
        rows = {x["id"]: x for x in c.get("/api/studio/drawings").json()["drawings"]}
        check("drawing waits for the studio preview", rows[did]["state"] == "checking", rows[did]["state"])
        d = tdir / "drawings" / did
        (d / "preview_v1.mp4").write_bytes(b"\0\0\0\x18ftypmp42")
        (d / "result.json").write_text(_json.dumps({"version": 1, "state": "preview_ready"}), encoding="utf-8")
        r = c.get(f"/api/studio/drawings/{did}/preview")
        check("GET drawing preview video", r.status_code == 200 and r.headers["content-type"] == "video/mp4", str(r.status_code))
        r = c.post(f"/api/studio/drawings/{did}", json={"action": "approve"})
        check("approve drawing", r.status_code == 200 and r.json().get("state") == "active", f"{r.status_code} {r.text[:120]}")
        fuse = [t for t in ot.load(tdir)["topics"] if "fuse" in t["en"]][0]
        check("waiting topic moves into production", fuse["state"] == "pending" and fuse["family"] == "fuse", str(fuse))
        for action, code in (("fix", 200), ("off", 200), ("on", 200), ("explode", 400), ("delete", 200)):
            r = c.post(f"/api/studio/drawings/{did}", json={"action": action, "note": "bigger"})
            check(f"drawing action {action}", r.status_code == code, f"{r.status_code} {r.text[:120]}")
    for k, v in real.items():
        setattr(dw, k, v)
    shutil.rmtree(tmp, ignore_errors=True)
    return report()


def report() -> int:
    bad = [r for r in RESULTS if not r[0]]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
