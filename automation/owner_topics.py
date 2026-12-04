"""Owner-supplied topics: the owner pastes ideas he got from his own Claude/Codex chats; the factory scores them for
free (no model call) and produces them first. Shared file: <studio>/owner_topics.json (studio side: v2/owner_topics.py).

Score (0-100, all measured or rule-based, no API):
  stakes   danger/tension words in the question (crash, fall, explode, "what happens if" ...)
  demand   best YouTube research signal among measured Shorts whose titles share >= 2 words with the topic
  drawable a visual family we can draw (owner-paused families never count)
  score = 0.45 stakes + 0.35 demand + 0.20 drawable; the owner's manual order (up/down/top) always wins.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

FAMILY_KEYWORDS = {  # what we can draw today (paused by owner: locks, measuring, gears, stapler)
    "elevator": ("elevator", "lift cable", "lift shaft", "elevator cable"),
    "seatbelt": ("seatbelt", "seat belt", "pretensioner", "belt lock"),
    "engine": ("engine", "piston", "spark plug", "combustion", "cylinder", "four-stroke", "4-stroke"),
    "plumbing": ("drain", "u-bend", "p-trap", "sewer gas", "sink trap"),
    "pressure_shape": ("airplane window", "aircraft window", "plane window", "fuselage", "cabin pressure",
                       "porthole", "metal fatigue", "pressure tank", "pressure vessel"),
}
FAMILY_TR = {"elevator": "asansör", "seatbelt": "emniyet kemeri", "engine": "motor", "plumbing": "tesisat",
             "pressure_shape": "basınç ve şekil"}
STAKES = [(r"what happens (if|when)", 0.25), (r"\b(die|dies|death|deadly|fatal|kill|kills)\b", 0.2),
          (r"\bcrash(es)?\b|\bcollision\b|\bimpact\b", 0.2), (r"\bfall(s|ing)?\b|\bplunge", 0.15),
          (r"\bsnap(s|ped)?\b|\bbreak(s)?\b|\bfail(s|ure)?\b|\bcollapse", 0.15),
          (r"\bexplo(de|des|sion)\b|\bfire\b|\bburn|\bblast", 0.15), (r"\belectrocut|\blightning\b|\bvolt", 0.15),
          (r"\bdrown|\bsink(s|ing)?\b|\bflood", 0.15), (r"\bsurviv|\bsave(s)? (your|lives)|\bemergency\b", 0.15),
          (r"\btrapped\b|\bstuck\b|\bdanger", 0.1), (r"\bin a split second\b|\bmilliseconds?\b", 0.1),
          # safety systems that stand between you and an injury (owner's topics, 2026-12-04)
          (r"\bairbag|\bseat ?belt|\bbrake|\bguardrail|\brun-?flat|\bblow-?out|\bhood\b", 0.25),
          (r"\bskin\b|\bfinger|\bblade|\bsaw\b|\bcrush|\bjam\b|\bunder it\b", 0.25),
          (r"\bgas\b|\bsmoke\b|\bsprinkler|\boxygen|\bearthquake|\bshut ?off|\bsewage", 0.25),
          (r"\bpressure\b|\brelie(f|ve)|\bboil|\bheater\b|\boverheat|\bshuts? itself", 0.2),
          (r"\bcurrent\b|\bshock\b|\boutlet\b|\bmicrowave", 0.2), (r"\bsafety\b|\bstops?\b", 0.1)]
STATE_TR = {
    "pending": "Sırada", "needs_family": "Yeni çizim türü gerekli", "producing": "Video hazırlanıyor",
    "ready_for_review": "Videosu hazır · panelde onay bekliyor", "approved": "Onaylandı · yayın sırasında",
    "published": "Yayınlandı", "rejected_by_owner": "Reddettiniz", "rejected_auto": "Kalite kontrolünde elendi",
    "failed": "Üretilemedi", "waiting_budget": "Claude bütçesi bekleniyor", "skipped": "Atlandı",
}
PROMPT_TR = """You are a YouTube Shorts strategist for BuiltWhys, an English channel of 35-45 second animated
explainers. Every video is ONE technical cut-away drawing (dark blueprint style) that shows a hidden mechanism moving,
with a calm narrator. No real footage, no people, no brands.

