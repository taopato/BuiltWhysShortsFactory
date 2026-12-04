"""Control Center side of long-form videos (the studio worker builds them: studio/v2/longform.py).

Flow for the owner, all in the panel ("🎬 Uzun Videolar"):
  1. pick finished Shorts (only owner-approved or published ones: the long video never lowers the bar)
  2. copy the planning prompt into Claude/Codex, paste the JSON answer back
  3. the worker builds it (progress shown), the owner watches it in the panel
  4. "Yayınla": uploaded to YouTube as a normal (16:9) public video with chapters and the custom thumbnail
Files: <studio>/longform/<id>/{plan.json,status.json,final.mp4,thumbnail.jpg,metadata.json,qa.json,publish.json}
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

MIN_SEGMENTS, MAX_SEGMENTS = 6, 20
STATE_TR = {
    "queued": ("⏳", "Sırada: fabrika bir sonraki turda kurguya başlayacak."),
    "building": ("🎬", "Kurgulanıyor"),
    "ready": ("👀", "Hazır: izle, beğenirsen yayınla."),
    "qa_failed": ("🛠", "Kalite kontrolünden geçemedi"),
    "failed": ("⚠️", "Kurgulanamadı"),
    "publishing": ("📤", "YouTube'a yükleniyor"),
    "published": ("✅", "Yayında"),
}

PROMPT = """You are the head of content for BuiltWhys, an English YouTube channel about the hidden engineering that
keeps people safe. Turn the finished Shorts below into ONE long video (16:9, about {minutes} minutes) that people
watch to the very end. Each Short is already made and fact-checked: you only plan the package, the order and the
spoken words between them. Plan carefully; this is the channel's flagship format.

THE SHORTS (key | title | first spoken line | what it shows):
{shorts}

WHAT MAKES IT WORK (follow all of it):
1. FEAR AND EXCITEMENT ARE MANDATORY. The title, the thumbnail words, the intro and every bridge put the viewer in
   front of a danger in their own home, car, street or flight. Calm voice, tense words. Never gore, never mock
   victims, never claim anything the Shorts do not say.
2. ORDER = retention. Open with the second-scariest Short (the intro promises "and the last one is the worst"),
   keep the very scariest for the end, alternate home / road / air / public places so no two similar ones touch,
   and put a strong one in the middle to win back the viewers who drift.
3. TITLE: max 70 characters, a number + a fear + a curiosity gap, plain words, no clickbait lies.
   Good shapes: "12 Hidden Mechanisms Stopping Disasters Around You", "The Tiny Parts Keeping You Alive Every Day".
4. THUMB_TEXT: 2-4 huge words that work at phone size (e.g. "ONE FAILURE AWAY").
5. INTRO (spoken, 25-40 words): starts inside the danger in second person ("Right now, in your kitchen..."),
   promises a payoff ("by number {n}, you will never look at ... the same way"), no "welcome", no channel name.
   INTRO_SUB: 3-6 words shown under the title on screen.
6. For EVERY Short, in your order:
   - title: max 8 words for the big number card, scarier and tighter than the Short's own title
   - danger: max 8 words in red under it: the disaster this part prevents ("A kitchen full of gas, one spark away")
   - bridge: max 14 spoken words that follow "Number N." and pull the viewer into this Short
     ("It looks like a simple knob. It is the only thing between you and an explosion.")
7. OUTRO (spoken, max 30 words): ask which one scared them most (comments), tell them to subscribe for more
   hidden engineering. OUTRO_TITLE: max 4 words on screen.
8. DESCRIPTION: 2-3 sentences for YouTube, keywords people search ("how safety mechanisms work", ...).
   TAGS: 10-15 search phrases.
9. Use every key exactly once (you may drop at most 2 that clearly do not fit; never invent keys).

