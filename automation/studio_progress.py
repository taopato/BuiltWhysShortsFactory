"""Live view of the studio production line for the Control Center ("Şu an üretiliyor" panel).

Reads only files the studio writes (no database): studio_heartbeat.json, jobs/*/progress.json,
jobs/*/render_progress.json, revisions/*.json. Percentages are weighted by how long each step really takes.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

STEPS = [("script", "Senaryo ve doğruluk", 5, 20), ("voice", "Seslendirme", 10, 45), ("timeline", "Zaman çizelgesi", 2, 3),
         ("hook", "Açılış kontrolü", 6, 20), ("render", "Görüntü çizimi", 62, 280), ("mix", "Ses miksajı", 10, 30),
         ("qa", "Kalite kontrolü", 5, 25)]  # key, label, weight %, typical seconds
RESULTS = {"ready_for_review": "Panele geldi", "rejected_auto": "Kalite kontrolünde elendi",
           "failed": "Hata verdi", "waiting_budget": "Bütçe bekliyor"}
WORKER = {"producing": "Video üretiyor", "revising": "Revizyon yapıyor", "idle": "Bekliyor",
          "planning": "Konu planlıyor", "error": "Hata",
          "drawing": "Yeni çizimin önizlemesini hazırlıyor"}
STALE_SECONDS = 20 * 60
FAMILY_TR = {"elevator": "asansör", "locks": "kilit", "pressure_shape": "basınç ve şekil", "measuring": "ölçüm",
             "plumbing": "tesisat", "engine": "motor", "gears": "dişli", "stapler": "zımba", "seatbelt": "emniyet kemeri"}
REASONS = [  # worker's technical reason -> one plain Turkish sentence for the owner
    ("videos waiting", "Stok dolu, şimdilik yeni video gerekmiyor."),
    ("daily limit", "Bugünkü video sınırı doldu, yarın devam edecek."),
    ("paid topic attempts failed", "Bugün 4 deneme başarısız oldu, yarın yeni konularla devam edecek."),
    ("failed attempts today", "Bugün çok deneme başarısız oldu, yarın devam edecek."),
    ("no drawable topic", "Çizebildiğimiz yeni konu kalmadı. “🎨 Çizim ekle” ile yeni çizim ekleyebilirsin."),
    ("no unused local templates", "Hazır şablon kalmadı."),
    ("cap", "Bugünkü Claude bütçesi doldu, yarın devam edecek."),
    ("no topics", "Konu listesi boş."),
]


def plain_reason(reason: str) -> str:
    for key, text in REASONS:
        if key in (reason or ""):
            return text
    return reason or ""


def _read(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def job_view(job_dir: Path, now: float) -> dict[str, Any]:
    prog = _read(job_dir / "progress.json", {}) or {}
    rp_path = job_dir / "render_progress.json"
    if not rp_path.exists() and (job_dir / "render" / "render_progress.json").exists():
        rp_path = job_dir / "render" / "render_progress.json"  # owner drawings render inside the sandbox folder
    rp = _read(rp_path, {}) or {}
    steps, overall, remaining = [], 0.0, 0.0
    for key, label, weight, typical in STEPS:
        st = (prog.get("steps") or {}).get(key, {"state": "pending"})
        state = st.get("state", "pending")
        pct, detail = 0.0, ""
        if state == "done":
            pct = 100.0
        elif state == "active":
            elapsed = max(0.0, now - float(st.get("started") or now))
            if key == "render" and rp.get("total"):
                pct = 100.0 * rp["frame"] / rp["total"]
                rate = rp["frame"] / max(1.0, now - float(rp.get("started") or now))
                left = (rp["total"] - rp["frame"]) / rate if rate > 0 else typical
                remaining += left
                detail = f"{rp['frame']}/{rp['total']} kare"
            else:
                pct = min(95.0, 100.0 * elapsed / typical)
                remaining += max(5.0, typical - elapsed)
        elif state == "pending":
            remaining += typical
        steps.append({"key": key, "label": label, "state": state, "pct": round(pct), "detail": detail,
                      "seconds": round(float(st.get("ended") or now) - float(st["started"])) if st.get("started") else None})
        overall += weight * pct / 100.0
    result = prog.get("result") or ""
    updated = float(prog.get("updated") or 0)
    if rp.get("total") and rp_path.exists():
        updated = max(updated, rp_path.stat().st_mtime)
    viral = _read(job_dir / "viral.json", {}) or {}
    return {
        "viral": {"score": viral.get("score"), "good": (viral.get("good") or [])[:2], "bad": (viral.get("bad") or [])[:2]}
        if viral else None,
        "job": job_dir.name, "title": prog.get("title") or job_dir.name, "kind": prog.get("kind", "new"),
        "overall": 100 if result == "ready_for_review" else round(overall), "steps": steps,
        "eta_seconds": None if result else round(remaining), "result": result,
        "result_label": RESULTS.get(result, ""), "reason": prog.get("reason", ""),
        "started": prog.get("started"), "finished": prog.get("finished"), "updated": updated,
        "stale": (not result) and updated and now - updated > STALE_SECONDS,
    }


def api_budget(studio_dir: Path, prepaid: float, before_ledger: float, month_cap: float) -> dict[str, Any]:
    """Estimated Claude API credit left: prepaid pack - spend before the ledger existed - ledger spend."""
    import datetime as _dt
    rows = []
    try:
        for line in (studio_dir / "api_usage.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    month = _dt.date.today().isoformat()[:7]
    ledger = sum(float(r.get("usd", 0)) for r in rows)
    status = _read(studio_dir / "api_status.json", {}) or {}
    return {"prepaid": prepaid, "spent_total": round(before_ledger + ledger, 4), "spent_ledger": round(ledger, 4),
            "spent_month": round(sum(float(r.get("usd", 0)) for r in rows if str(r.get("day", ""))[:7] == month), 4),
            "month_cap": month_cap, "remaining_est": round(max(0.0, prepaid - before_ledger - ledger), 2),
            "state": status.get("state", "unknown"), "state_at": status.get("at", ""), "message": status.get("message", "")}


def snapshot(studio_dir: Path, now: float | None = None, stock: dict[str, int] | None = None,
             api: dict[str, Any] | None = None) -> dict[str, Any]:
    now = now or time.time()
    hb = _read(studio_dir / "studio_heartbeat.json", {}) or {}
    jobs_dir = studio_dir / "jobs"
    views = [job_view(p, now) for p in jobs_dir.iterdir() if (p / "progress.json").is_file()] if jobs_dir.is_dir() else []
    active = sorted((v for v in views if not v["result"]), key=lambda v: -(v["updated"] or 0))
    recent = sorted((v for v in views if v["result"]), key=lambda v: -(v["finished"] or 0))[:6]
    revisions = []
    rev_dir = studio_dir / "revisions"
    if rev_dir.is_dir():
        for p in sorted(rev_dir.glob("*.json"), key=lambda x: -x.stat().st_mtime)[:6]:
            r = _read(p, {}) or {}
            revisions.append({"id": r.get("rev_id"), "type": r.get("type"), "note": r.get("note", "")[:160],
                              "state": r.get("state"), "reason": r.get("reason", "")[:200], "changed": r.get("changed", "")})
    pool = _read(studio_dir / "topic_pool.json", {}) or {}
    research = _read(studio_dir / "research" / "latest.json", {}) or {}
    pool_view = {
        "research_at": research.get("fetched_at", ""), "videos_measured": len(research.get("videos", [])),
        "topics": [{"topic": t["topic"], "family": t["family"], "score": t.get("score", 0), "demand": t.get("demand", 0),
                    "state": t.get("state", "pending"),
                    "best": (t.get("evidence") or [{}])[0]} for t in pool.get("topics", [])[:8]],
        "wishlist": [{"family": w["family"], "demand": w["demand"], "count": len(w.get("topics", [])),
                      "example": (w.get("topics") or [{}])[0].get("topic", "")} for w in pool.get("wishlist", [])[:5]],
    }
    if active:
        j = active[0]
        idx = next((i for i, s in enumerate(j["steps"]) if s["state"] == "active"), None)
        step = f"{j['steps'][idx]['label']} ({idx + 1}/{len(j['steps'])})" if idx is not None else "başlıyor"
        eta = f", yaklaşık {round(j['eta_seconds'] / 60) or 1} dk kaldı" if j.get("eta_seconds") else ""
        headline = f"“{j['title']}” videosu hazırlanıyor: {step}, %{j['overall']}{eta}."
    elif hb.get("state") == "revising":
        headline = "Gönderdiğiniz revizyon hazırlanıyor."
    else:
        headline = "Şu an beklemede. " + plain_reason(hb.get("reason", ""))
    mine = (_read(studio_dir / "owner_topics.json", {}) or {}).get("topics", [])
    mine_ready = [t for t in mine if t.get("state") == "pending"]
    mine_wait = [t for t in mine if t.get("state") == "needs_family"]
    if mine and not active and hb.get("state") != "revising":
        headline = (f"Sizin {len(mine)} konunuzdan {len(mine_ready)} tanesi üretime hazır, {len(mine_wait)} tanesi yeni "
                    "çizim türü bekliyor. " + ("Bir sonraki turda ilk hazır konunuz üretilecek." if mine_ready else
                    "Bu konuların çizimini “🎨 Çizim ekle” düğmesiyle ChatGPT veya Claude'a ücretsiz yaptırabilirsin."))
    next_topics = [{"topic": (t.get("tr") or t["en"]), "family": FAMILY_TR.get(t.get("family", ""))
                    or (t.get("family") or "yeni tür gerekli")}
                   for t in sorted(mine_ready, key=lambda t: (t.get("manual_rank") if t.get("manual_rank") is not None
                                                              else 10_000, -t.get("score", 0)))][:3]
    next_topics += [{"topic": t["topic"], "family": FAMILY_TR.get(t["family"], t["family"])}
                    for t in pool.get("topics", []) if t.get("state") == "pending"][:3 - len(next_topics)]
    return {
        "headline": headline, "next_topics": next_topics, "stock": stock or {}, "api": api or {},
        "pool": pool_view,
        "worker": {"state": hb.get("state", "unknown"), "label": WORKER.get(hb.get("state", ""), "Bilinmiyor"),
                   "reason": hb.get("reason", ""), "updated": hb.get("ts", ""), "spent": hb.get("spent", {})},
        "active": active, "recent": recent, "revisions": revisions,
        "queued_revisions": sum(1 for r in revisions if r["state"] in ("queued", "working")),
    }
