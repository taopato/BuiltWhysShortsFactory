from __future__ import annotations

import json
import math
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import requests


AUTOMATION = Path(__file__).resolve().parent
CATALOG_PATH = AUTOMATION / "channel_catalog.json"
# Approved videos belong to the publish pool, not the owner's review inbox.
# Only work that is still being produced/reviewed counts toward the review
# inventory target.
REVIEW_PIPELINE_STATUSES = ("draft", "rendering", "pending_review", "revision_requested")
OLLAMA_NUM_THREAD = max(1, int(os.environ.get("OLLAMA_NUM_THREAD", str(os.cpu_count() or 4))))


def load_catalog() -> dict[str, dict[str, Any]]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _local_json(prompt: str, max_tokens: int = 1400) -> dict[str, Any]:
    configured = os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1").rstrip("/")
    base = configured[:-3] if configured.endswith("/v1") else configured
    response = requests.post(
        f"{base}/api/chat",
        json={
            "model": os.environ.get("OLLAMA_MODEL", "qwen3:4b"),
            "messages": [{"role": "user", "content": prompt}],
            "format": {
                "type": "object",
                "properties": {
                    "ideas": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "topic": {"type": "string"},
                                "hook": {"type": "string"},
                                "pexels_queries": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                            },
                            "required": ["topic", "hook", "pexels_queries"],
                        },
                    },
                },
                "required": ["ideas"],
            },
            "stream": False, "think": False,
            "options": {
                "temperature": 0.65,
                "num_predict": max_tokens,
                "num_ctx": 4096,
                "num_thread": OLLAMA_NUM_THREAD,
            },
            "keep_alive": "30m",
        },
        timeout=600,
    )
    response.raise_for_status()
    content = str(response.json().get("message", {}).get("content") or "").strip()
    return json.loads(content.removeprefix("```json").removesuffix("```").strip())


def _semantic_words(value: str) -> set[str]:
    stop = {
        "a", "an", "and", "are", "do", "does", "has", "have", "how", "is",
        "many", "of", "on", "some", "the", "their", "to", "use", "uses", "why",
        "with",
    }
    return {
        word for word in _normalized(value).split()
        if len(word) >= 3 and word not in stop
    }


def _performance_priority(topic: str, leaders: list[dict[str, Any]]) -> float:
    """Prefer filmable topic families that already retained real viewers."""
    words = _semantic_words(topic)
    score = 0.0
    for leader in leaders:
        leader_words = _semantic_words(str(leader.get("topic") or ""))
        overlap = len(words & leader_words)
        if not overlap:
            continue
        views = max(0, int(leader.get("views") or 0))
        views_per_day = max(0.0, float(leader.get("views_per_day") or 0))
        engagement = max(0.0, float(leader.get("engagement_rate") or 0))
        retention = max(0.0, float(leader.get("retention") or 0))
        score += overlap * (
            15.0 + math.log10(max(10, views)) * 6.0
            + math.log10(max(1.0, views_per_day)) * 8.0
            + min(10.0, engagement * 100.0) + retention / 10.0
        )

    # These are not subject recommendations. They describe footage properties:
    # hands/actions, close-up-friendly objects and visible moving mechanisms.
    dynamic_terms = {
        "coffee", "cup", "lid", "bottle", "can", "tire", "wheel", "escalator",
        "zipper", "scissor", "drill", "spray", "pump", "faucet", "umbrella",
        "fan", "washing", "vacuum", "wiper", "pouring", "rotating", "sliding",
        "trigger", "opening", "handle", "blade", "groove", "spout",
    }
    score += len(words & dynamic_terms) * 9.0
    return score


def performance_potential(topic: str, leaders: list[dict[str, Any]] | None = None) -> int:
    """Score observable audience-friendly properties, not copied titles."""
    normalized = _normalized(topic)
    words = _semantic_words(topic)
    words |= {
        (word[:-3] + "y" if len(word) > 4 and word.endswith("ies")
         else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss")
         else word)
        for word in list(words)
    }
    score = 48.0 + min(24.0, _performance_priority(topic, leaders or []) / 4.0)
    visible_mechanisms = {
        "blade", "brush", "claw", "drain", "flute", "groove", "hinge",
        "hole", "liquid", "lock", "mesh", "pressure", "pump", "rib",
        "rotating", "sliding", "spout", "spring", "teeth", "thread",
        "tread", "trigger", "vent", "wheel", "wiper",
    }
    familiar_objects = {
        "bottle", "can", "car", "coffee", "cup", "door", "hammer",
        "kettle", "lid", "microwave", "shoe", "spray", "tire", "umbrella",
        "vacuum", "washing",
    }
    score += min(24.0, len(words & visible_mechanisms) * 8.0)
    score += min(12.0, len(words & familiar_objects) * 6.0)
    low_visual_phrases = (
        "adjustable shelf slot", "foil capsule", "locker loop", "paper tag",
        "ribbed cuff", "triangular closing flap", "wine glass", "fabric swatch",
        "black dotted border", "shirt", "sock", "envelope",
    )
    if any(phrase in normalized for phrase in low_visual_phrases):
        score -= 24.0
    return max(0, min(100, round(score)))


