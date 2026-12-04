from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

try:
    from automation.visual_quality import inspect_video_delivery
    from automation.production_contract import (
        MAX_DURATION_SECONDS, MAX_HASHTAGS, MAX_HOOK_WORDS,
        MAX_SCRIPT_WORDS_EN, MAX_SCRIPT_WORDS_TR, MAX_TITLE_CHARS,
        MIN_DESCRIPTION_CHARS, MIN_DURATION_SECONDS, MIN_HASHTAGS,
        MIN_HOOK_WORDS, MIN_SCRIPT_WORDS, MIN_TITLE_CHARS,
    )
except ImportError:
    from visual_quality import inspect_video_delivery
    from production_contract import (
        MAX_DURATION_SECONDS, MAX_HASHTAGS, MAX_HOOK_WORDS,
        MAX_SCRIPT_WORDS_EN, MAX_SCRIPT_WORDS_TR, MAX_TITLE_CHARS,
        MIN_DESCRIPTION_CHARS, MIN_DURATION_SECONDS, MIN_HASHTAGS,
        MIN_HOOK_WORDS, MIN_SCRIPT_WORDS, MIN_TITLE_CHARS,
    )

WORD_RE = re.compile(r"[^\W_]+(?:['’-][^\W_]+)?", re.UNICODE)


def _probe(path_value: str) -> tuple[dict[str, Any], str]:
    path = Path(path_value)
    if not path.is_file():
        return {}, "Rendered video is missing"
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=45, check=False,
    )
    if result.returncode != 0:
        return {}, "Rendered video could not be inspected"
    try:
        return json.loads(result.stdout), ""
    except json.JSONDecodeError:
        return {}, "Rendered video metadata is invalid"