WHAT ALREADY WORKS ON THIS CHANNEL (real YouTube views):
- Why Washing Machine Drums Have Small Holes — 1,284
- Why Coffee Cup Lids Have Raised Drinking Spouts — 1,100
- Why Padlocks Have a Small Drain Hole Underneath — 1,056
- Why Disposable Cups Have a Rolled Rim — 1,041
- Why Escalator Steps Have Grooves — 1,036
Pattern: an object EVERYONE has touched + a small detail nobody noticed + a surprising reason, often a safety one.

YOUR TASK: give 25 NEW topics that will beat these. Before answering, think through 60 candidates privately and keep
only the 25 strongest. A topic is strong when ALL of these are true:
1. Instant recognition: a viewer in any country has seen or used the object this week (kitchen, bathroom, car,
   street, office, airport, phone, clothes). No industrial or niche machines.
2. Curiosity gap in the title: "Why does X have Y?", "What is the tiny Z on X for?", "What happens if X fails?".
   The viewer must think "I never noticed that" or "wait, why?". Max 9 words, no clickbait lies.
3. Tension: the real answer involves a danger avoided (burn, cut, crash, fire, drowning, shock, explosion, being
   trapped) or a clever trick. Fear makes people watch to the end.
4. Drawable: the answer is ONE mechanism that a 2D side cut-away animation can show in 4-6 steps (something
   moves, opens, locks, melts, flows, bends). Not history, not statistics, not chemistry formulas, not opinions.
5. Verifiable: the explanation is stated on the English Wikipedia page of the object or mechanism (a fact-checker
   will check every sentence against Wikipedia; topics without a clear Wikipedia source fail).
6. A first-second hook: an English sentence of max 10 words that starts in the middle of the danger or the mystery
   ("Your cup lid has a hole you never use.").
Mix: about 15 "why does X have this detail" topics, 10 "what happens if / how does X save you" safety topics.
Do NOT repeat or rephrase any topic in the ALREADY MADE list below.

