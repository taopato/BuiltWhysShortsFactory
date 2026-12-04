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
PROMPT_TR = """You are the topic scout for BuiltWhys, an English YouTube Shorts channel (35-45 s animated explainers,
global audience). Every video is ONE technical cut-away drawing in a dark blueprint style: a single object seen from
the side, its hidden mechanism moving step by step, a calm narrator. No real footage, no people, no faces, no brands.

YOUR JOB: find 25 topics that have ALREADY PROVEN themselves worldwide, not guesses. The channel is small, so do not
copy its own titles; copy what the whole internet has already shown it cannot stop watching.

WHERE TO LOOK (from what you know, do not invent):
- Engineering explainer Shorts / TikToks / Reels that reached millions of views: animated cut-aways of everyday
  mechanisms (how a lock, a lighter, a toilet, a zipper, a car part, an aircraft part really works inside).
- Questions that went viral as text: Reddit r/todayilearned, r/interestingasfuck, r/mechanical_gifs,
  r/NoStupidQuestions, Quora, "things you didn't know the purpose of" lists, "hidden feature" trends.
- Evergreen search questions people type every day: "why does X have Y", "what is the hole in X for",
  "what happens if X fails", "how does X not Y".
Only keep a topic if you can honestly say the same question or mechanism already went big somewhere. If you are not
sure it went viral, drop it. Never make up view counts. If you can search the web, check each topic before keeping it.

A topic is kept only when ALL of these are true:
1. Proven demand: the question or mechanism is a known viral / evergreen one (rule above).
2. Instant recognition worldwide: the object is seen or used weekly in any country (kitchen, bathroom, car, street,
   airplane, office, phone, clothes, packaging). No industrial, military, medical-procedure or niche hobby machines.
3. Curiosity gap: "Why does X have Y?", "What is the tiny Z on X for?", "What happens if X fails?", "How does X
   stop Y?". The viewer thinks "I never noticed that" or "wait, how?". Max 9 words, no clickbait lies.
4. Tension or a genius trick: the answer prevents a burn, cut, crash, fall, fire, explosion, drowning, shock,
   suffocation or being trapped, OR it is a surprisingly clever trick. The danger or the trick must be visible.
5. Drawable in OUR style: ONE object in side cut-away, ONE mechanism shown in 4-6 clear steps (something slides,
   springs, locks, opens, flows, melts, bends, snaps). Good: valves, springs, latches, pistons, levers, holes,
   channels, layers, shapes under pressure. Bad (we cannot draw them well): people, hands, animals, crowds,
   landscapes, space, weather, electronics on chips, software, chemistry at molecule level, history, statistics.
6. Verifiable: the mechanism is explained on its English Wikipedia article (a fact-checker checks every sentence
   against Wikipedia; topics without a clear article fail).
7. First-second hook: an English sentence of max 10 words that opens inside the danger or the mystery
   ("Your car hood has two locks. Here's why.").

FEAR AND EXCITEMENT ARE MANDATORY: every kept topic must make the viewer feel a jolt of fear or suspense in the
first second ("this could hurt me / my family / my car / my house") and keep them waiting for the rescue. A cute
"clever detail" with nothing at stake is dropped, however popular. The hook names the danger, not the answer.

Before answering, list 80 candidates privately, drop every one that breaks a rule, rank the rest by how big the
proven demand is, and return the top 25. Mix: about 15 "why does X have this detail" and 10 "what happens if / how
does X save you" topics. Fresh angles are welcome even on objects the channel already covered: a different
part or a different danger of the same object is a NEW topic (elevator cable snapping vs. how elevator buttons
work). The factory removes exact repeats by itself, so do not worry about them; just never return two topics that
ask the same question.

Return ONLY this JSON (no text before or after):
{"topics":[{"topic_en":"...","topic_tr":"Turkish translation","hook":"English first sentence, max 10 words",
"why":"Turkish, one sentence: why people will watch to the end","mechanism":"English, 4-5 short steps joined
with ' -> ', one per scene of the video: the danger or mystery -> what is hidden inside -> how the part works ->
the clever trick -> the safe outcome","proof":"Turkish, one sentence: where this question already went viral (platform / type of
channel / trend), no invented numbers","wikipedia":"exact English Wikipedia article title"}]}
"""


def prompt_tr(studio_dir: Path) -> str:
    """The copy-paste prompt for Claude/Codex. No "already made" list (the owner wants it short and free): repeats are
    removed when the answer is pasted (add() -> similar())."""
    have = [f"- {c.get('draws') or c.get('title_tr')} (keywords: {', '.join(c.get('keywords', [])[:12])})"
            for c in _custom(studio_dir).values()]
    have += [f"- {f}: {', '.join(k)}" for f, k in FAMILY_KEYWORDS.items()]
    reuse = ("\n\nDRAWINGS WE ALREADY HAVE (they go into production the same day): at most 5 of your 25 topics may "
             "use them, each about a DIFFERENT part, moment or danger of the drawn object. Use their keywords in the "
             "title:\n" + "\n".join(have)) if have else ""
    return PROMPT_TR.rstrip() + reuse + "\n"


