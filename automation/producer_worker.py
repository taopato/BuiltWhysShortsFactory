from __future__ import annotations

import argparse
import ast
import html
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont

from control_center_store import ControlCenterStore
from candidate_planner import _complete_queries, channel_need, load_catalog, queue_best
from generate_pexels_batch import QUERIES as DEFAULT_PEXELS_QUERIES
from notifier import notify
from review_queue import DEFAULT_DB, QueueError, utc_now
from visual_puzzle import render as render_visual_puzzle, storyboard as visual_storyboard
from mechanism_animation import install_hybrid_mechanism
from visual_quality import compile_visual_contract
from production_contract import (
    MAX_HOOK_WORDS,
    MAX_SCRIPT_WORDS_EN,
    MIN_HOOK_WORDS,
    MIN_SCRIPT_WORDS,
    SCENE_COUNT,
    validate_contract,
)


ROOT = Path(__file__).resolve().parents[1]
AUTOMATION = ROOT / "automation"
PILOTS = AUTOMATION / "pilots"
OLLAMA_NUM_THREAD = max(1, int(os.environ.get("OLLAMA_NUM_THREAD", str(os.cpu_count() or 4))))


def decode_model_json(content: str) -> dict[str, Any]:
    """Recover common local-model punctuation mistakes without another inference."""
    cleaned = content.strip().removeprefix("```json").removeprefix("```")
    cleaned = cleaned.removesuffix("```").strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start:end + 1]
    candidates = [cleaned]
    repaired = re.sub(r",(\s*[}\]])", r"\1", cleaned)
    # Qwen occasionally omits a comma between two line-oriented object fields.
    repaired = re.sub(
        r'(?<=[}"\]\d])(\s*\n\s*)(?="[^"\n]+"\s*:)',
        r",\1",
        repaired,
    )
    candidates.append(repaired)
    last_error: Exception | None = None
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
            if isinstance(payload, dict):
                return payload
        except (json.JSONDecodeError, TypeError) as exc:
            last_error = exc
        try:
            payload = ast.literal_eval(candidate)
            if isinstance(payload, dict):
                return payload
        except (SyntaxError, ValueError, TypeError) as exc:
            last_error = exc
    raise QueueError(f"local model JSON could not be repaired: {last_error}")


def ollama_json(
    prompt: str,
    temperature: float,
    max_tokens: int = 650,
    response_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Use Ollama's native API so Qwen thinking can be disabled on CPU servers."""
    configured = os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1").rstrip("/")
    base = configured[:-3] if configured.endswith("/v1") else configured
    last_error: Exception | None = None
    for attempt in range(2):
        request_prompt = "/no_think\n" + (prompt if attempt == 0 else (
            prompt + "\nYour previous response was invalid or truncated. Return one compact, complete JSON object only."
        ))
        request_payload = {
            "model": os.environ.get("OLLAMA_MODEL", "qwen3:1.7b"),
            "messages": [{"role": "user", "content": request_prompt}],
            "stream": False,
            "think": False,
            "options": {
                "temperature": temperature if attempt == 0 else min(temperature, 0.15),
                "num_predict": max_tokens if attempt == 0 else max(450, max_tokens),
                "num_ctx": 4096,
                "num_thread": OLLAMA_NUM_THREAD,
            },
            "keep_alive": "30m",
        }
        # Ollama's JSON grammar is extremely slow on this CPU deployment.
        # Prompts already specify the fields, and decode_model_json validates
        # and repairs the response. The grammar remains opt-in for future GPUs.
        if os.environ.get("OLLAMA_USE_JSON_GRAMMAR", "false").lower() in {
            "1", "true", "yes", "on",
        }:
            request_payload["format"] = response_schema or "json"
        response = requests.post(
            f"{base}/api/chat",
            json=request_payload,
            timeout=360,
        )
        response.raise_for_status()
        content = str(response.json().get("message", {}).get("content") or "").strip()
        if not content:
            last_error = QueueError("local model returned an empty response")
            continue
        try:
            return decode_model_json(content)
        except (QueueError, ValueError, TypeError) as exc:
            last_error = exc
    raise QueueError(f"local model returned invalid JSON twice: {last_error}")


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:48]


def safe_cover(value: str) -> str:
    value = value.translate(str.maketrans({"İ": "I", "ı": "I", "Ş": "S", "ş": "S", "Ğ": "G", "ğ": "G", "Ü": "U", "ü": "U", "Ö": "O", "ö": "O", "Ç": "C", "ç": "C"}))
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().upper()
    cleaned = re.sub(r"[^A-Z0-9 ?!-]+", "", value).strip()
    if len(cleaned) <= 42:
        return cleaned or "BUILT DIFFERENT"
    # Never expose a character-level truncation such as "ENGINEERING SE".
    # Keep the longest complete-word prefix that the safe-area renderer accepts.
    words: list[str] = []
    for word in cleaned.split():
        candidate = " ".join([*words, word])
        if len(candidate) > 42:
            break
        words.append(word)
    return " ".join(words) or "BUILT DIFFERENT"


def normalized_hashtags(values: Any) -> list[str]:
    if not isinstance(values, list):
        values = str(values or "").replace(",", " ").split()
    tags = []
    for value in values:
        tag = re.sub(r"[^\w]", "", str(value), flags=re.UNICODE).strip("_")
        if tag and f"#{tag}" not in tags:
            tags.append(f"#{tag}")
    return tags[:8]