Return ONLY this JSON (no text before or after):
{"topics":[{"topic_en":"...","topic_tr":"Turkish translation","hook":"English first sentence, max 10 words",
"why":"Turkish, one sentence: why people will watch to the end","mechanism":"English, one sentence: what the
drawing shows moving","wikipedia":"exact English Wikipedia article title"}]}

ALREADY MADE (do not repeat):
"""


def prompt_tr(studio_dir: Path) -> str:
    """The copy-paste prompt for Claude/Codex, with every topic the factory already has so ideas never repeat."""
    made = [t.get("en", "") for t in load(studio_dir).get("topics", [])]
    try:
        for d in sorted((studio_dir / "jobs").iterdir())[-150:]:
            st = json.loads((d / "status.json").read_text(encoding="utf-8"))
            made.append(str(st.get("topic", "")).splitlines()[0] if st.get("topic") else "")
    except (OSError, ValueError):
        pass
    made = list(dict.fromkeys(m.strip() for m in made if m and m.strip()))
    have = [f"- {c.get('draws') or c.get('title_tr')} (keywords: {', '.join(c.get('keywords', [])[:12])})"
            for c in _custom(studio_dir).values()]
    have += [f"- {f}: {', '.join(k)}" for f, k in FAMILY_KEYWORDS.items()]
    reuse = ("\n\nDRAWINGS WE ALREADY HAVE: about 8 of your 25 topics should be NEW questions these existing drawings "
             "can show (use their keywords in the title); they go into production the same day:\n" + "\n".join(have)
             ) if have else ""
    return PROMPT_TR.replace("\nALREADY MADE (do not repeat):\n", reuse + "\n\nALREADY MADE (do not repeat):\n") \
        + "\n".join(f"- {m}" for m in made[-200:])


def _path(studio_dir: Path) -> Path:
    return studio_dir / "owner_topics.json"


def load(studio_dir: Path) -> dict[str, Any]:
    try:
        return json.loads(_path(studio_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"topics": []}


def save(studio_dir: Path, data: dict[str, Any]) -> None:
    p = _path(studio_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _words(s: str) -> set[str]:
    stop = {"why", "how", "what", "does", "the", "a", "an", "do", "is", "are", "if", "you", "your", "when", "in", "of",
            "to", "and", "it", "its", "on", "for", "with", "this", "that"}
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", s.lower())} - stop


def parse(text: str) -> list[dict[str, str]]:
    """Accepts the JSON the suggested prompt returns, a JSON list, or plain lines 'English | Türkçe'."""
    text = (text or "").strip()
    items: list[dict[str, str]] = []
    m = re.search(r"[\[{].*[\]}]", text, re.S)
    if m:
        try:
            data = json.loads(m.group(0))
            rows = data.get("topics", data) if isinstance(data, dict) else data
            for r in rows if isinstance(rows, list) else []:
                if isinstance(r, str):
                    items.append({"en": r})
                elif isinstance(r, dict):
                    en = r.get("topic_en") or r.get("topic") or r.get("title") or r.get("question") or r.get("en") or ""
                    tr = r.get("topic_tr") or r.get("tr") or r.get("turkce") or r.get("turkish") or ""
                    items.append({"en": str(en), "tr": str(tr), "hook": str(r.get("hook", "")),
                                  "why": str(r.get("why") or r.get("neden") or ""),
                                  "mechanism": str(r.get("mechanism") or r.get("visual") or ""),
                                  "wikipedia": str(r.get("wikipedia") or r.get("wiki") or "")})
            if items:
                return [i for i in items if i["en"].strip()]
        except ValueError:
            pass
    for line in text.splitlines():
        line = re.sub(r"^\s*(\d+[\.\)]|[-*•])\s*", "", line).strip()
        if len(line) < 8:
            continue
        en, tr = line, ""
        for sep in (" | ", " — ", " – ", "\t"):
            if sep in line:
                en, tr = [x.strip() for x in line.split(sep, 1)]
                break
        items.append({"en": en, "tr": tr})
    return items


def score_item(item: dict[str, Any], research: dict[str, Any], paused: set[str],
               custom: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """custom = approved owner drawings (automation.drawings.active_families): a drawing made for this topic wins,
    then built-in keywords, then the drawing's own keywords."""
    custom = custom or {}
    q = (item.get("en", "") + " " + item.get("hook", "") + " " + item.get("why", "")).lower()
    stakes = min(1.0, 0.2 + sum(w for pat, w in STAKES if re.search(pat, q)))
    family = (next((f for f, c in custom.items() if f not in paused and item.get("id") in c.get("topic_ids", [])), "")
              or next((f for f, kws in FAMILY_KEYWORDS.items() if f not in paused and any(k in q for k in kws)), "")
              or next((f for f, c in custom.items() if f not in paused and any(k in q for k in c["keywords"])), ""))
    tw = _words(item.get("en", ""))
    vids = research.get("videos", [])
    top = max([v.get("signal", 0) for v in vids] or [1])
    best = None
    for v in vids:
        if len(tw & _words(v.get("title", ""))) >= 2 and (best is None or v["signal"] > best["signal"]):
            best = v
    demand = round(100 * best["signal"] / top) if best else 50
    score = round(0.45 * stakes * 100 + 0.35 * demand + 0.20 * (100 if family else 0))
    reasons = [f"gerilim {round(stakes * 100)}", f"talep {demand}" + ("" if best else " (veri yok)"),
               (f"çizim türü: {family_tr(family, custom)}" if family else "çizebildiğimiz bir tür yok")]
    return {"stakes": round(stakes, 2), "demand": demand, "family": family, "score": score, "reasons": reasons,
            "evidence": ({"title": best["title"][:90], "views_per_day": best["views_per_day"], "url": best.get("url", "")}
                         if best else None)}


def family_tr(family: str, custom: dict[str, dict[str, Any]] | None = None) -> str:
    return FAMILY_TR.get(family) or ((custom or {}).get(family) or {}).get("title_tr") or family


def _custom(studio_dir: Path) -> dict[str, dict[str, Any]]:
    try:
        try:
            from automation import drawings
        except ImportError:
            import drawings  # type: ignore[no-redef]
        return drawings.active_families(studio_dir)
    except Exception:  # noqa: BLE001 - a broken drawing never blocks the topic list
        return {}


def _paused(studio_dir: Path) -> set[str]:
    out = set()
    try:
        for line in (studio_dir / "topic_feedback.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("whole_family") and r.get("family"):
                out.add(r["family"])
    except (OSError, ValueError):
        pass
    return out


def rescore(studio_dir: Path) -> int:
    """Re-score every stored topic with the current rules (keeps state, order and job)."""
    data = load(studio_dir)
    try:
        research = json.loads((studio_dir / "research" / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        research = {}
    paused = _paused(studio_dir)
    custom = _custom(studio_dir)
    for t in data["topics"]:
        s = score_item(t, research, paused, custom)
        t.update(s)
        if t["state"] in ("pending", "needs_family"):
            t["state"] = "pending" if s["family"] else "needs_family"
    save(studio_dir, data)
    return len(data["topics"])


def add(studio_dir: Path, text: str) -> dict[str, int]:
    data = load(studio_dir)
    have = {_norm(t["en"]) for t in data["topics"]}
    research = {}
    try:
        research = json.loads((studio_dir / "research" / "latest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    paused = _paused(studio_dir)
    custom = _custom(studio_dir)
    added = dup = 0
    for it in parse(text):
        if _norm(it["en"]) in have:
            dup += 1
            continue
        s = score_item(it, research, paused, custom)
        data["topics"].append({"id": uuid.uuid4().hex[:8], "en": it["en"].strip()[:200], "tr": it.get("tr", "").strip()[:200],
                               "hook": it.get("hook", "")[:120], "why": it.get("why", "")[:200],
                               "mechanism": it.get("mechanism", "")[:240],
                               "wikipedia": re.sub(r"[^\w \-().,'’]", "", it.get("wikipedia", ""))[:120], **s,
                               "state": "pending" if s["family"] else "needs_family", "manual_rank": None,
                               "added_at": time.time(), "job": ""})
        have.add(_norm(it["en"]))
        added += 1
    save(studio_dir, data)
    return {"added": added, "duplicates": dup}


def act(studio_dir: Path, tid: str, action: str) -> dict[str, Any]:
    data = load(studio_dir)
    queue = ordered(data["topics"])
    t = next((x for x in data["topics"] if x["id"] == tid), None)
    if not t:
        raise KeyError(tid)
    if action == "delete":
        data["topics"] = [x for x in data["topics"] if x["id"] != tid]
    elif action == "skip":
        t["state"] = "skipped"
    elif action == "restore":
        t["state"] = "pending" if t.get("family") else "needs_family"
    elif action in ("up", "down", "top"):
        active = [x for x in queue if x["state"] in ("pending", "needs_family")]
        ids = [x["id"] for x in active]
        if tid in ids:
            i = ids.index(tid)
            j = 0 if action == "top" else max(0, i - 1) if action == "up" else min(len(ids) - 1, i + 1)
            ids.insert(j, ids.pop(i))
            for rank, x_id in enumerate(ids):
                next(x for x in data["topics"] if x["id"] == x_id)["manual_rank"] = rank
    save(studio_dir, data)
    return {"ok": True}


def ordered(topics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(t):
        mr = t.get("manual_rank")
        return (0 if t.get("family") else 1, mr if mr is not None else 10_000, -t.get("score", 0), t.get("added_at", 0))
    return sorted(topics, key=key)


def view(studio_dir: Path) -> dict[str, Any]:
    data = load(studio_dir)
    custom = _custom(studio_dir)
    out_q, done = [], []
    for t in ordered(data["topics"]):
        state = t["state"]
        if t.get("job"):
            try:
                st = json.loads((studio_dir / "jobs" / t["job"] / "status.json").read_text(encoding="utf-8"))
                state = st.get("state", state) if state not in ("skipped",) else state
            except (OSError, ValueError):
                pass
        row = {**t, "state": state, "state_tr": STATE_TR.get(state, state),
               "family_tr": family_tr(t.get("family", ""), custom) if t.get("family") else ""}
        (out_q if state in ("pending", "needs_family", "producing", "waiting_budget") else done).append(row)
    current = next((r for r in out_q if r["state"] == "producing"), None) or \
        next((r for r in out_q if r["state"] == "pending"), None)
    return {"current": current, "queue": out_q, "done": done, "prompt": prompt_tr(studio_dir)}