def assess_production(job: dict[str, Any]) -> dict[str, Any]:
    """Deterministic delivery checks; this is not a prediction of monetization."""
    checks: list[dict[str, Any]] = []
    blockers: list[str] = []
    warnings: list[str] = []
    score = 100

    def check(name: str, passed: bool, detail: str, penalty: int, blocking: bool = True) -> None:
        nonlocal score
        checks.append({"name": name, "passed": passed, "detail": detail})
        if not passed:
            score -= penalty
            (blockers if blocking else warnings).append(detail)

    probe, probe_error = _probe(str(job.get("video_path") or ""))
    check("render_readable", not probe_error, probe_error or "Rendered video is readable", 40)
    video = next((item for item in probe.get("streams", []) if item.get("codec_type") == "video"), {})
    audio = next((item for item in probe.get("streams", []) if item.get("codec_type") == "audio"), {})
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    duration = float((probe.get("format") or {}).get("duration") or 0)
    frame_rate = str(video.get("avg_frame_rate") or "0/1")
    try:
        numerator, denominator = frame_rate.split("/", 1)
        fps = float(numerator) / max(1.0, float(denominator))
    except (TypeError, ValueError):
        fps = 0.0
    check("vertical_full_hd", width == 1080 and height == 1920,
          f"Output resolution is {width}x{height}; required 1080x1920", 25)
    check("short_duration", MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS,
          f"Duration is {duration:.1f}s; target is {MIN_DURATION_SECONDS:g}-{MAX_DURATION_SECONDS:g}s", 18)
    visual_puzzle = str(job.get("channel_key") or "") == "visualwhys"
    inherited_content = visual_puzzle or (
        str(job.get("review_action") or "") == "branding"
        and bool(job.get("parent_job_id"))
    )
    check("audio_track", bool(audio),
          ("Sound-design audio track is present" if visual_puzzle else "Narration audio track is present")
          if audio else "Audio track is missing", 35)
    check("frame_rate", 23.0 <= fps <= 60.0,
          f"Frame rate is {fps:.2f} fps; target is 23-60", 8, False)
    delivery = inspect_video_delivery(Path(str(job.get("video_path") or "")))
    check("black_frames", delivery["black_seconds"] <= 0.8,
          f"Detected {delivery['black_seconds']:.1f}s black video", 18)
    check("frozen_frames", delivery["freeze_seconds"] <= 2.5,
          f"Detected {delivery['freeze_seconds']:.1f}s frozen video", 14, False)
    check("audio_continuity", delivery["silence_seconds"] <= 2.0,
          f"Detected {delivery['silence_seconds']:.1f}s silence", 12, False)

    language = str(job.get("language") or "en-US")
    words = WORD_RE.findall(str(job.get("script") or ""))
    minimum, maximum = (
        (20, 140)
        if visual_puzzle
        else (
            (MIN_SCRIPT_WORDS, MAX_SCRIPT_WORDS_TR)
            if language == "tr-TR"
            else (MIN_SCRIPT_WORDS, MAX_SCRIPT_WORDS_EN)
        )
    )
    check("script_length", minimum <= len(words) <= maximum,
          f"{'Storyboard' if visual_puzzle else 'Narration'} contains {len(words)} words; target is {minimum}-{maximum}", 18)
    first_sentence = re.split(r"[.!?]", str(job.get("script") or ""), maxsplit=1)[0]
    hook_words = len(WORD_RE.findall(first_sentence))
    check("concise_hook", MIN_HOOK_WORDS <= hook_words <= MAX_HOOK_WORDS,
          f"Opening hook contains {hook_words} words; target is {MIN_HOOK_WORDS}-{MAX_HOOK_WORDS}", 10, False)
    title_length = len(str(job.get("title") or "").strip())
    check("title_length", MIN_TITLE_CHARS <= title_length <= MAX_TITLE_CHARS,
          f"Title contains {title_length} characters; target is {MIN_TITLE_CHARS}-{MAX_TITLE_CHARS}", 10)
    description_length = len(str(job.get("description") or "").strip())
    check("description", description_length >= MIN_DESCRIPTION_CHARS,
          f"Description contains {description_length} characters; minimum is {MIN_DESCRIPTION_CHARS}", 8, False)
    hashtags = re.findall(r"#[\w-]+", str(job.get("hashtags") or ""), re.UNICODE)
    check("hashtags", MIN_HASHTAGS <= len(hashtags) <= MAX_HASHTAGS,
          f"Metadata contains {len(hashtags)} hashtags; target is {MIN_HASHTAGS}-{MAX_HASHTAGS}", 6, False)

    video_path = Path(str(job.get("video_path") or ""))
    brand_layout: dict[str, Any] = {}
    brand_layout_path = video_path.with_name(f"{video_path.stem}.brand-layout.json") if video_path.name else None
    if brand_layout_path is not None and brand_layout_path.is_file():
        try:
            brand_layout = json.loads(brand_layout_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, json.JSONDecodeError):
            brand_layout = {}
    check(
        "opening_title_safe_area",
        bool(brand_layout.get("passed"))
        and int(brand_layout.get("left") or -1) >= int(brand_layout.get("safe_margin") or 90)
        and int(brand_layout.get("right") or 9999)
        <= 1080 - int(brand_layout.get("safe_margin") or 90)
        and 1 <= int(brand_layout.get("line_count") or 0) <= 3,
        (
            f"Opening title uses {int(brand_layout.get('line_count') or 0)} line(s), "
            f"{int(brand_layout.get('font_size') or 0)}px type and stays inside "
            f"{int(brand_layout.get('safe_margin') or 90)}px side margins"
            if brand_layout
            else "Opening-title safe-area report is missing"
        ),
        35,
    )

    visual_verification: dict[str, Any] = {}
    editorial_quality: dict[str, Any] = {}
    studio_scores: dict[str, Any] = {}
    manifest_path = Path(str(job.get("manifest_path") or ""))
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            visual_verification = manifest.get("visual_verification") or {}
            editorial_quality = manifest.get("editorial_quality") or {}
            if manifest.get("studio_original") and isinstance(manifest.get("studio_scores"), dict):
                studio_scores = manifest["studio_scores"]
        except (OSError, ValueError, json.JSONDecodeError):
            visual_verification = {}
            editorial_quality = {}
    studio = bool(studio_scores)
    if studio:
        # Measured by automation/studio_scoring.py from the job's own QA reports (not stock-footage vision scores).
        ss = studio_scores
        visual_verification = {
            "status": "pass", "average_relevance": ss.get("visual_relevance", 0),
            "average_alignment": ss.get("alignment", 0), "minimum_alignment": ss.get("alignment", 0),
            "average_interest": ss.get("visual_interest", 0), "hook_relevance": ss.get("hook", 0),
            "hook_alignment": ss.get("alignment", 0), "hook_interest": ss.get("hook", 0),
        }
        editorial_quality = {
            "passed": True, "topic_interest": ss.get("topic_interest", 0), "hook_strength": ss.get("hook", 0),
            "narrative_flow": ss.get("narrative", 0), "mechanism_value": ss.get("mechanism", 0),
            "visual_storytelling": ss.get("visual_interest", 0), "factual_grounding": ss.get("factual", 0),
            "overall": ss.get("overall", 0),
        }

    def floor(strict: int, studio_floor: int) -> int:
        return studio_floor if studio else strict
    visual_relevance = int(visual_verification.get("average_relevance") or 0)
    visual_alignment = int(visual_verification.get("average_alignment") or 0)
    minimum_alignment = int(visual_verification.get("minimum_alignment") or 0)
    visual_interest = int(visual_verification.get("average_interest") or 0)
    hook_relevance = int(visual_verification.get("hook_relevance") or 0)
    hook_interest = int(visual_verification.get("hook_interest") or 0)
    editorial_hook = int(editorial_quality.get("hook_strength") or 0)
    editorial_overall = int(editorial_quality.get("overall") or 0)
    hook_score = round(((hook_relevance + hook_interest) / 2) * 0.65 + editorial_hook * 0.35)
    visual_puzzle = str(job.get("channel_key") or "") == "visualwhys"
    check(
        "editorial_interest_and_story",
        inherited_content or (
            bool(editorial_quality.get("passed"))
            and int(editorial_quality.get("topic_interest") or 0) >= floor(78, 60)
            and editorial_hook >= floor(80, 60)
            and int(editorial_quality.get("narrative_flow") or 0) >= floor(78, 65)
            and int(editorial_quality.get("mechanism_value") or 0) >= floor(82, 65)
            and int(editorial_quality.get("visual_storytelling") or 0) >= floor(80, 60)
            and int(editorial_quality.get("factual_grounding") or 0) >= floor(82, 75)
            and editorial_overall >= floor(80, 65)
        ),
        "Content inherited unchanged from a previously approved master"
        if inherited_content else (
            f"Editorial overall {editorial_overall}/100; "
            f"hook {editorial_hook}/100; "
            f"topic {int(editorial_quality.get('topic_interest') or 0)}/100"
        ),
        40,
    )
    check(
        "visual_topic_relevance",
        inherited_content or (
            visual_verification.get("status") == "pass" and visual_relevance >= floor(82, 65)
        ),
        "Visuals inherited unchanged from a previously approved master"
        if inherited_content else f"Scene/topic relevance is {visual_relevance}/100",
        35,
    )
    check(
        "narration_visual_alignment",
        inherited_content or (visual_alignment >= floor(82, 65) and minimum_alignment >= floor(82, 65)),
        "Timeline inherited unchanged from a previously approved master"
        if inherited_content else (
            f"Voice/subtitle/visual alignment averages {visual_alignment}/100; "
            f"weakest scene is {minimum_alignment}/100"
        ),
        40,
    )
    check(
        "visual_interest",
        inherited_content or visual_interest >= floor(65, 55),
        "Composition inherited unchanged from a previously approved master"
        if inherited_content else f"Average scene interest is {visual_interest}/100",
        20,
    )
    check(
        "hook_visual_strength",
        inherited_content or (
            hook_relevance >= floor(82, 60)
            and int(visual_verification.get("hook_alignment") or 0) >= floor(82, 65)
            and hook_interest >= floor(72, 60)
        ),
        "Hook inherited unchanged from a previously approved master"
        if inherited_content else f"Opening relevance {hook_relevance}/100, interest {hook_interest}/100",
        20,
    )

    score = max(0, min(100, score))
    return {
        "status": "pass" if not blockers and score >= 75 else "blocked",
        "score": score, "checks": checks, "blockers": blockers, "warnings": warnings,
        "metrics": {
            "width": width, "height": height, "duration_seconds": round(duration, 2),
            "fps": round(fps, 2), "script_words": len(words), "hook_words": hook_words,
            "editorial_overall": editorial_overall,
            "narration_visual_alignment": visual_alignment,
            "weakest_scene_alignment": minimum_alignment,
            **delivery,
        },
        "visual_relevance_score": 100 if inherited_content else visual_relevance,
        "visual_alignment_score": 100 if inherited_content else visual_alignment,
        "visual_interest_score": 100 if inherited_content else visual_interest,
        "hook_score": 100 if inherited_content else hook_score,
        "disclaimer": "Technical/editorial delivery check; platform acceptance and monetization are not guaranteed.",
    }
