"""Viral topic pool: real demand data -> scored topics we can draw (+ a wishlist of families worth building).

Input  <studio>/research/latest.json   (automation/studio_research.py, weekly, YouTube Data API, no model)
       <studio>/topic_feedback.jsonl   (owner rejected a topic in the panel)
       jobs/*/storyboard.json          (what we already made)
Output <studio>/topic_pool.json

One Haiku call per research refresh (~$0.002) turns video titles into topics and maps each to a beat family.
The SCORE is computed here from measured numbers, not by the model:
  demand   0-100  mean "signal" of the evidence videos (views/day and views-vs-channel-size, log scaled)
  fit      0-100  how well an existing beat family can show it (model estimate, only gates/weights)
  novelty  0-100  not already made, not like something the owner rejected
  score = 0.55 demand + 0.25 fit + 0.20 novelty        (wishlist: 0.75 demand + 0.25 novelty)
"""
import json, os, re, time
from pathlib import Path

import llm

STUDIO = Path(os.environ.get("BW_STUDIO_DIR", "/data/storage/studio"))
FAMILIES = {  # exactly what the beat library draws; anything else is "none" (wishlist)
    "elevator": "ONLY: ropes snapping and the car caught by safety gear, speed governor flyweights locking a rope, "
                "safety wedges gripping the guide rail. NOT drawn: counterweights, motors, doors, buttons, cables' inner strands",
    "locks": "ONLY: pin tumbler lock cut open (key cut heights lifting pins to a shear line), cylinder turning a cam/bolt",
    "pressure_shape": "ONLY: airliner side view with windows, window close-ups, skin panels under tension with round vs "
                      "square holes, fatigue cracks at sharp corners, crack-stop holes, box vs cylinder vs sphere vessels",
    "measuring": "ONLY: tape measure with the sliding end hook",
    "engine": "ONLY: one cut-away piston engine cylinder: intake/compression/power/exhaust strokes, valves, spark plug, "
              "piston, connecting rod, crankshaft turning. NOT drawn: whole cars, gearboxes, turbos, electric motors, jets",
    "gears": "ONLY: spur gears meshing (small turns big: speed traded for force, tooth-count ratios, turn counters), "
             "a row of gears alternating direction, a two-speed gearbox with a sliding collar (1st/2nd, shifting). "
             "NOT drawn: bicycles, chains, clutches' friction plates, differentials, planetary gears, whole cars",
    "stapler": "ONLY: a desk stapler cut away (head lowers, blade drives a staple through paper, feed spring reloads) "
               "and a close-up of the anvil folding staple legs inward or outward (pinning). NOT drawn: staple guns, "
               "nail guns, paper clips, binders",
    "seatbelt": "ONLY: a car at night stopping hard with a belted passenger (and a 'no belt' ghost), a seatbelt "
                "retractor cut away (spool, ratchet, pawl, flyweight for fast pulls, steel ball for hard braking) and a "
                "pyrotechnic pretensioner winding the belt tight. NOT drawn: airbags, crumple zones, child seats",
    "plumbing": "ONLY: sink drain with a cut-away U-bend trap, water flowing through it, the water left in the bend "
                "sealing sewer gas out. NOT drawn: toilets' tanks/flush valves, pumps, pipes in walls, water heaters",
}
try:  # owner drawings approved in the Control Center
    from custom_families import active as _active_custom
    FAMILIES.update({c["family"]: "ONLY: " + c["draws"] for c in _active_custom()})
except Exception:  # noqa: BLE001
    pass
MIN_SCORE = 55
PER_FAMILY = 2      # our families are narrow: more than 2 ideas per family are the same video reworded
MADE_FAMILY_PENALTY = 35
MIN_FIT = 0.6
MIN_STAKES = 0.8  # owner 2026-12-04: only real fear/tension (seatbelt in a crash yes; gears/stapler no)