def assess_editorial_package(
    topic: str,
    title: str,
    script: str,
    research_context: str = "",
) -> dict[str, Any]:
    """Score every package with the local model before footage is downloaded."""
    prompt = f"""Audit this factual YouTube Short package for BuiltWhys.
Topic: {topic}
Title: {title}
Narration: {script}
Research evidence available to the writer: {research_context or "none supplied"}

Return JSON only:
{{"topic_interest":0,"hook_strength":0,"narrative_flow":0,"clarity":0,
"mechanism_value":0,"visual_storytelling":0,"factual_grounding":0,"overall":0,
"unsupported_claims":["claim or technical term not supported by the evidence"],
"weaknesses":["specific weakness"],"passed":true}}
Score each field from 0 to 100. Be strict:
- topic_interest: a broad audience would stop because the everyday detail creates a real question;
- hook_strength: the first sentence creates an immediate curiosity gap without clickbait;
- narrative_flow: every sentence advances hook, mechanism and payoff with no filler;
- clarity: one listen is enough to understand it;
- mechanism_value: it explains a concrete physical reason rather than generic trivia;
- visual_storytelling: every spoken beat names something that can be shown literally with real footage;
- visual_storytelling is zero when narration mentions dates, inventors, patents,
  companies, historical origin or other facts that the planned object footage cannot literally show;
- factual_grounding: all technical parts, actions and causal claims are supported by the research evidence
  and actually belong to the named object; invented valves, blocks, manifolds or mechanisms score zero;
- overall is not an average inflated by one strong field.
Set passed=true only when topic_interest>=78, hook_strength>=80, narrative_flow>=78,
clarity>=80, mechanism_value>=82, visual_storytelling>=80, factual_grounding>=82 and overall>=80."""
    use_model_audit = (
        os.environ.get("EDITORIAL_MODEL_AUDIT", "false").strip().lower()
        in {"1", "true", "yes", "on"}
    )
    try:
        payload = ollama_json(prompt, 0.0, 300) if use_model_audit else {}
    except Exception:
        payload = {}
    if not payload:
        sentences = [
            item.strip()
            for item in re.split(r"(?<=[.!?])\s+", script.strip())
            if item.strip()
        ]
        words = script.split()
        first = sentences[0].split() if sentences else []
        sentence_lengths = [len(item.split()) for item in sentences]
        structural = (
            len(sentences) == SCENE_COUNT
            and MIN_SCRIPT_WORDS <= len(words) <= MAX_SCRIPT_WORDS_EN
            and MIN_HOOK_WORDS <= len(first) <= MAX_HOOK_WORDS
        )
        hook_markers = re.search(
            r"\b(?:why|wonder|notice|look|ever|tiny|hidden)\b|\?",
            sentences[0] if sentences else "",
            flags=re.IGNORECASE,
        )
        mechanism_markers = re.findall(
            r"\b(?:because|so|allows?|prevents?|forces?|creates?|keeps?|"
            r"channels?|distributes?|reduces?|increases?|lets?|means?)\b",
            script,
            flags=re.IGNORECASE,
        )
        unfilmable_history = bool(re.search(
            r"\b(?:18|19|20)\d{2}\b|\b(?:inventor|patent|company|founded|"
            r"invented|history|historical|originally)\b",
            script,
            flags=re.IGNORECASE,
        ))
        evidence_terms = {
            word for word in re.findall(r"[a-z]{5,}", research_context.casefold())
        }
        script_terms = {
            word for word in re.findall(r"[a-z]{5,}", script.casefold())
        }
        topic_terms = {
            word.rstrip("s")
            for word in re.findall(r"[a-z]{4,}", topic.casefold())
            if word not in {"why", "have", "has", "with", "along", "both", "contain"}
        }
        normalized_evidence_terms = {word.rstrip("s") for word in evidence_terms}
        evidence_overlap = len(evidence_terms & script_terms)
        subject_evidence_overlap = len(topic_terms & normalized_evidence_terms)
        research_grounded = (
            len(research_context.strip()) >= 160
            and (evidence_overlap >= 3 or subject_evidence_overlap >= 1)
        )
        topic_interest = 90 if topic.casefold().startswith("why ") else 78
        hook_strength = 92 if hook_markers and structural else (82 if structural else 0)
        narrative_flow = 90 if structural else 0
        clarity = (
            92 if structural and all(7 <= length <= 20 for length in sentence_lengths)
            else (82 if structural else 0)
        )
        mechanism_value = (
            min(96, 82 + len(mechanism_markers) * 3)
            if structural and len(mechanism_markers) >= 1 else 0
        )
        visual_storytelling = 92 if structural and not unfilmable_history else 0
        factual_grounding = 90 if research_grounded else 0
        overall = min(
            topic_interest, hook_strength, narrative_flow, clarity,
            mechanism_value, visual_storytelling, factual_grounding,
        )
        payload = {
            "topic_interest": topic_interest,
            "hook_strength": hook_strength,
            "narrative_flow": narrative_flow,
            "clarity": clarity,
            "mechanism_value": mechanism_value,
            "visual_storytelling": visual_storytelling,
            "factual_grounding": factual_grounding,
            "overall": overall,
            "unsupported_claims": [],
            "weaknesses": (
                [] if overall >= 80 else [
                    "deterministic audit requires six clear beats, a visible "
                    "mechanism and research terms that support the narration"
                ]
            ),
            "evaluation_mode": "deterministic_evidence_audit",
        }
    score_names = (
        "topic_interest", "hook_strength", "narrative_flow", "clarity",
        "mechanism_value", "visual_storytelling", "factual_grounding", "overall",
    )
    scores = {
        name: max(0, min(100, int(payload.get(name) or 0)))
        for name in score_names
    }
    thresholds = {
        "topic_interest": 78,
        "hook_strength": 80,
        "narrative_flow": 78,
        "clarity": 80,
        "mechanism_value": 82,
        "visual_storytelling": 80,
        "factual_grounding": 82,
        "overall": 80,
    }
    words = len(script.split())
    first_sentence = re.split(r"[.!?]", script, maxsplit=1)[0].split()
    sentence_count = len([
        item for item in re.split(r"(?<=[.!?])\s+", script.strip()) if item.strip()
    ])
    unfilmable_history = bool(re.search(
        r"\b(?:18|19|20)\d{2}\b|\b(?:inventor|inventors|patent|patented|company|companies|"
        r"founded|invented|history|historical|originally)\b",
        script,
        flags=re.IGNORECASE,
    ))
    passed = (
        all(scores[name] >= minimum for name, minimum in thresholds.items())
        and MIN_SCRIPT_WORDS <= words <= MAX_SCRIPT_WORDS_EN
        and MIN_HOOK_WORDS <= len(first_sentence) <= MAX_HOOK_WORDS
        and sentence_count == SCENE_COUNT
        and not unfilmable_history
    )
    structural_weaknesses: list[str] = []
    if not MIN_SCRIPT_WORDS <= words <= MAX_SCRIPT_WORDS_EN:
        structural_weaknesses.append(
            f"narration length is {words} words; expected {MIN_SCRIPT_WORDS}-{MAX_SCRIPT_WORDS_EN}"
        )
    if not MIN_HOOK_WORDS <= len(first_sentence) <= MAX_HOOK_WORDS:
        structural_weaknesses.append(
            f"opening sentence is {len(first_sentence)} words; "
            f"expected {MIN_HOOK_WORDS}-{MAX_HOOK_WORDS}"
        )
    if sentence_count != SCENE_COUNT:
        structural_weaknesses.append(
            f"narration has {sentence_count} sentences; expected {SCENE_COUNT}"
        )
    return {
        **scores,
        "passed": passed,
        "script_words": words,
        "hook_words": len(first_sentence),
        "sentence_count": sentence_count,
        "weaknesses": [
            str(item).strip()
            for item in payload.get("weaknesses", [])
            if str(item).strip()
        ][:5] + structural_weaknesses + (
            ["narration contains history, dates, patents or companies that literal stock footage cannot show"]
            if unfilmable_history else []
        ),
        "unsupported_claims": [
            str(item).strip()
            for item in payload.get("unsupported_claims", [])
            if str(item).strip()
        ][:6],
        "evaluation_mode": str(payload.get("evaluation_mode") or "local_model"),
    }


