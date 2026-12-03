from __future__ import annotations

import json

# Authoritative rules for every normal BuiltWhys narration video.
SCENE_COUNT = 6
CLIP_DURATION_SECONDS = 6
MIN_DURATION_SECONDS = 18.0
MAX_DURATION_SECONDS = 60.0
MIN_SCRIPT_WORDS = 45
MAX_SCRIPT_WORDS_EN = 110
MAX_SCRIPT_WORDS_TR = 110
MIN_MEANINGFUL_WORDS = 35
MIN_HOOK_WORDS = 4
MAX_HOOK_WORDS = 24
MIN_TITLE_CHARS = 15
MAX_TITLE_CHARS = 72
MIN_DESCRIPTION_CHARS = 80
MIN_HASHTAGS = 3
MAX_HASHTAGS = 8


def validate_contract() -> dict[str, object]:
    errors: list[str] = []
    if SCENE_COUNT < 1 or CLIP_DURATION_SECONDS <= 0:
        errors.append("scene timeline values must be positive")
    if MIN_DURATION_SECONDS <= 0 or MIN_DURATION_SECONDS >= MAX_DURATION_SECONDS:
        errors.append("video duration range is invalid")
    if SCENE_COUNT * CLIP_DURATION_SECONDS < MIN_DURATION_SECONDS:
        errors.append("scene timeline cannot cover the minimum video duration")
    if MIN_MEANINGFUL_WORDS > MIN_SCRIPT_WORDS:
        errors.append("meaningful-word minimum exceeds total script-word minimum")
    if MIN_SCRIPT_WORDS >= min(MAX_SCRIPT_WORDS_EN, MAX_SCRIPT_WORDS_TR):
        errors.append("script word range is invalid")
    if MIN_HOOK_WORDS >= MAX_HOOK_WORDS:
        errors.append("hook word range is invalid")
    if MIN_TITLE_CHARS >= MAX_TITLE_CHARS:
        errors.append("title length range is invalid")
    if MIN_HASHTAGS > MAX_HASHTAGS:
        errors.append("hashtag range is invalid")
    if errors:
        raise RuntimeError("invalid production contract: " + "; ".join(errors))
    return {
        "status": "pass",
        "scene_count": SCENE_COUNT,
        "timeline_capacity_seconds": SCENE_COUNT * CLIP_DURATION_SECONDS,
        "duration_seconds": [MIN_DURATION_SECONDS, MAX_DURATION_SECONDS],
        "script_words_en": [MIN_SCRIPT_WORDS, MAX_SCRIPT_WORDS_EN],
        "script_words_tr": [MIN_SCRIPT_WORDS, MAX_SCRIPT_WORDS_TR],
    }


if __name__ == "__main__":
    print(json.dumps(validate_contract(), ensure_ascii=False))