POOL_PROMPT = """You turn trending YouTube Shorts titles into topic ideas for BuiltWhys (English Shorts explaining why
everyday things are built the way they are, animated as technical drawings). Use ONLY the evidence given.
For each idea pick the visual family that can SHOW it, or "none" if no family below can draw it:
""" + "\n".join(f"- {k}: {v}" for k, v in FAMILIES.items()) + """
NEVER propose an idea whose answer is the same mechanism a "made" video of that family already explains
(we never remake a video under a new title); a new idea must need a different explanation.
"stakes" = 0..1 how much the question grips a scrolling viewer: danger or a life saved, "what happens if...",
something everyone has felt but never understood (e.g. a seatbelt locking when yanked), or a myth overturned.
A plain "how does an office object work" is LOW (~0.2); "how a small gear turns a big one" is LOW (~0.2);
"what if the elevator cable snaps" is HIGH (~0.9); "how a seatbelt holds you in a crash" is HIGH (~0.9).
Rules: a topic is a concrete question about a real object/mechanism (no people, no news, no medical/financial advice,
never how to defeat a lock/safety device). Merge near-duplicate titles into one idea. Avoid the "made" and "rejected"
lists and never use a "paused_families" family (not even as a wishlist idea). "fit" = 0..1 how clearly that family can show the answer (1 = exactly what it draws).
For "none", name the family we would need in 1-3 words (e.g. "seatbelt retractor").
Output ONLY JSON: {"topics": [{"topic": "question", "hook": "first spoken line, <= 10 words",
 "family": "elevator|locks|pressure_shape|measuring|none", "fit": 0.0, "needed_family": "", "evidence": ["videoId", ...],
 "stakes": 0.0, "angle": "why people click, 6-12 words"}]}  Give 15-30 ideas; prefer high stakes."""