def wiki_context(topic: str) -> tuple[list[dict[str, str]], str]:
    # A complete question often retrieves an unrelated article. Search the
    # physical object and its visible feature separately, then fetch extracts
    # so the factual gate receives useful evidence instead of tiny snippets.
    clean = re.sub(r"^(why|how)\s+", "", topic, flags=re.IGNORECASE).strip()
    parts = re.split(
        r"\b(?:have|has|use|uses|contain|contains|are|is|make|makes|can)\b",
        clean,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    subject = parts[0].strip()
    feature = parts[1].strip() if len(parts) > 1 else ""
    subject_terms = {
        term.rstrip("s")
        for term in re.findall(r"[a-z0-9]+", subject.casefold())
        if len(term) >= 3
    }

    def subject_is_present(value: str) -> bool:
        value_terms = {
            term.rstrip("s")
            for term in re.findall(r"[a-z0-9]+", value.casefold())
            if len(term) >= 3
        }
        return bool(subject_terms) and subject_terms.issubset(value_terms)

    queries = list(dict.fromkeys(item for item in (subject, feature, topic) if len(item) >= 3))
    headers = {"User-Agent": "BuiltWhys/1.0 (educational content research)"}
    results: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for query in queries:
        response = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query", "list": "search", "srsearch": query,
                "format": "json", "utf8": 1, "srlimit": 5,
            },
            headers=headers, timeout=30,
        )
        if response.status_code == 429:
            break
        response.raise_for_status()
        for item in response.json().get("query", {}).get("search", []):
            title = str(item.get("title") or "").strip()
            if title and title.casefold() not in seen_titles:
                seen_titles.add(title.casefold())
                results.append(item)
        if len(results) >= 15:
            break
    # The legacy Action API is aggressively rate-limited on datacenter IPs.
    # Wikimedia's current REST search remains available and returns enough
    # grounded context to avoid sending an empty evidence set to the writer.
    rest_results: list[dict[str, Any]] = []
    rest_seen: set[str] = set()
    for query in queries:
        try:
            response = requests.get(
                "https://en.wikipedia.org/w/rest.php/v1/search/page",
                params={"q": query, "limit": 8},
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()
            for page in response.json().get("pages", []):
                title = str(page.get("title") or "").strip()
                if not title or title.casefold() in rest_seen:
                    continue
                rest_seen.add(title.casefold())
                rest_results.append({
                    "title": title,
                    "snippet": " ".join(filter(None, [
                        str(page.get("description") or "").strip(),
                        str(page.get("excerpt") or "").strip(),
                    ])),
                })
        except requests.RequestException:
            continue
        if len(rest_results) >= 15:
            break
    results = rest_results + results

    sources, context = [], []
    direct_url = (
        "https://en.wikipedia.org/wiki/"
        + urllib.parse.quote(subject.replace(" ", "_"))
    )
    try:
        direct = requests.get(direct_url, headers=headers, timeout=30)
        if direct.status_code == 200:
            paragraphs = []
            for paragraph_html in re.findall(
                r"<p\b[^>]*>(.*?)</p>",
                direct.text,
                flags=re.IGNORECASE | re.DOTALL,
            ):
                paragraph = html.unescape(
                    re.sub(r"\s+", " ", re.sub("<[^>]+>", "", paragraph_html))
                ).strip()
                if len(paragraph) >= 80:
                    paragraphs.append(paragraph)
                if sum(len(item) for item in paragraphs) >= 1600:
                    break
            direct_evidence = " ".join(paragraphs)
            if subject_is_present(direct_evidence):
                sources.append({
                    "title": subject,
                    "publisher": "Wikipedia research seed",
                    "url": direct.url,
                    "accessed_at": utc_now()[:10],
                })
                context.append(f"{subject}: {direct_evidence[:1800]}")
    except requests.RequestException:
        pass
    for item in results[:12]:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        extract = ""
        try:
            detail = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "prop": "extracts", "exintro": 1,
                    "explaintext": 1, "redirects": 1, "titles": title,
                    "format": "json",
                },
                headers=headers, timeout=30,
            )
            if detail.status_code != 429:
                detail.raise_for_status()
                pages = detail.json().get("query", {}).get("pages", {})
                extract = next(
                    (str(page.get("extract") or "") for page in pages.values() if page.get("extract")),
                    "",
                )
        except requests.RequestException:
            extract = ""
        snippet = re.sub("<[^>]+>", "", str(item.get("snippet", "")))
        evidence = extract or snippet
        if not subject_is_present(f"{title} {evidence}"):
            continue
        sources.append({
            "title": title, "publisher": "Wikipedia research seed",
            "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
            "accessed_at": utc_now()[:10],
        })
        context.append(f"{title}: {evidence[:1800]}")
        if len([item for item in sources if item.get("publisher") == "Wikipedia research seed"]) >= 4:
            break
    # Wikipedia describes the object well but often omits the small design
    # feature itself. Add independent search-result evidence for that exact
    # mechanism so the writer is not forced to invent the missing link.
    try:
        web = requests.get(
            "https://html.duckduckgo.com/html/",
            params={"q": f"{topic} engineering design reason"},
            headers={"User-Agent": "Mozilla/5.0 (BuiltWhys research bot)"},
            timeout=20,
        )
        web.raise_for_status()
        links = re.findall(
            r'class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            web.text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        snippets = re.findall(
            r'class="result__snippet"[^>]*>(.*?)</(?:a|div)>',
            web.text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        for link, snippet_html in zip(links[:6], snippets[:6]):
            url = html.unescape(link[0])
            if "uddg=" in url:
                url = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("uddg", [url])[0]
            title = html.unescape(re.sub("<[^>]+>", "", link[1])).strip()
            snippet = html.unescape(re.sub("<[^>]+>", "", snippet_html)).strip()
            if not title or len(snippet) < 45 or not subject_is_present(f"{title} {snippet}"):
                continue
            sources.append({
                "title": title,
                "publisher": urllib.parse.urlparse(url).netloc or "Web research result",
                "url": url,
                "accessed_at": utc_now()[:10],
            })
            context.append(f"{title}: {snippet[:900]}")
            if len([item for item in sources if item.get("publisher") != "Wikipedia research seed"]) >= 3:
                break
    except requests.RequestException:
        pass
    while len(sources) < 2:
        sources.append({
            "title": f"Research required: {topic}", "publisher": "BuiltWhys research queue",
            "url": "https://en.wikipedia.org/wiki/Special:Search?search=" + urllib.parse.quote(topic),
            "accessed_at": utc_now()[:10],
        })
    return sources, "\n".join(context)


def ollama_package(topic: str, context: str, existing_script: str = "", mode: str = "full",
                   language: str = "en-US", channel_key: str = "builtwhys",
                   revision_note: str = "") -> dict[str, Any]:
    language_name = "Turkish" if language == "tr-TR" else "English"
    channel = load_catalog().get(channel_key, load_catalog()["builtwhys"])
    prompt = f"""Create an original {channel['name']} vertical factual Short package.
Channel contract: {channel['idea_brief']}
Required scope: {', '.join(channel['must_include'])}
Forbidden scope: {', '.join(channel['exclude'])}
Topic: {topic}
Revision mode: {mode}
Output language: {language_name}
Research snippets (use only as factual seeds, do not copy wording): {context}
Existing script: {existing_script}
Owner revision request (mandatory; implement it exactly when present): {revision_note or "none"}
Return JSON only with: title, sentences, cover_text, pexels_queries, caption, hashtags.
Rules: title <=70 characters; script {MIN_SCRIPT_WORDS}-90 words; curiosity hook in first sentence;
explain one concrete mechanism; no unsupported numbers; original wording; exactly {SCENE_COUNT} distinct,
specific English-language Pexels search queries; caption <=700 characters; hashtags is an array of 5 items.
The sentences array must contain exactly {SCENE_COUNT} chronological sentences of 10-14 words each. Each sentence is one visual scene
and must emphasize concrete objects/actions that can be shown literally during that sentence.
Never mention dates, inventors, patents, companies, brands, historical origin or named people.
Sentence one must open on the visible object and feature, not its history.
Write title, sentences, cover_text, caption and hashtags in {language_name}."""
    package_schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "sentences": {
                "type": "array",
                "minItems": SCENE_COUNT,
                "maxItems": SCENE_COUNT,
                "items": {"type": "string"},
            },
            "cover_text": {"type": "string"},
            "pexels_queries": {
                "type": "array",
                "minItems": SCENE_COUNT,
                "maxItems": SCENE_COUNT,
                "items": {"type": "string"},
            },
            "caption": {"type": "string"},
            "hashtags": {
                "type": "array",
                "minItems": 5,
                "maxItems": 5,
                "items": {"type": "string"},
            },
        },
        "required": [
            "title", "sentences", "cover_text", "pexels_queries",
            "caption", "hashtags",
        ],
    }
    package = ollama_json(prompt, 0.35, 480, response_schema=package_schema)
    structured_sentences = [
        str(item).strip().rstrip(".!?") + "."
        for item in package.get("sentences", [])
        if str(item).strip()
    ]
    if len(structured_sentences) == SCENE_COUNT:
        package["script"] = " ".join(structured_sentences)
    model_queries = (
        [str(item).strip() for item in package.get("pexels_queries", []) if str(item).strip()]
        if isinstance(package.get("pexels_queries"), list)
        else []
    )
    # Smaller CPU-friendly models sometimes return five otherwise valid
    # searches. Complete the six-scene stock plan deterministically instead
    # of discarding the whole editorial package or running another inference.
    package["pexels_queries"] = _complete_queries(topic, model_queries)
    queries = package["pexels_queries"]
    if len(queries) < SCENE_COUNT:
        raise QueueError(f"could not construct {SCENE_COUNT} concrete stock queries")
    script = str(package.get("script", "")).strip()
    sentence_count = len([
        item for item in re.split(r"(?<=[.!?])\s+", script) if item.strip()
    ])
    if not MIN_SCRIPT_WORDS <= len(script.split()) <= MAX_SCRIPT_WORDS_EN or sentence_count != SCENE_COUNT:
        for _ in range(2):
            repair_prompt = f"""Rebuild the following {language_name} Short narration as {SCENE_COUNT} visual beats.
Preserve its supported factual claims and mechanism. Do not introduce new numbers, claims or examples.
Remove dates, inventors, patents, companies, brands, named people and historical-origin statements.
Beat 1 must be a curiosity hook. Beats 2-5 reveal the concrete mechanism in order. Beat 6 is the payoff.
Every beat must contain 8-20 words, emphasize one literal visible object/action, and avoid repetition.
Return JSON only with: {{"sentences":["beat 1","beat 2","beat 3","beat 4","beat 5","beat 6"]}}.
Narration: {script}"""
            repaired = ollama_json(repair_prompt, 0.1, 420)
            sentences = [
                str(item).strip().rstrip(".!?") + "."
                for item in repaired.get("sentences", [])
                if str(item).strip()
            ]
            if len(sentences) != SCENE_COUNT:
                continue
            candidate = " ".join(sentences)
            beat_lengths = [len(item.split()) for item in sentences]
            if (
                MIN_SCRIPT_WORDS <= len(candidate.split()) <= MAX_SCRIPT_WORDS_EN
                and all(7 <= length <= 21 for length in beat_lengths)
            ):
                script = candidate
                break
            if len(sentences) == SCENE_COUNT:
                script = candidate
        final_sentence_count = len([
            item for item in re.split(r"(?<=[.!?])\s+", script) if item.strip()
        ])
        if not MIN_SCRIPT_WORDS <= len(script.split()) <= MAX_SCRIPT_WORDS_EN or final_sentence_count != SCENE_COUNT:
            raise QueueError(
                "local model could not produce a valid narration timeline "
                f"(words={len(script.split())}, sentences={final_sentence_count})"
            )
        package["script"] = script
    package["hashtags"] = normalized_hashtags(package.get("hashtags"))
    editorial = assess_editorial_package(
        topic, str(package.get("title") or topic), str(package.get("script") or ""), context
    )
    if not editorial["passed"]:
        repair_prompt = f"""Rewrite this BuiltWhys package so it passes a strict editorial audit.
Topic: {topic}
Research seeds: {context}
Current title: {package.get('title', '')}
Current narration: {package.get('script', '')}
Audit weaknesses: {json.dumps(editorial.get('weaknesses', []), ensure_ascii=False)}
Unsupported claims to remove: {json.dumps(editorial.get('unsupported_claims', []), ensure_ascii=False)}

Return JSON only with title, script, cover_text and caption.
Requirements:
- title no more than 70 characters;
- narration contains {MIN_SCRIPT_WORDS}-90 words;
- narration contains exactly {SCENE_COUNT} chronological sentences of similar spoken length;
- first sentence is a 4-18 word curiosity hook about the visible design detail;
- each sentence is one literal visual scene, so do not change subjects halfway through a sentence;
- every sentence advances one coherent story: visible mystery, physical mechanism, practical payoff;
- use concrete visible nouns/actions so each narration beat can be illustrated literally;
- no filler, vague claims, unsupported numbers, invented history or repetition;
- remove every date, inventor, patent, company, brand and historical-origin statement;
- every sentence must describe the visible object, a visible action or its physical response;
- preserve only facts supported by the supplied research seeds."""
        repaired = ollama_json(repair_prompt, 0.15, 450)
        for key in ("title", "script", "cover_text", "caption"):
            if str(repaired.get(key) or "").strip():
                package[key] = str(repaired[key]).strip()
        # Editorial rewrites can accidentally undo the already valid six-beat
        # timeline. Repair structure again before the final audit instead of
        # discarding an otherwise strong topic.
        repaired_script = str(package.get("script") or "").strip()
        repaired_sentences = [
            item for item in re.split(r"(?<=[.!?])\s+", repaired_script)
            if item.strip()
        ]
        if (
            not MIN_SCRIPT_WORDS <= len(repaired_script.split()) <= MAX_SCRIPT_WORDS_EN
            or len(repaired_sentences) != SCENE_COUNT
        ):
            for _ in range(2):
                timeline = ollama_json(
                    f"""Repair this {language_name} narration timeline without adding unsupported facts.
Return JSON only:
{{"sentences":["scene 1","scene 2","scene 3","scene 4","scene 5","scene 6"]}}
Rules: exactly {SCENE_COUNT} sentences; total {MIN_SCRIPT_WORDS}-90 words;
the current narration has {len(repaired_script.split())} words, so correct that exact deficit;
each sentence 10-18 words; sentence one is the curiosity hook; preserve the
same object, mechanism and payoff; remove dates, names, brands and history.
Narration: {repaired_script}""",
                    0.1,
                    420,
                )
                sentences = [
                    str(item).strip().rstrip(".!?") + "."
                    for item in timeline.get("sentences", [])
                    if str(item).strip()
                ]
                candidate = " ".join(sentences)
                if (
                    len(sentences) == SCENE_COUNT
                    and MIN_SCRIPT_WORDS <= len(candidate.split()) <= 90
                    and all(8 <= len(item.split()) <= 19 for item in sentences)
                ):
                    package["script"] = candidate
                    break
                # Feed the best structured result into the next attempt instead
                # of asking the model to repair the same broken input twice.
                if len(sentences) == SCENE_COUNT:
                    repaired_script = candidate
        editorial = assess_editorial_package(
            topic, str(package.get("title") or topic), str(package.get("script") or ""), context
        )
    if not editorial["passed"]:
        weak = ", ".join(editorial.get("weaknesses") or []) or "scores below minimum"
        raise QueueError(
            "editorial interest/story gate rejected package "
            f"(overall={editorial['overall']}, hook={editorial['hook_strength']}, "
            f"topic={editorial['topic_interest']}, visual={editorial['visual_storytelling']}, "
            f"facts={editorial['factual_grounding']}): {weak}"
        )
    package["editorial_quality"] = editorial
    return package


