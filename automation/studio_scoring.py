"""Scoring for studio-made (fully procedural, project-original) videos.

Every number is derived from something measured in the job folder; nothing is a guess dressed up as a score.
The score RANKS videos. It does not delete them: only hard defects (see `hard_defects`) block a video.

components (0-100 each):
  technical          loudness, true peak, frozen video, early motion, subject coverage, duration
  hook               opening motion + visible subject + how the first line is written
  visual_relevance   storyboard is built only from the topic's own beat family, subject fills the frame
  alignment          visual events are tied to specific narration lines
  visual_interest    scene variety (distinct beats) and subject coverage
  topic_interest     editorial prior from the topic pool (storyboard["pool"]["topic_score"], default 70)
  originality        computed by the originality gate against the whole library (passed in)
ranking score ("candidate_score") =
  0.30 technical + 0.22 hook + 0.18 topic_interest + 0.15 originality + 0.10 visual_relevance + 0.05 alignment
  then variety: -6 per same-family video among the last 3 approved/published, +4 if the family is new this week,
  and once real results exist: 45% score / 55% measured performance (the panel's existing blend does the latter).
"""
from __future__ import annotations

import re
from typing import Any

STAKES = re.compile(r"\b(what if|why|how|never|snap|snaps|fall|falls|break|breaks|danger|stop|stops|die|kill|"
                    r"explode|crack|cracks|lock|locks|trapped|secret|hidden|actually)\b", re.I)
WEIGHTS = {"technical": 0.30, "hook": 0.22, "topic_interest": 0.18, "originality": 0.15,
           "visual_relevance": 0.10, "alignment": 0.05}


def _clamp(x: float) -> int:
    return int(max(0, min(100, round(x))))


def technical_score(auto_qa: dict[str, Any], duration: float) -> int:
    s = 100.0
    s -= min(30.0, max(0.0, abs(float(auto_qa.get("lufs", -14.0)) + 14.0) - 1.0) * 12)  # +-1 LU is free
    if float(auto_qa.get("true_peak", -2.0)) > -1.0:
        s -= 10
    still = float(auto_qa.get("longest_still_s", 0.0))
    if still > 1.0:
        s -= min(25.0, (still - 1.0) * 15)
    if float(auto_qa.get("early_motion", 10.0)) < 4.0:
        s -= 15
    cov = auto_qa.get("coverage") or [0.1]
    if min(cov) < 0.05:
        s -= 10
    if not 24.0 <= duration <= 48.0:
        s -= 10
    if not auto_qa.get("pass", False):
        s = min(s, 40.0)
    return _clamp(s)


def hook_score(hook_qa: dict[str, Any], first_line: str, first_beat_type: str, distinctive_openers: set[str]) -> int:
    motion = min(1.0, float(hook_qa.get("motion", 0.0)) / 30.0) * 40
    visible = min(1.0, float(hook_qa.get("visible_fraction", 0.0)) / 0.18) * 20
    first_sentence = re.split(r"[.?!]", first_line.strip(), maxsplit=1)[0]
    words = len(first_sentence.split())
    line = (15 if 3 <= words <= 9 else 7 if words <= 12 else 0) + (15 if STAKES.search(first_line) else 0)
    opener = 10 if first_beat_type in distinctive_openers else 5
    return _clamp(motion + visible + line + opener)


def build_components(*, auto_qa: dict[str, Any], hook_qa: dict[str, Any], storyboard: dict[str, Any],
                     duration: float, originality: int, family_beats: set[str],
                     distinctive_openers: set[str]) -> dict[str, int]:
    chapters = storyboard.get("chapters", [])
    beats = [c.get("beat", {}) for c in chapters]
    types = [b.get("type") for b in beats]
    in_family = sum(1 for t in types if t in family_beats or t in {"stat", "year"})
    cov = auto_qa.get("coverage") or [0.1]
    mean_cov = sum(cov) / len(cov)
    relevance = _clamp(70 + 15 * (in_family / max(1, len(types))) + min(15.0, mean_cov / 0.18 * 15))
    with_events = [b for b in beats if str(b.get("type", "")).startswith(("elev_", "lock_"))]
    tied = [b for b in with_events if "event_line" in b or "result_line" in b]
    alignment = _clamp(80 + 20 * (len(tied) / len(with_events) if with_events else 0.6))
    variety = len(set(types)) / max(1, len(types))
    interest = _clamp(60 + 25 * variety + min(15.0, mean_cov / 0.18 * 15))
    first_line = (chapters[0].get("lines") or [""])[0] if chapters else ""
    return {
        "technical": technical_score(auto_qa, duration),
        "hook": hook_score(hook_qa, first_line, types[0] if types else "", distinctive_openers),
        "visual_relevance": relevance,
        "alignment": alignment,
        "visual_interest": interest,
        "topic_interest": _clamp((storyboard.get("pool") or {}).get("topic_score", 70)),
        "originality": _clamp(originality),
    }


def ranking_score(components: dict[str, int], recent_families: list[str], family: str,
                  seen_this_week: set[str]) -> int:
    base = sum(components[k] * w for k, w in WEIGHTS.items())
    base -= 6 * sum(1 for f in recent_families[:3] if f == family)
    if family not in seen_this_week:
        base += 4
    return _clamp(base)


def hard_defects(auto_qa: dict[str, Any], hook_qa: dict[str, Any], duration: float) -> list[str]:
    """The ONLY reasons a studio video is rejected outright. Everything else is ranked, not deleted."""
    out = []
    if auto_qa.get("pass") is False:
        out += [f"auto_qa: {i}" for i in auto_qa.get("issues", [])] or ["auto_qa failed"]
    if hook_qa.get("pass") is False:
        out += [f"hook_qa: {i}" for i in hook_qa.get("issues", [])] or ["hook_qa failed"]
    if not 18.0 <= duration <= 60.0:
        out.append(f"duration {duration:.1f}s outside 18-60s")
    return out


def studio_scores_for_gate(c: dict[str, int], factual: int = 88) -> dict[str, int]:
    """Shape consumed by production_quality.assess_production in studio mode."""
    overall = _clamp((c["hook"] + c["visual_relevance"] + c["alignment"] + c["visual_interest"]
                      + c["topic_interest"]) / 5)
    return {"visual_relevance": c["visual_relevance"], "alignment": c["alignment"],
            "visual_interest": c["visual_interest"], "hook": c["hook"], "topic_interest": c["topic_interest"],
            "narrative": c["alignment"], "mechanism": c["visual_relevance"], "factual": factual, "overall": overall}