def _read(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


STOP = {"why", "how", "the", "are", "does", "what", "with", "this", "that", "have", "they", "their", "from", "your",
        "even", "when", "its", "and", "for", "can", "not", "doe", "really", "instead", "inside"}


def _stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def _words(s):
    return {_stem(w) for w in re.findall(r"[a-z]{3,}", s.lower())} - STOP


def _similar(a, b):
    wa, wb = _words(a), _words(b)
    return len(wa & wb) / max(1, len(wa | wb))


def made_topics(studio=STUDIO):
    """What we already made: title + family + every narration word (a topic reworded is still the same video)."""
    out = []
    jobs = studio / "jobs"
    if jobs.is_dir():
        for p in jobs.iterdir():
            sb = _read(p / "storyboard.json", {}) or {}
            t = (sb.get("metadata") or {}).get("title")
            if t:
                text = " ".join([t] + [l for c in sb.get("chapters", []) for l in c.get("lines", [])
                                       ] + [c.get("title", "") for c in sb.get("chapters", [])])
                out.append({"title": t, "family": sb.get("family", ""), "words": _words(text),
                            "covers": [c.get("title", "") for c in sb.get("chapters", [])]})
    return out


def owner_family_verdicts(studio=STUDIO, rejected=None):
    """Families the owner rejected and never approved are off the menu (a rejection says: not this kind of video)."""
    approved, rejected_fams = set(), set()
    jobs = studio / "jobs"
    if jobs.is_dir():
        for p in jobs.iterdir():
            st = _read(p / "status.json", {}) or {}
            fam = (_read(p / "storyboard.json", {}) or {}).get("family", "")
            if st.get("state") in ("approved", "published") and fam:
                approved.add(fam)
    for r in rejected or []:
        if r.get("family") and r.get("source") in ("panel_reject", None) and r.get("studio_job"):
            rejected_fams.add(r["family"])
    return rejected_fams - approved


def _contained(topic, words):
    tw = _words(topic)
    return len(tw & words) / max(1, len(tw))


def rejected_notes(studio=STUDIO):
    p = studio / "topic_feedback.jsonl"
    if not p.is_file():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def score_topics(ideas, research, made, rejected, blocked_families=()):
    by_id = {v["id"]: v for v in research.get("videos", [])}
    top = max([v["signal"] for v in by_id.values()] or [1.0])
    topics, wish = [], {}
    for it in ideas:
        ev = [by_id[i] for i in it.get("evidence", []) if i in by_id]
        if not ev or not it.get("topic"):
            continue  # no measured demand -> no place in the pool
        demand = 100.0 * (sum(v["signal"] for v in ev) / len(ev)) / top
        fam = it.get("family", "none") if it.get("family") in FAMILIES else "none"
        made_same = max([_contained(it["topic"], m["words"]) for m in made if m["family"] in (fam, "")] or [0])
        rej = max([_contained(it["topic"], _words(r.get("title", "") + " " + r.get("note", "") + " " + r.get("topic", "")))
                   for r in rejected] or [0])
        if fam in blocked_families or any(r.get("family") == fam and r.get("whole_family") for r in rejected):
            continue  # the owner paused this family, or rejected it and never approved one
        if made_same >= 0.5:
            continue  # we already made this video (reworded)
        family_made = any(m["family"] == fam for m in made)
        novelty = max(0.0, 100.0 - MADE_FAMILY_PENALTY * family_made
                      - 60 * (rej >= 0.5))
        fit = max(0.0, min(1.0, float(it.get("fit") or 0)))
        stakes = max(0.0, min(1.0, float(it.get("stakes") or 0)))
        evidence = [{"id": v["id"], "title": v["title"][:90], "views": v["views"], "views_per_day": v["views_per_day"],
                     "multiple": v["multiple"], "url": v["url"]} for v in sorted(ev, key=lambda v: -v["signal"])[:3]]
        row = {"topic": it["topic"].strip(), "hook": it.get("hook", ""), "family": fam, "fit": round(fit, 2),
               "angle": it.get("angle", ""), "demand": round(demand), "novelty": round(novelty),
               "stakes": round(stakes, 2), "evidence": evidence}
        if stakes < MIN_STAKES:
            continue  # owner, 2026-12-04: plain "how it works" topics (stapler) are not interesting enough
        if fam != "none" and fit >= MIN_FIT:
            row["score"] = round(0.35 * demand + 0.40 * stakes * 100 + 0.10 * fit * 100 + 0.15 * novelty)
            topics.append(row)
        else:
            need = (it.get("needed_family") or "new family").strip().lower()
            if any(_contained(it["topic"], _words(r.get("title", "") + " " + r.get("topic", ""))) >= 0.34
                   for r in rejected if r.get("whole_family")):
                continue  # e.g. the model filed a paused tape-measure idea under "new family"
            w = wish.setdefault(need, {"family": need, "topics": [], "demand": 0})
            w["topics"].append({"topic": row["topic"], "score": round(0.5 * demand + 0.35 * stakes * 100 + 0.15 * novelty),
                                "evidence": evidence[:1]})
            w["demand"] = max(w["demand"], round(demand))
    topics.sort(key=lambda r: -r["score"])
    kept = []  # one idea per angle, at most PER_FAMILY ideas per family
    for t in topics:
        same = [k for k in kept if k["family"] == t["family"]]
        if len(same) < PER_FAMILY and not any(_contained(t["topic"], _words(k["topic"])) >= 0.6 for k in same):
            kept.append(t)
    topics = kept
    wishlist = sorted(wish.values(), key=lambda w: (-w["demand"], -len(w["topics"])))
    for w in wishlist:
        w["topics"].sort(key=lambda t: -t["score"])
        w["topics"] = w["topics"][:4]
    return topics, wishlist


def build(studio=STUDIO, ask=None, force=False):
    research = _read(studio / "research" / "latest.json")
    if not research or not research.get("videos"):
        return None
    pool_path = studio / "topic_pool.json"
    old = _read(pool_path, {}) or {}
    if not force and old.get("research_fetched_at") == research.get("fetched_at"):
        return old
    made, rejected = made_topics(studio), rejected_notes(studio)
    rows = [{"id": v["id"], "title": v["title"], "views_per_day": v["views_per_day"], "multiple": v["multiple"]}
            for v in research["videos"][:90]]
    made_view = [{"title": m["title"], "family": m["family"], "covers": m["covers"]} for m in made][:40]
    paused = sorted({r["family"] for r in rejected if r.get("whole_family") and r.get("family")}
                    | owner_family_verdicts(studio, rejected))
    user = json.dumps({"evidence": rows, "made": made_view, "paused_families": paused, "rejected": [r.get("title", "") + " — " + r.get("note", "")
                                                                         for r in rejected][:30]}, ensure_ascii=False)
    ask = ask or (lambda s, u: llm.ask(s, u, model=llm.HAIKU, max_tokens=3500, job="topic-pool", step="pool"))
    ideas = llm.parse_json(ask(POOL_PROMPT, user)).get("topics", [])
    blocked = owner_family_verdicts(studio, rejected)
    topics, wishlist = score_topics(ideas, research, made, rejected, blocked)
    states = {t["topic"]: t for t in old.get("topics", [])}
    for t in topics:  # keep production state across rebuilds
        prev = states.get(t["topic"])
        t["state"] = prev.get("state", "pending") if prev else "pending"
        if prev and prev.get("job"):
            t["job"] = prev["job"]
    pool = {"built_at": time.time(), "research_fetched_at": research.get("fetched_at"), "topics": topics,
            "wishlist": wishlist, "formula": "0.35 demand + 0.40 stakes + 0.10 fit + 0.15 novelty (stakes >= 0.65)"}
    tmp = pool_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(pool_path)
    return pool


def choose(studio=STUDIO):
    pool = _read(studio / "topic_pool.json", {}) or {}
    for t in pool.get("topics", []):
        if t.get("state") == "pending" and t.get("score", 0) >= MIN_SCORE:
            return t
    return None


def mark(topic, state, job="", studio=STUDIO):
    p = studio / "topic_pool.json"
    pool = _read(p, {}) or {}
    for t in pool.get("topics", []):
        if t["topic"] == topic:
            t["state"] = state
            if job:
                t["job"] = job
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