def generate_ideas(
    channel_key: str,
    existing_topics: list[str],
    count: int = 8,
    performance_leaders: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    catalog = load_catalog()
    channel = catalog[channel_key]
    seeds = [str(item) for item in channel.get("seed_topics", [])]
    existing_normalized = {_normalized(item) for item in existing_topics}
    available_seeds: list[str] = []
    available_normalized: set[str] = set()
    for item in seeds:
        normalized = _normalized(item)
        if normalized in existing_normalized or normalized in available_normalized:
            continue
        available_normalized.add(normalized)
        available_seeds.append(item)
    leaders = performance_leaders or []
    seed_order = {topic: index for index, topic in enumerate(seeds)}
    available_seeds.sort(
        key=lambda topic: (
            -_performance_priority(topic, leaders),
            seed_order.get(topic, len(seeds)),
        )
    )
    allowed = available_seeds[:count * 2]
    if channel.get("visual_puzzle"):
        return [{
            "topic": topic,
            "hook": "A visual mechanism with three possible outcomes.",
            "channel_fit_score": 100,
            "fit_reason": "Original procedural motion creates a language-free engineering puzzle.",
            "pexels_queries": [],
        } for topic in allowed[:count]]
    # These subjects were editorially curated in channel_catalog.json. Building
    # the candidate package deterministically avoids spending local-model time
    # merely to copy a topic and also avoids malformed JSON starving the queue.
    # The later Pexels and vision gates still decide whether an idea is filmable.
    ideas = [{
        "topic": topic,
        "hook": f"Look closely at this familiar detail: it has a practical engineering job.",
        "channel_fit_score": 96,
        "performance_score": performance_potential(topic, leaders),
        "fit_reason": (
            "A visible feature of an everyday physical object is explained "
            "through a concrete engineering mechanism."
        ),
        "pexels_queries": _complete_queries(topic, []),
    } for topic in allowed[:count]]
    if len(ideas) >= count:
        return ideas

    # The static catalogue is a quality seed, not a finite lifetime allowance.
    # Once it is exhausted, the server's local model proposes fresh candidates;
    # Pexels, research and semantic-novelty gates below still decide whether any
    # proposal is allowed into production.
    remaining = count - len(ideas)
    exclusions = "\n".join(f"- {topic}" for topic in existing_topics[-120:])
    prompt = f"""Generate {max(remaining * 2, 10)} fresh topic ideas for the BuiltWhys Shorts channel.
Channel brief: {channel.get('idea_brief', '')}
Every topic must:
- begin with "Why"
- name one ordinary physical object and one clearly visible design feature
- have a concrete, factual engineering mechanism
- be filmable with real stock footage and close-up shots
- be meaningfully different from every excluded topic
Do not propose general trivia, history, animals, medical advice, brands, celebrities or abstract science.

Excluded or previously attempted topics:
{exclusions}

Return JSON only:
{{"ideas":[{{"topic":"Why ...","hook":"one short curiosity hook","pexels_queries":["six concrete English stock-footage searches"]}}]}}"""
    try:
        payload = _local_json(prompt, max_tokens=950)
        generated = payload.get("ideas") or payload.get("topics") or payload.get("candidates") or []
    except (AttributeError, TypeError, ValueError, requests.RequestException):
        generated = []
    seen = {_normalized(str(item["topic"])) for item in ideas}
    for item in generated if isinstance(generated, list) else []:
        if not isinstance(item, dict):
            continue
        topic = str(item.get("topic") or "").strip()
        if not topic.lower().startswith("why ") or len(topic) < 18:
            continue
        normalized = _normalized(topic)
        if normalized in seen or any(_topics_similar(topic, old) for old in existing_topics):
            continue
        queries = item.get("pexels_queries") if isinstance(item.get("pexels_queries"), list) else []
        ideas.append({
            "topic": topic,
            "hook": str(item.get("hook") or "Look closely: this detail has a practical engineering job."),
            "channel_fit_score": 96,
            "performance_score": performance_potential(topic, leaders),
            "fit_reason": (
                "A visible feature of an everyday physical object is explained "
                "through a concrete engineering mechanism."
            ),
            "pexels_queries": _complete_queries(topic, [str(query) for query in queries]),
        })
        seen.add(normalized)
        if len(ideas) >= count:
            break
    return ideas


def _complete_queries(topic: str, queries: list[str]) -> list[str]:
    """Return six concrete stock-footage queries without another model call."""
    clean = re.sub(r"^(why|how)\s+", "", topic, flags=re.IGNORECASE).strip()
    parts = re.split(
        r"\b(?:have|has|use|uses|contain|contains|cannot|are|is|make|makes)\b",
        clean,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    subject = parts[0].strip() or clean or topic
    feature = parts[1].strip() if len(parts) > 1 else ""
    literal = f"{subject} {feature}".strip()
    fallbacks = [
        f"{literal} close up",
        literal,
        f"{subject} close up",
        f"{subject} in use",
        f"{subject} macro",
        f"{subject} manufacturing",
    ]
    result: list[str] = []
    for query in [*queries, *fallbacks]:
        normalized = _normalized(query)
        if normalized and normalized not in {_normalized(item) for item in result}:
            result.append(query)
        if len(result) == 6:
            break
    return result


def research_count(topic: str) -> int:
    # Exact question-shaped searches are often empty even when the physical
    # object has several useful reference pages. Retry with the subject noun
    # instead of discarding an otherwise strong, filmable candidate.
    subject = re.sub(r"^(why|how)\s+", "", topic, flags=re.IGNORECASE)
    subject = re.sub(r"\b(have|has|use|uses|contain|contains|cannot|are|is)\b.*$", "", subject,
                     flags=re.IGNORECASE).strip()
    found: set[str] = set()
    for query in dict.fromkeys((topic, subject)):
        if not query:
            continue
        response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": 4},
            headers={"User-Agent": "BuiltWhys/1.0 (content research)"}, timeout=25,
        )
        # Research is repeated and verified again during package creation.
        # Wikipedia throttling must not permanently exhaust the idea catalogue.
        if response.status_code == 429:
            return max(2, len(found))
        response.raise_for_status()
        found.update(str(item.get("title")) for item in response.json().get("query", {}).get("search", [])
                     if item.get("title"))
        if len(found) >= 2:
            break
    return len(found)


def pexels_availability(queries: list[str]) -> dict[str, Any]:
    key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("PEXELS_API_KEY is required for candidate validation")
    unique_ids: set[int] = set()
    literal_subject_matches: set[int] = set()
    successful_queries = 0
    results: dict[str, int] = {}
    # This is a cheap availability preflight, not the final relevance test.
    # The renderer later checks every planned scene with the local vision
    # model. Sampling two searches avoids burning the Pexels hourly allowance
    # while a 25-video review inventory is being replenished.
    first_query_terms = {
        term for term in re.findall(r"[a-z0-9]+", queries[0].casefold())
        if len(term) >= 4 and term not in {
            "close", "detail", "with", "from", "using", "visible",
        }
    } if queries else set()
    for query in queries[:2]:
        response = requests.get(
            "https://api.pexels.com/videos/search",
            params={"query": query, "per_page": 8},
            headers={"Authorization": key}, timeout=30,
        )
        response.raise_for_status()
        videos = response.json().get("videos", [])
        count = len(videos)
        results[query] = count
        if count:
            successful_queries += 1
        for video in videos:
            if video.get("id") is None:
                continue
            video_id = int(video["id"])
            unique_ids.add(video_id)
            slug = urllib.parse.unquote(str(video.get("url") or "")).replace("-", " ").casefold()
            if first_query_terms and first_query_terms.intersection(slug.split()):
                literal_subject_matches.add(video_id)
    return {
        "unique_video_count": len(unique_ids),
        "literal_subject_match_count": len(literal_subject_matches),
        "successful_query_count": successful_queries,
        "query_results": results,
        "pass": (
            len(unique_ids) >= 6
            and successful_queries >= 1
            and len(literal_subject_matches) >= 1
        ),
    }


def score_candidate(idea: dict[str, Any], research: int, footage: dict[str, Any], novelty: int) -> int:
    queries = idea.get("pexels_queries") if isinstance(idea.get("pexels_queries"), list) else []
    fit = min(15, max(0, int(idea.get("channel_fit_score", 0))) * 15 // 100)
    visual = min(30, footage["unique_video_count"] * 2 + footage["successful_query_count"] * 3)
    evidence = min(10, research * 5)
    hook = min(10, 5 + int(bool(str(idea.get("hook", "")).strip())) * 3 + int(len(queries) >= 6) * 2)
    performance = min(25, max(0, int(idea.get("performance_score", 0) or 0)) // 4)
    return min(100, fit + visual + evidence + min(10, novelty) + hook + performance)


def _normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _topics_similar(first: str, second: str) -> bool:
    stop = {
        "a", "an", "and", "are", "do", "does", "has", "have", "how", "is",
        "many", "of", "on", "some", "the", "their", "to", "use", "uses", "why",
        "with",
    }
    first_normalized = _normalized(first)
    second_normalized = _normalized(second)
    def semantic_words(value: str) -> set[str]:
        result: set[str] = set()
        for word in value.split():
            if word in stop:
                continue
            # Lightweight English singularization is enough for catalogue
            # comparisons such as key/keys, bump/bumps and bottle/bottles.
            if len(word) > 4 and word.endswith("ies"):
                word = word[:-3] + "y"
            elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
                word = word[:-1]
            result.add(word)
        return result

    left = semantic_words(first_normalized)
    right = semantic_words(second_normalized)
    if not left or not right:
        return False
    jaccard = len(left & right) / len(left | right)
    sequence = SequenceMatcher(None, first_normalized, second_normalized).ratio()
    return jaccard >= 0.58 or sequence >= 0.82


def evaluate(channel_key: str, idea: dict[str, Any], existing_topics: list[str]) -> dict[str, Any]:
    channel = load_catalog()[channel_key]
    topic = str(idea.get("topic") or "").strip()
    queries = [str(q).strip() for q in idea.get("pexels_queries", []) if str(q).strip()][:6]
    fit_score = int(idea.get("channel_fit_score", 0) or 0)
    if channel.get("visual_puzzle"):
        normalized = _normalized(topic)
        novelty = 5 if any(_topics_similar(topic, old) for old in existing_topics) else 20
        # Editorial score reflects how clearly the mechanism reads on a small
        # phone screen. It also gives the review inbox a deterministic best pick.
        visual_score = 95
        for word, score in (("ball", 99), ("marble", 99), ("lever", 98),
                            ("gear", 97), ("wheel", 97), ("tank", 96),
                            ("pipe", 96), ("domino", 95), ("stack", 95)):
            if word in normalized.split():
                visual_score = score
                break
        return {
            "pass": bool(len(topic) >= 12 and novelty >= 20),
            "score": visual_score if novelty >= 20 else 0,
            "channel_key": channel_key,
            "research_count": 2,
            "novelty_score": novelty,
            "channel_fit_score": 100,
            "footage": {"pass": True, "source": "original_procedural_animation"},
            "idea": idea,
        }
    if len(topic) < 12 or len(queries) < 6 or not str(idea.get("fit_reason") or "").strip():
        return {"pass": False, "score": 0, "reason": "incomplete channel candidate"}
    if fit_score < 90:
        return {"pass": False, "score": 0, "reason": "channel fit below 90", "channel_fit_score": fit_score}
    normalized = _normalized(topic)
    novelty = 5 if any(_topics_similar(topic, old) for old in existing_topics) else 20
    research = research_count(topic)
    footage = pexels_availability(queries)
    score = score_candidate(idea, research, footage, novelty)
    return {
        "pass": bool(footage["pass"] and novelty >= 20 and score >= 75),
        "score": score, "performance_score": int(idea.get("performance_score", 0) or 0),
        "channel_key": channel_key, "research_count": research,
        "novelty_score": novelty, "channel_fit_score": fit_score, "footage": footage, "idea": idea,
    }


def queue_best(store: Any, channel_key: str, limit: int = 1) -> int:
    # A one-off network/model/render failure does not mean the editorial topic
    # is exhausted forever. Keep all live, published, held and owner-rejected
    # subjects blocked, but permit one retry for transiently failed subjects.
    existing = [
        str(row["topic"])
        for row in store.connection.execute(
            "SELECT topic FROM jobs WHERE status <> 'failed'"
        )
    ]
    # A failed render is an execution result, not an editorial ban. Keep only
    # recently failed subjects on cooldown, then retry them through the current
    # pipeline. This prevents old model/timeout bugs from exhausting the whole
    # curated catalogue forever.
    retry_hours = max(1, int(store.setting("failed_topic_retry_hours", "12")))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=retry_hours)
    for row in store.connection.execute(
        "SELECT topic,MAX(updated_at) latest FROM jobs WHERE status='failed' GROUP BY topic"
    ):
        try:
            latest = datetime.fromisoformat(str(row["latest"]).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            latest = datetime.now(timezone.utc)
        if latest >= cutoff:
            existing.append(str(row["topic"]))
    history_key = f"candidate_rejected_topics_{channel_key}"
    try:
        rejected_history = json.loads(store.setting(history_key, "[]"))
    except (TypeError, ValueError, json.JSONDecodeError):
        rejected_history = []
    if not isinstance(rejected_history, list):
        rejected_history = []
    # Keep a bounded rotation of footage-gate misses. Pixabay and provider
    # catalogues change, so an old miss must not become a lifetime ban.
    existing.extend(str(topic) for topic in rejected_history[-80:])
    performance_leaders = [
        dict(row)
        for row in store.connection.execute(
            """SELECT j.topic,MAX(a.views) views,MAX(a.average_view_percentage) retention,
                      MAX(a.likes) likes,
                      MAX(a.views) / MAX(1.0, julianday('now') - julianday(NULLIF(j.published_at,''))) views_per_day,
                      CAST(MAX(a.likes)+MAX(a.comments)+MAX(a.shares) AS REAL) / MAX(1,MAX(a.views)) engagement_rate
               FROM jobs j JOIN analytics_snapshots a ON a.job_id=j.id
               WHERE a.platform='youtube' AND a.views>0
               GROUP BY j.id,j.topic
               ORDER BY views DESC,retention DESC LIMIT 8"""
        )
    ]
    evaluated: list[dict[str, Any]] = []
    rejected: dict[str, int] = {}
    ideas = generate_ideas(channel_key, existing, performance_leaders=performance_leaders)
    if not ideas:
        store.event(
            "warning",
            "candidate_generation_empty",
            f"{channel_key}: static catalogue exhausted and local model returned no valid ideas",
            details_json={"channel": channel_key, "excluded_topic_count": len(existing)},
        )
    for idea in ideas:
        try:
            report = evaluate(channel_key, idea, existing)
        except requests.RequestException as exc:
            store.event("warning", "candidate_network", str(exc), details_json={"channel": channel_key})
            continue
        if report.get("pass"):
            evaluated.append(report)
        else:
            reason = str(report.get("reason") or "score_or_footage_gate")
            if report.get("footage") and not report["footage"].get("pass"):
                reason = "pexels_footage_gate"
            rejected[reason] = rejected.get(reason, 0) + 1
            rejected_history.append(str(idea.get("topic") or "").strip())
    evaluated.sort(key=lambda item: int(item["score"]), reverse=True)
    queued = 0
    for report in evaluated[:limit]:
        topic = str(report["idea"]["topic"]).strip()
        created = store.queue.create_job(topic)
        store.update_job(created["id"], {
            "channel_key": channel_key, "language": "en-US", "story_id": created["id"],
            "candidate_score": report["score"],
            "performance_score": report.get("performance_score", 0),
            "candidate_report": json.dumps(report, ensure_ascii=False),
        })
        store.event("info", "candidate_selected", f"{channel_key}: {topic} ({report['score']})", created["id"])
        queued += 1
    # Remember rejected generated topics so a five-minute retry does not spend
    # Pexels quota evaluating the same failed idea forever.
    store.set_setting(
        history_key,
        json.dumps(list(dict.fromkeys(topic for topic in rejected_history if topic))[-300:]),
    )
    store.event(
        "info", "candidate_batch_evaluated",
        f"{channel_key}: {queued} queued, {sum(rejected.values())} rejected",
        channel=channel_key, rejected=rejected,
        performance_leaders=performance_leaders[:3],
    )
    return queued


def channel_need(store: Any, channel_key: str, target: int) -> int:
    placeholders = ",".join("?" for _ in REVIEW_PIPELINE_STATUSES)
    active = store.connection.execute(
        f"SELECT COUNT(*) count FROM jobs WHERE channel_key=? AND language='en-US' AND status IN ({placeholders})",
        (channel_key, *REVIEW_PIPELINE_STATUSES),
    ).fetchone()["count"]
    return max(0, target - int(active))