Return ONLY this JSON (no text before or after):
{{"title":"...","thumb_text":"...","intro":"...","intro_sub":"...",
"segments":[{{"key":"S1","title":"...","danger":"...","bridge":"..."}}],
"outro":"...","outro_title":"...","description":"...","tags":["..."]}}"""


def _root(studio_dir: Path) -> Path:
    return studio_dir / "longform"


def _read(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p: Path, data: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def eligible(studio_dir: Path) -> list[dict[str, Any]]:
    """Owner-approved or published studio Shorts whose files are complete (newest first)."""
    db = studio_dir.parent / "approval_queue.sqlite3"
    out: list[dict[str, Any]] = []
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT j.id, j.title, j.status, j.video_path, "
            "(SELECT remote_url FROM publications p WHERE p.job_id=j.id AND p.platform='youtube' "
            " AND p.status='published' LIMIT 1) AS yt, "
            "(SELECT views FROM analytics_snapshots a WHERE a.job_id=j.id AND a.platform='youtube' "
            " ORDER BY a.id DESC LIMIT 1) AS views "
            # a Short live on YouTube counts even when another platform (Instagram) failed and marked the job failed
            "FROM jobs j WHERE (j.status IN ('approved','publish_pending','published') OR EXISTS (SELECT 1 FROM "
            "publications p2 WHERE p2.job_id=j.id AND p2.platform='youtube' AND p2.status='published')) "
            "AND j.video_path LIKE '%/studio/jobs/%/final.mp4' ORDER BY j.updated_at DESC").fetchall()
        con.close()
    except sqlite3.Error:
        return []
    seen = set()
    for r in rows:
        folder = Path(r["video_path"]).parent.name
        job = studio_dir / "jobs" / folder
        if folder in seen or not (job / "final.mp4").is_file() or not (job / "timeline.json").is_file():
            continue
        seen.add(folder)
        tl = _read(job / "timeline.json", {}) or {}
        sb = _read(job / "storyboard.json", {}) or {}
        first = ((tl.get("lines") or [{}])[0]).get("text", "")
        ch0 = ((sb.get("chapters") or [{}])[0]).get("beat") or {}
        out.append({"id": r["id"], "job": folder, "title": r["title"] or folder, "status": r["status"],
                    "youtube": r["yt"] or "", "views": int(r["views"] or 0), "first_line": first,
                    "shows": f"{sb.get('family', '')}/{ch0.get('mode') or ch0.get('type') or ''}",
                    "duration": round(float(tl.get("duration") or 0), 1)})
    return out


def prompt(studio_dir: Path, jobs: list[str]) -> str:
    pool = {e["job"]: e for e in eligible(studio_dir)}
    chosen = [pool[j] for j in jobs if j in pool][:MAX_SEGMENTS]
    lines = [f"S{i} | {e['title']} | \"{e['first_line']}\" | {e['shows']}" for i, e in enumerate(chosen, 1)]
    minutes = max(1, round(sum(e["duration"] + 3 for e in chosen) / 60))
    return PROMPT.format(shorts="\n".join(lines), minutes=minutes, n=len(chosen))


def _parse(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("Yanıtta JSON bulunamadı: Claude/Codex'in cevabını olduğu gibi yapıştır.")
    try:
        return json.loads(m.group(0))
    except ValueError as exc:
        raise ValueError(f"JSON okunamadı: {exc}") from exc


def submit(studio_dir: Path, jobs: list[str], text: str) -> dict[str, Any]:
    """jobs = the Shorts the prompt was made for, in the prompt's S1..Sn order; text = the AI's JSON answer."""
    pool = {e["job"]: e for e in eligible(studio_dir)}
    chosen = [j for j in jobs if j in pool][:MAX_SEGMENTS]
    keys = {f"S{i}": j for i, j in enumerate(chosen, 1)}
    ans = _parse(text)
    segs, used = [], set()
    for s in ans.get("segments") or []:
        k = str(s.get("key", "")).strip().upper()
        if k in keys and k not in used:
            used.add(k)
            segs.append({"job": keys[k], "title": str(s.get("title", ""))[:90],
                         "danger": str(s.get("danger", ""))[:90], "bridge": str(s.get("bridge", ""))[:160]})
    if not (MIN_SEGMENTS <= len(segs) <= MAX_SEGMENTS):
        raise ValueError(f"Planda {len(segs)} geçerli Short var; en az {MIN_SEGMENTS}, en çok {MAX_SEGMENTS} gerekli. "
                         "İstemi kopyaladığın Short seçimiyle aynı seçim açık olmalı.")
    title = str(ans.get("title", "")).strip()
    if not title:
        raise ValueError("Planda başlık (title) yok.")
    lid = time.strftime("%Y%m%d-%H%M") + "-" + uuid.uuid4().hex[:4]
    d = _root(studio_dir) / lid
    plan = {"id": lid, "created_at": time.time(), "title": title[:100],
            "thumb_text": str(ans.get("thumb_text") or title)[:40], "intro": str(ans.get("intro", ""))[:400],
            "intro_sub": str(ans.get("intro_sub", ""))[:60], "outro": str(ans.get("outro", ""))[:300],
            "outro_title": str(ans.get("outro_title", ""))[:40], "description": str(ans.get("description", ""))[:1200],
            "tags": [str(t)[:60] for t in (ans.get("tags") or [])][:20], "segments": segs, "thumb_index": 0}
    _write(d / "plan.json", plan)
    _write(d / "status.json", {"state": "queued", "updated": time.time()})
    return {"ok": True, "id": lid, "segments": len(segs)}


def view(studio_dir: Path) -> dict[str, Any]:
    items = []
    r = _root(studio_dir)
    if r.is_dir():
        for d in sorted(r.iterdir(), reverse=True):
            plan = _read(d / "plan.json")
            if not isinstance(plan, dict):
                continue
            st = _read(d / "status.json", {}) or {}
            pub = _read(d / "publish.json", {}) or {}
            if pub.get("state") == "publishing" and time.time() - float(pub.get("at") or 0) > 45 * 60:
                pub = {"state": "ready", "error": "Yükleme yarıda kaldı (sunucu yeniden başlamış olabilir). Tekrar yayınla."}
                _write(d / "publish.json", pub)
            state = pub.get("state") or st.get("state", "queued")
            icon, label = STATE_TR.get(state, ("•", state))
            if state == "building" and st.get("total"):
                label += f" · %{round(100 * st.get('done', 0) / st['total'])} · {st.get('step', '')}"
            items.append({"id": d.name, "title": plan.get("title"), "segments": len(plan.get("segments", [])),
                          "state": state, "icon": icon, "state_tr": label, "error": pub.get("error") or st.get("error", ""),
                          "duration": st.get("duration"), "video": (d / "final.mp4").is_file(),
                          "thumb": (d / "thumbnail.jpg").is_file(), "youtube": pub.get("url", ""),
                          "qa": _read(d / "qa.json", {}), "meta": _read(d / "metadata.json", {}) or {},
                          "created_at": plan.get("created_at")})
    return {"items": items, "eligible": eligible(studio_dir), "min": MIN_SEGMENTS, "max": MAX_SEGMENTS}


def media(studio_dir: Path, lid: str, kind: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-z\-]{6,40}", lid or ""):
        return None
    p = _root(studio_dir) / lid / {"video": "final.mp4", "thumb": "thumbnail.jpg"}[kind]
    return p if p.is_file() else None


def _upload(d: Path) -> None:
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)  # youtube_publish imports google_auth as a top-level module
        from youtube_publish import publish
        meta = _read(d / "metadata.json", {}) or {}
        vid, _ = publish(d / "final.mp4", meta["title"], meta["description"], " ".join(
            "#" + re.sub(r"[^A-Za-z0-9]", "", t) for t in meta.get("tags", [])[:8]),
            thumbnail_path=d / "thumbnail.jpg", privacy="public")
        _write(d / "publish.json", {"state": "published", "id": vid, "url": f"https://www.youtube.com/watch?v={vid}",
                                    "at": time.time()})
    except Exception as exc:  # noqa: BLE001 - shown to the owner, who can retry
        _write(d / "publish.json", {"state": "ready", "error": f"YouTube yüklemesi başarısız: {str(exc)[:400]}"})


def act(studio_dir: Path, lid: str, action: str) -> dict[str, Any]:
    if not re.fullmatch(r"[0-9a-z\-]{6,40}", lid or ""):
        raise KeyError(lid)
    d = _root(studio_dir) / lid
    if not (d / "plan.json").is_file():
        raise KeyError(lid)
    st = _read(d / "status.json", {}) or {}
    pub = _read(d / "publish.json", {}) or {}
    if action == "publish":
        if st.get("state") != "ready" or pub.get("state") in ("publishing", "published"):
            raise ValueError("Sadece kalite kontrolünden geçmiş, henüz yayınlanmamış uzun video yayınlanabilir.")
        _write(d / "publish.json", {"state": "publishing", "at": time.time()})
        threading.Thread(target=_upload, args=(d,), daemon=True).start()
    elif action == "rebuild":
        if st.get("state") == "building":
            raise ValueError("Zaten kurgulanıyor.")
        _write(d / "status.json", {"state": "queued", "updated": time.time()})
        (d / "publish.json").unlink(missing_ok=True)
    elif action == "delete":
        if pub.get("state") == "publishing" or st.get("state") == "building":
            raise ValueError("Şu an çalışırken silinemez.")
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    else:
        raise ValueError("unknown action")
    return {"ok": True}