def revised_pexels_queries(topic: str, script: str, current: list[str], note: str) -> list[str]:
    """Turn the owner's visual feedback into a fresh, auditable stock plan."""
    prompt = f"""Revise the stock-footage search plan for a factual BuiltWhys Short.
Topic: {topic}
Narration: {script}
Current searches: {json.dumps(current, ensure_ascii=False)}
Owner request (mandatory): {note}
Return JSON only as {{"pexels_queries":["six concrete English searches"]}}.
Each query must name a visible real-world subject or action. Use six distinct searches.
Do not return abstract concepts, explanations or camera instructions."""
    package = ollama_json(prompt, 0.25, 400)
    queries = [str(item).strip() for item in package.get("pexels_queries", []) if str(item).strip()]
    if len(queries) < 6:
        raise QueueError("local model did not implement the visual revision as six Pexels queries")
    return queries[:6]


def compile_revision_plan(mode: str, topic: str, script: str, note: str) -> dict[str, Any]:
    """Compile free-form owner feedback into an auditable production contract."""
    if not note.strip():
        return {
            "version": 1, "revision_type": mode, "raw_note": "",
            "required_changes": [], "must_show": [], "must_not_show": [],
            "preserve": [], "acceptance_tests": [],
        }
    prompt = f"""Convert the owner's revision request into a strict production task.
Topic: {topic}
Current narration: {script}
Revision type: {mode}
Owner request: {note}
Return JSON only:
{{"required_changes":["atomic instruction"],"must_show":["literal visible object/action"],
"must_not_show":["literal forbidden object/action"],"preserve":["elements to keep"],
"acceptance_tests":["objective test of the finished video"]}}
Do not soften, generalize or omit the owner's request. Do not add new factual claims."""
    try:
        payload = ollama_json(prompt, 0.05, 650)
    except Exception:
        payload = {}
    return {
        "version": 1,
        "revision_type": mode,
        "raw_note": note.strip(),
        "required_changes": [str(item).strip() for item in payload.get("required_changes", []) if str(item).strip()],
        "must_show": [str(item).strip() for item in payload.get("must_show", []) if str(item).strip()],
        "must_not_show": [str(item).strip() for item in payload.get("must_not_show", []) if str(item).strip()],
        "preserve": [str(item).strip() for item in payload.get("preserve", []) if str(item).strip()],
        "acceptance_tests": [str(item).strip() for item in payload.get("acceptance_tests", []) if str(item).strip()],
    }