def made_titles(studio_dir: Path) -> list[str]:
    """Every topic the factory already has: channel videos (old ones too), the owner's list and recent studio jobs."""
    made = _channel_titles(studio_dir)
    made += [t.get("en", "") for t in load(studio_dir).get("topics", [])]
    try:
        jobs = sorted((studio_dir / "jobs").iterdir())[-400:]
    except OSError:
        jobs = []
    for d in jobs:  # one unreadable job must not hide all the others
        try:
            st = json.loads((d / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        made.append(str(st.get("topic", "")).splitlines()[0] if st.get("topic") else "")
    return list(dict.fromkeys(m.strip() for m in made if m and m.strip()))


# words that say nothing about WHICH part or danger a question is about
_GENERIC = {"why", "how", "what", "does", "do", "did", "the", "a", "an", "is", "are", "if", "you", "your", "when",
            "in", "of", "to", "and", "it", "its", "on", "for", "with", "this", "that", "can", "from", "into", "out",
            "have", "has", "had", "happen", "happens", "inside", "know", "knows", "work", "works", "really", "keep",
            "keeps", "make", "makes", "use", "uses", "need", "needs", "there", "here", "every", "always", "never",
            "tiny", "small", "little", "hidden", "secret", "trick", "actually", "real", "reason", "behind", "thing",
            "things", "built", "way", "ways", "one", "only", "will", "would", "not", "don", "doesn", "isn", "be",
            "stop", "stops", "save", "saves", "safe", "safety", "engineering", "science", "explained"}
_SAME = {"snap": "break", "snaps": "break", "breaks": "break", "broken": "break", "fail": "break", "fails": "break",
         "failure": "break", "cars": "car", "vehicle": "car", "lift": "elevator", "elevators": "elevator",
         "cable": "rope", "cables": "rope", "wire": "rope", "ropes": "rope", "explode": "burst", "explodes": "burst",
         "explosion": "burst", "bursts": "burst", "plane": "airplane", "aircraft": "airplane", "planes": "airplane",
         "seatbelt": "seat belt", "belts": "belt", "dies": "die", "lost": "die", "power": "power"}


def _sig(title: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z]+", title.lower().replace("seat belt", "seatbelt")):
        if w in _GENERIC or len(w) < 3:
            continue
        w = _SAME.get(w, w)
        out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def similar(title: str, made: list[str]) -> str:
    """The already-made title that asks the SAME question, or "". Same object alone is not enough: 'elevator cable
    snaps' and 'how elevator buttons work' share only 'elevator', so both stay. Two questions match when nearly all
    of the shorter one's meaningful words are in the other (>= 75 %, at least 2 words)."""
    a = _sig(title)
    if len(a) < 2:
        return ""
    best, score = "", 0.0
    for m in made:
        b = _sig(m)
        if len(b) < 2:
            continue
        shared = len(a & b)
        r = shared / min(len(a), len(b))
        if shared >= 2 and r >= 0.75 and r > score:
            best, score = m, r
    return best


def _channel_titles(studio_dir: Path) -> list[str]:
    """Titles of videos that were published, removed, archived or are waiting for approval (Control Center DB)."""
    import sqlite3
    db = studio_dir.parent / "approval_queue.sqlite3"
    if not db.is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
        try:
            rows = con.execute(
                "SELECT DISTINCT title FROM jobs WHERE title IS NOT NULL AND (status IN ('published', 'approved', "
                "'pending_review', 'held', 'archived', 'removed') OR id IN (SELECT job_id FROM publications)) "
                "ORDER BY created_at").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [str(r[0]).split(":")[0].replace("_", " ").strip() for r in rows if r[0]]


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
                                  "proof": str(r.get("proof") or r.get("viral") or ""),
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
    made = made_titles(studio_dir)
    removed: list[dict[str, str]] = []
    for it in parse(text):
        twin = "" if _norm(it["en"]) not in have else it["en"]
        twin = twin or similar(it["en"], made)
        if twin:  # this question was already made (or is already in the list): removed automatically
            dup += 1
            removed.append({"topic": it["en"][:160], "same_as": twin[:160]})
            continue
        s = score_item(it, research, paused, custom)
        data["topics"].append({"id": uuid.uuid4().hex[:8], "en": it["en"].strip()[:200], "tr": it.get("tr", "").strip()[:200],
                               "hook": it.get("hook", "")[:120], "why": it.get("why", "")[:200],
                               "mechanism": it.get("mechanism", "")[:400], "proof": it.get("proof", "")[:240],
                               "wikipedia": re.sub(r"[^\w \-().,'’]", "", it.get("wikipedia", ""))[:120], **s,
                               "state": "pending" if s["family"] else "needs_family", "manual_rank": None,
                               "added_at": time.time(), "job": ""})
        have.add(_norm(it["en"]))
        made.append(it["en"])  # two near-identical topics in one paste: keep only the first
        added += 1
    save(studio_dir, data)
    return {"added": added, "duplicates": dup, "removed": removed}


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