def revision_render_config(mode: str, note: str, language: str) -> dict[str, Any]:
    """Map common owner voice/subtitle requests to safe renderer settings."""
    lowered = note.casefold()
    config: dict[str, Any] = {"source_note": note, "revision_type": mode}
    if mode == "voice":
        if any(word in lowered for word in ("hızlı", "hizli", "faster", "fast")):
            config["voice_rate"] = 1.15
        elif any(word in lowered for word in ("yavaş", "yavas", "slower", "slow")):
            config["voice_rate"] = 0.92
        if any(word in lowered for word in ("kadın", "kadin", "female", "woman")):
            config["voice_name"] = "tr-TR-EmelNeural" if language == "tr-TR" else "en-US-AvaMultilingualNeural"
        elif any(word in lowered for word in ("erkek", "male", "man voice")):
            config["voice_name"] = "tr-TR-AhmetNeural" if language == "tr-TR" else "en-US-AndrewMultilingualNeural"
        if any(word in lowered for word in ("yüksek", "yuksek", "louder", "loud")):
            config["voice_volume"] = 1.15
        elif any(word in lowered for word in ("düşük", "dusuk", "quieter", "quiet")):
            config["voice_volume"] = 0.88
    elif mode == "subtitles":
        if any(word in lowered for word in ("alta", "aşağı", "asagi", "lower", "bottom")):
            config["custom_position"] = 78.0
        elif any(word in lowered for word in ("yukarı", "yukari", "higher", "upper")):
            config["custom_position"] = 57.0
        if any(word in lowered for word in ("büyük", "buyuk", "larger", "bigger")):
            config["font_size"] = 66
        elif any(word in lowered for word in ("küçük", "kucuk", "smaller")):
            config["font_size"] = 50
    return config


def ollama_localization(source: dict[str, Any], language: str) -> dict[str, Any]:
    if language != "tr-TR":
        raise QueueError(f"unsupported localization language: {language}")
    prompt = f"""Localize this original BuiltWhys engineering Short for a native Turkish audience.
Do not add facts, numbers or claims that are absent from the source. Preserve the concrete mechanism and meaning,
but use natural Turkish phrasing rather than a literal sentence-by-sentence translation.
Return JSON only with: title, script, cover_text, caption, hashtags.
Rules: title <=70 characters; narration 70-110 Turkish words; strong curiosity hook in the first sentence;
exactly eight chronological sentences of similar spoken duration, each built around one literal visual scene;
cover_text <=32 characters; caption <=700 characters; hashtags is an array of exactly 5 Turkish/brand tags.
Source title: {source.get('title', '')}
Source script: {source.get('script', '')}
Source caption: {source.get('description', '')}
Source hashtags: {source.get('hashtags', '')}"""
    package = ollama_json(prompt, 0.2, 850)
    if len(str(package.get("script") or "").split()) < 60:
        raise QueueError("local model returned a Turkish narration that is too short")
    if not isinstance(package.get("hashtags"), list) or len(package["hashtags"]) < 3:
        raise QueueError("local model returned invalid Turkish hashtags")
    package["hashtags"] = normalized_hashtags(package.get("hashtags"))
    editorial = assess_editorial_package(
        str(source.get("topic") or source.get("title") or ""),
        str(package.get("title") or ""),
        str(package.get("script") or ""),
    )
    if not editorial["passed"]:
        raise QueueError("localized package failed the editorial interest/story gate")
    package["editorial_quality"] = editorial
    return package


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        ROOT / "resource" / "fonts" / "BeVietnamPro-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def diagram(path: Path, title: str, subtitle: str, variant: int) -> None:
    image = Image.new("RGB", (1080, 1920), "#0a0d12")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((90, 280, 990, 1500), 50, fill="#151b25", outline="#586577", width=5)
    if variant == 1:
        draw.line((250, 1000, 830, 700), fill="#f4f1e8", width=38)
        draw.polygon([(830, 700), (748, 700), (805, 778)], fill="#f4f1e8")
        draw.ellipse((180, 920, 330, 1070), outline="#62d59d", width=24)
        draw.ellipse((750, 620, 900, 770), outline="#ffbd59", width=24)
    else:
        for x in range(220, 880, 130):
            draw.rounded_rectangle((x, 620, x + 65, 1280), 30, fill="#d9dde5")
        draw.line((180, 1370, 900, 1370), fill="#62d59d", width=30)
    draw.text((90, 110), title.upper()[:34], font=font(54), fill="#ffffff")
    draw.text((90, 1580), subtitle, font=font(42), fill="#c3c9d2")
    draw.text((90, 1740), "BUILTWHYS · ORIGINAL DIAGRAM", font=font(28), fill="#6f7784")
    image.save(path, quality=94)


def build_pilot(job: dict, mode: str) -> Path:
    pilot = PILOTS / f"generated-{job['id']}"
    parent_dir = Path(job.get("pilot_dir") or "")
    if (job.get("parent_job_id") or job.get("source_job_id")) and parent_dir.is_dir() and not pilot.exists():
        shutil.copytree(parent_dir, pilot)
    pilot.mkdir(parents=True, exist_ok=True)
    query_plan = pilot / "pexels_queries.json"
    if not query_plan.is_file() and parent_dir.name in DEFAULT_PEXELS_QUERIES:
        query_plan.write_text(
            json.dumps(DEFAULT_PEXELS_QUERIES[parent_dir.name], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    reusable = all((pilot / name).is_file() for name in (
        "script.txt", "shot_plan.json", "pexels_queries.json", "manifest.json",
    ))
    revision_note = str(job.get("revision_note") or job.get("decision_note") or "").strip()
    revision_plan = compile_revision_plan(
        mode, str(job.get("topic") or ""), str(job.get("script") or ""), revision_note,
    )
    (pilot / "revision_plan.json").write_text(
        json.dumps(revision_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    render_config_path = pilot / "revision_render_config.json"
    if mode == "full":
        render_config_path.unlink(missing_ok=True)
    if mode != "full" and revision_note:
        (pilot / "revision_request.json").write_text(json.dumps({
            "job_id": job["id"], "type": mode, "note": revision_note,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if mode == "full" and reusable and str(job.get("script") or "").strip():
        # A worker restart during Pexels selection must resume the verified
        # editorial package instead of spending several CPU minutes rewriting
        # the same title, narration and scene contract from scratch.
        return pilot
    if mode == "localize" and job.get("source_job_id") and reusable:
        source = dict(job)
        source.update({
            "title": job.get("title", ""), "script": job.get("script", ""),
            "description": job.get("description", ""), "hashtags": job.get("hashtags", ""),
        })
        package = ollama_localization(source, str(job.get("language") or "tr-TR"))
        (pilot / "script.txt").write_text(str(package["script"]).strip() + "\n", encoding="utf-8")
        (pilot / "cover.txt").write_text(safe_cover(str(package.get("cover_text") or package["title"])), encoding="utf-8")
        (pilot / "shot_plan.json").write_text(json.dumps({
            "title": package["title"], "cover_text": package.get("cover_text"),
            "language": job.get("language", "tr-TR"), "localized_from": job["source_job_id"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        (pilot / "social_metadata.json").write_text(json.dumps({
            "language": job.get("language", "tr-TR"), "caption": package.get("caption", ""),
            "hashtags": package.get("hashtags", []),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for name in ("manifest.json", "manifest-v3.json"):
            path = pilot / name
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                data["job_id"] = job["id"]
                data["localized_from"] = job["source_job_id"]
                data["editorial_quality"] = package.get("editorial_quality", {})
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return pilot
    if mode == "branding" and reusable:
        # A branding-only revision fixes the watermark/opening title layout on
        # the already selected master. It must not rewrite the narration,
        # redownload footage or re-run subjective editorial generation gates.
        social = pilot / "social_metadata.json"
        if not social.is_file():
            social.write_text(json.dumps({
                "language": job.get("language", "en-US"),
                "caption": job.get("description", ""),
                "hashtags": str(job.get("hashtags", "")).split(),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return pilot
    if mode in {"visuals", "stock_only", "hook", "voice", "subtitles", "hybrid"} and reusable:
        # These revisions must preserve the approved editorial package. In
        # particular, a visuals-only request should never spend minutes asking
        # the local LLM to rewrite a script the owner chose to keep.
        social = pilot / "social_metadata.json"
        if not social.is_file():
            social.write_text(json.dumps({
                "language": job.get("language", "en-US"),
                "caption": job.get("description", ""),
                "hashtags": str(job.get("hashtags", "")).split(),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        editorial = assess_editorial_package(
            str(job.get("topic") or ""),
            str(job.get("title") or job.get("topic") or ""),
            str(job.get("script") or ""),
        )
        if not editorial["passed"]:
            raise QueueError(
                "existing narration failed the editorial interest/story gate; "
                "request a full revision so the script can be rebuilt"
            )
        for name in ("manifest.json", "manifest-v3.json"):
            path = pilot / name
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                data["job_id"] = job["id"]
                data["editorial_quality"] = editorial
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if mode in {"visuals", "hook", "hybrid"} and revision_note:
            current_queries = json.loads((pilot / "pexels_queries.json").read_text(encoding="utf-8"))
            fresh_queries = revised_pexels_queries(
                str(job["topic"]), str(job.get("script") or ""), current_queries, revision_note,
            )
            (pilot / "pexels_queries.json").write_text(
                json.dumps(fresh_queries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
        queries = json.loads((pilot / "pexels_queries.json").read_text(encoding="utf-8"))
        contract = compile_visual_contract(
            str(job["topic"]), str(job.get("script") or ""), queries, revision_note,
        )
        for index, item in enumerate(revision_plan.get("must_show", [])):
            scene_index = min(index, len(contract["scenes"]) - 1)
            contract["scenes"][scene_index]["required_visual"] += f"; {item}"
        contract["forbidden_visuals"] = list(dict.fromkeys([
            *contract.get("forbidden_visuals", []),
            *revision_plan.get("must_not_show", []),
        ]))
        (pilot / "visual_contract.json").write_text(
            json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        if mode in {"voice", "subtitles"} and revision_note:
            render_config_path.write_text(
                json.dumps(revision_render_config(
                    mode, revision_note, str(job.get("language") or "en-US")
                ), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        return pilot
    sources, context = wiki_context(job["topic"])
    package = ollama_package(
        job["topic"], context, job.get("script", ""), mode,
        str(job.get("language") or "en-US"),
        str(job.get("channel_key") or "builtwhys"),
        revision_note,
    )
    preserve_script = mode in {"visuals", "stock_only", "voice", "subtitles", "hybrid"} and str(job.get("script", "")).strip()
    script = str(job.get("script", "")).strip() if preserve_script else str(package["script"]).strip()
    if preserve_script:
        package["title"] = job.get("title") or package["title"]
    (pilot / "script.txt").write_text(script + "\n", encoding="utf-8")
    (pilot / "cover.txt").write_text(safe_cover(str(package.get("cover_text") or "BUILT DIFFERENT")), encoding="utf-8")
    (pilot / "pexels_queries.json").write_text(json.dumps(package["pexels_queries"][:6], ensure_ascii=False, indent=2), encoding="utf-8")
    contract = compile_visual_contract(
        str(job["topic"]), script, package["pexels_queries"][:6], revision_note,
    )
    for index, item in enumerate(revision_plan.get("must_show", [])):
        scene_index = min(index, len(contract["scenes"]) - 1)
        contract["scenes"][scene_index]["required_visual"] += f"; {item}"
    contract["forbidden_visuals"] = list(dict.fromkeys([
        *contract.get("forbidden_visuals", []),
        *revision_plan.get("must_not_show", []),
    ]))
    (pilot / "visual_contract.json").write_text(
        json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    (pilot / "shot_plan.json").write_text(json.dumps({
        "title": package["title"], "cover_text": package.get("cover_text"),
        "language": job.get("language", "en-US"),
        "editorial_quality": package.get("editorial_quality", {}),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (pilot / "social_metadata.json").write_text(json.dumps({
        "language": job.get("language", "en-US"), "caption": package.get("caption", ""),
        "hashtags": package.get("hashtags", []),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    assets = pilot / "assets"
    assets.mkdir(exist_ok=True)
    diagram(assets / "scene-01-hero.png", str(package["title"]), "HIDDEN DESIGN, VISIBLE REASON", 1)
    diagram(assets / "scene-02-mechanism.png", "MECHANISM", "HOW THE PART HANDLES THE LOAD", 1)
    diagram(assets / "scene-03-result.png", "RESULT", "WHY THE SHAPE WORKS", 2)
    manifest = {
        "job_id": job["id"], "ai_disclosure_required": False, "fact_sources": sources[:3],
        "editorial_quality": package.get("editorial_quality", {}),
        "assets": [
            {"type": "procedural_diagram", "source_url": f"local://{p.relative_to(ROOT).as_posix()}",
             "license": "Project-generated original diagram", "commercial_use": True}
            for p in sorted(assets.glob("scene-*.png"))
        ],
    }
    (pilot / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return pilot


def run(command: list[str], heartbeat=None) -> None:
    # Keep the child output so Control Center reports the actual failed scene
    # instead of the unhelpful "python3 exited 1". A temporary file avoids a
    # full PIPE blocking when ffmpeg or the visual gate emits a lot of output.
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as output:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            text=True,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        while process.poll() is None:
            if heartbeat:
                heartbeat()
            time.sleep(15)
        output.seek(0)
        child_output = output.read().strip()
    if process.returncode != 0:
        detail = child_output[-2400:] if child_output else "child process returned no diagnostic output"
        raise QueueError(
            f"command failed ({process.returncode}): {Path(command[0]).name}\n{detail}"
        )


def make_thumbnail(job_id: str, video_path: Path) -> Path:
    output = ROOT / "storage" / "thumbnails" / f"{job_id}.jpg"
    output.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "0.45", "-i", str(video_path),
         "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "3", "-y", str(output)])
    return output


def process_job(store: ControlCenterStore, job: dict) -> None:
    if str(job.get("channel_key") or "") == "visualwhys":
        pilot = PILOTS / f"visual-{job['id']}"
        script = visual_storyboard(str(job["topic"]))
        store.update_job(job["id"], {
            "pilot_dir": str(pilot), "title": str(job["topic"]), "script": script,
            "description": "A completely original, language-free visual engineering puzzle. Predict the result before the reveal.",
            "hashtags": "#VisualPuzzle #Engineering #Logic #Shorts #BuiltWhys",
            "language": "en-US", "platforms": "youtube,instagram,facebook",
        })
        current = store.queue.get_job(job["id"])
        if current["status"] == "draft":
            store.queue.start_render(job["id"])
        video, manifest, thumbnail = render_visual_puzzle(store.queue.get_job(job["id"]), pilot)
        store.queue.attach_render(job["id"], video, manifest)
        store.update_job(job["id"], {
            "thumbnail_path": str(thumbnail), "metadata_path": "",
            "decision_note": "", "quality_score": int(job.get("candidate_score") or 98),
        })
        report = store.refresh_policy(job["id"])
        quality = store.refresh_quality(job["id"])
        if report["status"] != "pass" or quality["status"] != "pass":
            reason = "visual puzzle quality gate failed: " + "; ".join(
                (report.get("blockers") or []) + (quality.get("blockers") or [])
            )
            store.connection.execute(
                "UPDATE jobs SET status='failed',is_reserve=0,decision_note=?,updated_at=? WHERE id=?",
                (reason[:2000], utc_now(), job["id"]),
            )
            store.connection.commit()
            store.event("error", "production_failed", reason, job["id"])
            return
        store.event("info", "render_ready", "Language-free visual puzzle is ready for review", job["id"])
        notify(f"Yeni görsel bulmaca incelemeye hazır: {job['topic']}", "info", job["id"])
        return
    action = job.get("review_action") or "full"
    parent = store.queue.get_job(job["parent_job_id"]) if job.get("parent_job_id") else None
    if action == "metadata" and parent:
        _, context = wiki_context(job["topic"])
        package = ollama_package(
            job["topic"], context, job.get("script", ""), "metadata",
            str(job.get("language") or "en-US"),
            str(job.get("channel_key") or "builtwhys"),
            str(job.get("revision_note") or job.get("decision_note") or ""),
        )
        store.connection.execute(
            """UPDATE jobs SET video_path=?,manifest_path=?,thumbnail_path=?,title=?,description=?,hashtags=?,
               status='pending_review',updated_at=? WHERE id=?""",
            (parent["video_path"], parent["manifest_path"], parent.get("thumbnail_path", ""),
             package["title"], package.get("caption", ""), " ".join(package.get("hashtags", [])), utc_now(), job["id"]),
        )
        store.connection.commit()
        return
    pilot = build_pilot(job, action)
    revision_plan_path = pilot / "revision_plan.json"
    store.update_job(job["id"], {
        "pilot_dir": str(pilot),
        "title": json.loads((pilot / "shot_plan.json").read_text(encoding="utf-8"))["title"],
        "script": (pilot / "script.txt").read_text(encoding="utf-8").strip(),
        "revision_plan": revision_plan_path.read_text(encoding="utf-8")
        if revision_plan_path.is_file() else "{}",
    })
    existing_manifest_path = pilot / "manifest-v3.json"
    existing_manifest = (
        json.loads(existing_manifest_path.read_text(encoding="utf-8"))
        if existing_manifest_path.is_file() else {}
    )
    # An explicit stock-only revision must also break an inherited hybrid
    # layout; otherwise a visuals revision silently reinstalled the old
    # procedural animation after downloading new footage.
    keep_hybrid_layout = action != "stock_only" and (
        action == "hybrid" or bool(existing_manifest.get("hybrid_template"))
    )
    needs_new_visuals = action in {"visuals", "stock_only", "hybrid", "hook", "full"} or not (pilot / "assets-v3").is_dir()
    if needs_new_visuals:
        pexels_command = [
            sys.executable, str(AUTOMATION / "generate_pexels_batch.py"),
            "--pilot", pilot.name,
            "--scene-count", str(SCENE_COUNT),
        ]
        # A normal full production may be resumed after a container restart.
        # Keep already downloaded clips whose visual assessment passed. Only an
        # explicit owner-requested visual revision should invalidate the pack.
        if action in {"visuals", "stock_only", "hybrid", "hook"}:
            pexels_command.append("--force")
        run(
            pexels_command,
            lambda: store.heartbeat(
                "producer-worker",
                detail=(
                    f"Stok sahneleri: "
                    f"{len(list((pilot / 'assets-v3').glob('scene-*-pexels.json')))}/6 hazır · "
                    f"sahne {min(6, len(list((pilot / 'assets-v3').glob('scene-*-pexels.json'))) + 1)} "
                    f"kontrol ediliyor · "
                    f"{job['topic']} · {job['id']}"
                ),
            ),
        )
        if keep_hybrid_layout:
            store.heartbeat(
                "producer-worker",
                detail=f"Mekanizma animasyonu hazırlanıyor · {job['topic']} · {job['id']}",
            )
            install_hybrid_mechanism(pilot, str(job["topic"]))
    run(
        [sys.executable, str(AUTOMATION / "render_job.py"), job["id"], "--pilot-dir", str(pilot), "--db", str(store.queue.db_path)],
        lambda: store.heartbeat(
            "producer-worker",
            detail=f"Video render ediliyor · {job['topic']} · {job['id']}",
        ),
    )
    rendered = store.queue.get_job(job["id"])
    thumb = make_thumbnail(job["id"], Path(rendered["video_path"]))
    metadata = json.loads((pilot / "social_metadata.json").read_text(encoding="utf-8"))
    metadata["hashtags"] = normalized_hashtags(metadata.get("hashtags"))
    (pilot / "social_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    store.update_job(job["id"], {
        "thumbnail_path": str(thumb), "metadata_path": str(pilot / "social_metadata.json"),
        "description": metadata.get("caption", ""), "hashtags": " ".join(metadata.get("hashtags", [])),
        "decision_note": "",
    })
    manifest_data = json.loads((pilot / "manifest-v3.json").read_text(encoding="utf-8"))
    visual_verification = manifest_data.get("visual_verification") or {}
    visual_contract = manifest_data.get("visual_contract") or {}
    required_text = " ".join(
        str(scene.get("required_visual") or "")
        for scene in visual_contract.get("scenes", [])
        if isinstance(scene, dict)
    ).casefold()
    forbidden_text = " ".join(
        str(item) for item in visual_contract.get("forbidden_visuals", [])
    ).casefold()
    revision_plan = json.loads(
        revision_plan_path.read_text(encoding="utf-8")
    ) if revision_plan_path.is_file() else {}
    missing_required = [
        str(item) for item in revision_plan.get("must_show", [])
        if str(item).casefold() not in required_text
    ]
    missing_exclusions = [
        str(item) for item in revision_plan.get("must_not_show", [])
        if str(item).casefold() not in forbidden_text
    ]
    contract_passed = not missing_required and not missing_exclusions
    revision_verification = {
        "status": "pass"
        if action == "branding"
        or (visual_verification.get("status") == "pass" and contract_passed)
        else "blocked",
        "visual_verification": visual_verification,
        "owner_note": str(job.get("revision_note") or ""),
        "acceptance_tests": revision_plan.get("acceptance_tests", []),
        "missing_required_visuals": missing_required,
        "missing_exclusions": missing_exclusions,
        "checked_at": utc_now(),
    }
    store.update_job(job["id"], {
        "revision_verification": json.dumps(revision_verification, ensure_ascii=False),
    })
    if revision_verification["status"] != "pass":
        raise QueueError("revision/visual verification failed after render")
    report = store.refresh_policy(job["id"])
    quality = store.refresh_quality(job["id"])
    if report["status"] != "pass":
        store.event("warning", "policy_gate", "Video requires revision before approval", job["id"],
                    score=report["score"], blockers=report["blockers"])
    if quality["status"] != "pass":
        store.event("warning", "quality_gate", "Video failed technical/editorial delivery checks", job["id"],
                    score=quality["score"], blockers=quality["blockers"])
    store.event("info", "render_ready", "Video is ready for Control Center review", job["id"])
    store.maintain_approved_reserve(str(job.get("channel_key") or "builtwhys"))
    notify(f"Yeni video incelemeye hazır: {rendered['title'] or rendered['topic']}", "info", job["id"])


def refill(store: ControlCenterStore) -> bool:
    catalog = load_catalog()
    needs = {
        key: channel_need(
            store, key,
            int(store.setting("pending_target", "30"))
            if key == "builtwhys" else int(config.get("reserve_target", 10)),
        )
        for key, config in catalog.items()
        if bool(config.get("active", False))
    }
    if not needs:
        return False
    now = int(time.time())
    eligible = [
        (key, need) for key, need in needs.items()
        if need > 0 and now - int(store.setting(f"candidate_last_attempt_{key}", "0")) >= 300
    ]
    if not eligible:
        return False
    channel_key, need = max(eligible, key=lambda item: item[1])
    store.set_setting(f"candidate_last_attempt_{channel_key}", str(now))
    store.heartbeat(
        "producer-worker",
        detail=f"Yeni konu adaylari araniyor · {channel_key} · hedefe {need} video kaldi",
    )
    queued = 0
    # Queue several small, freshly de-duplicated batches in one refill pass.
    # Previously the worker added at most three jobs and then waited 30 minutes,
    # which allowed a target of ten to remain stuck at six.
    for _ in range(max(4, min(10, need))):
        remaining = need - queued
        if remaining <= 0:
            break
        added = queue_best(store, channel_key, min(8, remaining))
        queued += added
        if not added:
            break
    if not queued:
        empty_streak = int(store.setting(f"candidate_empty_streak_{channel_key}", "0")) + 1
        store.set_setting(f"candidate_empty_streak_{channel_key}", str(empty_streak))
        store.event("warning", "candidate_batch_empty", f"No qualified Pexels-ready idea for {channel_key}")
        store.heartbeat(
            "producer-worker",
            "warning",
            f"Yeni konu havuzu genisletiliyor · {channel_key} · hedefe {need} video kaldi",
        )
    else:
        store.set_setting(f"candidate_empty_streak_{channel_key}", "0")
    return queued > 0


def queue_missing_localization(store: ControlCenterStore) -> bool:
    if store.setting("auto_localize_approved", "true").lower() != "true":
        return False
    languages = [item.strip() for item in store.setting("localization_languages", "tr-TR").split(",") if item.strip()]
    for language in languages:
        row = store.connection.execute(
            """SELECT j.id FROM jobs j WHERE j.language='en-US' AND j.status='approved'
               AND j.human_reviewed=1 AND j.policy_status='pass' AND j.quality_status='pass'
               AND NOT EXISTS (SELECT 1 FROM jobs localized
                               WHERE localized.story_id=j.story_id AND localized.language=?
                               AND localized.status NOT IN ('rejected','failed'))
               ORDER BY j.updated_at LIMIT 1""", (language,),
        ).fetchone()
        if row:
            store.create_localization(str(row["id"]), language)
            return True
    return False


def process_once(store: ControlCenterStore) -> bool:
    row = store.connection.execute(
        """SELECT * FROM jobs WHERE status='revision_requested' ORDER BY created_at LIMIT 1"""
    ).fetchone()
    if not row:
        # Completion always wins over inventory housekeeping. Generating topic
        # candidates can itself occupy the local model for several minutes; it
        # must never run while a renderable draft is waiting.
        draft_rows = store.connection.execute(
            "SELECT * FROM jobs WHERE status='draft' ORDER BY created_at LIMIT 100"
        ).fetchall()
        if draft_rows:
            # Prefer an interrupted job that already has verified scenes, so a
            # restart resumes near the finish line instead of starting over.
            def readiness(candidate) -> tuple[int, int, str]:
                data = dict(candidate)
                pilot_value = str(data.get("pilot_dir") or "")
                pilot = Path(pilot_value) if pilot_value else None
                completed = (
                    len(list((pilot / "assets-v3").glob("scene-*-pexels.json")))
                    if pilot and (pilot / "assets-v3").is_dir()
                    else 0
                )
                return (
                    -completed,
                    -int(data.get("performance_score") or 0),
                    -int(data.get("candidate_score") or 0),
                    str(data.get("created_at") or ""),
                )

            row = sorted(draft_rows, key=readiness)[0]
    if not row:
        if queue_missing_localization(store):
            return True
        if not refill(store):
            return False
        row = store.connection.execute(
            "SELECT * FROM jobs WHERE status='draft' ORDER BY performance_score DESC, candidate_score DESC, created_at LIMIT 1"
        ).fetchone()
        if not row:
            return True
    job = dict(row)
    store.heartbeat(
        "producer-worker",
        detail=f"İçerik planı hazırlanıyor · {job['topic']} · {job['id']}",
    )
    try:
        process_job(store, job)
    except Exception as exc:
        current = store.queue.get_job(job["id"])
        if current["status"] in {"draft", "revision_requested", "rendering"}:
            if current["status"] == "draft":
                store.connection.execute("UPDATE jobs SET status='failed',decision_note=?,updated_at=? WHERE id=?", (str(exc)[:2000], utc_now(), job["id"]))
                store.connection.commit()
            else:
                store.queue.mark_failed(job["id"], str(exc))
        store.event("error", "production_failed", str(exc), job["id"])
        notify(f"Video üretimi başarısız: {job['topic']}\n{exc}", "error", job["id"])
        raise
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=20)
    args = parser.parse_args()
    validate_contract()
    # A verified six-scene video can legitimately need more than 25 minutes on
    # an 8-vCPU CPU-only host. Per-inference limits still recover a stuck model;
    # this outer deadline protects the whole job without killing healthy work.
    deadline_seconds = max(900, int(os.environ.get("PRODUCER_JOB_DEADLINE_SECONDS", "2700")))

    # A container restart terminates the local render waiter, while the job can
    # remain marked "rendering" forever. At process startup there is no render
    # owned by this worker yet, so incomplete render records are safe to resume.
    startup_store = ControlCenterStore(args.db)
    try:
        orphaned = startup_store.connection.execute(
            """SELECT id FROM jobs
               WHERE status='rendering' AND COALESCE(video_path,'')=''"""
        ).fetchall()
        if orphaned:
            startup_store.connection.execute(
                """UPDATE jobs SET status='draft',decision_note='',updated_at=?
                   WHERE status='rendering' AND COALESCE(video_path,'')=''""",
                (utc_now(),),
            )
            startup_store.connection.commit()
            startup_store.event(
                "warning",
                "orphaned_renders_requeued",
                f"{len(orphaned)} interrupted render(s) recovered at worker startup",
            )
    finally:
        startup_store.close()

    def deadline_exceeded(_signum, _frame):
        raise TimeoutError(
            f"production attempt exceeded {deadline_seconds // 60} minutes and was recovered automatically"
        )

    supports_deadline = hasattr(signal, "SIGALRM")
    if supports_deadline:
        signal.signal(signal.SIGALRM, deadline_exceeded)
    while True:
        store = ControlCenterStore(args.db)
        try:
            if supports_deadline:
                signal.alarm(deadline_seconds)
            processed = process_once(store)
        except Exception as exc:
            store.heartbeat("producer-worker", "error", str(exc))
            processed = False
            if args.once:
                return 2
        finally:
            if supports_deadline:
                signal.alarm(0)
            store.close()
        if args.once:
            return 0
        if not processed:
            time.sleep(max(5, args.poll_seconds))


if __name__ == "__main__":
    raise SystemExit(main())
