from __future__ import annotations

import base64
import json
import math
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import requests
from PIL import Image


VISION_MODEL = os.environ.get("OLLAMA_VISION_MODEL", "qwen2.5vl:3b")
OLLAMA_BASE = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434/v1").rstrip("/")
OLLAMA_API = OLLAMA_BASE[:-3] if OLLAMA_BASE.endswith("/v1") else OLLAMA_BASE
VISION_TIMEOUT_SECONDS = max(90, int(os.environ.get("VISION_TIMEOUT_SECONDS", "210")))
VISION_CONTEXT_TOKENS = max(1536, int(os.environ.get("VISION_CONTEXT_TOKENS", "2048")))
OLLAMA_NUM_THREAD = max(1, int(os.environ.get("OLLAMA_NUM_THREAD", str(os.cpu_count() or 4))))


def _json_content(value: str) -> dict[str, Any]:
    value = value.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(value)


def _vision_json(prompt: str, images: list[str], num_predict: int) -> dict[str, Any]:
    """Retry malformed local-model responses; never treat infrastructure as a visual rejection."""
    last_error: Exception | None = None
    for attempt in range(2):
        request_prompt = prompt
        if attempt:
            request_prompt += (
                "\nYour previous response was incomplete or invalid. "
                "Return one compact, complete JSON object only."
            )
        try:
            response = requests.post(
                f"{OLLAMA_API}/api/chat",
                json={
                    "model": VISION_MODEL,
                    "messages": [{
                        "role": "user",
                        "content": request_prompt,
                        "images": images,
                    }],
                    "format": "json",
                    "stream": False,
                    "think": False,
                    "options": {
                        "temperature": 0.0,
                        "num_predict": num_predict,
                        "num_ctx": VISION_CONTEXT_TOKENS,
                        "num_thread": OLLAMA_NUM_THREAD,
                    },
                },
                timeout=VISION_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = _json_content(str(response.json()["message"]["content"]))
            if payload:
                return payload
            last_error = ValueError("empty vision payload")
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError) as exc:
            last_error = exc
    raise ValueError(f"local vision model returned invalid JSON twice: {last_error}")


def _subject_fallback(topic: str) -> str:
    value = re.sub(r"^(why|how)\s+", "", topic, flags=re.IGNORECASE)
    value = re.split(
        r"\b(?:have|has|use|uses|contain|contains|cannot|need|needs|are|is|lock|locks)\b",
        value,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return value.strip(" ?.,") or topic.strip()


def _narration_segments(script: str, count: int = 6) -> list[str]:
    """Split the spoken timeline into stable, ordered visual beats."""
    sentences = [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+", script.strip())
        if item.strip()
    ]
    if len(sentences) == count:
        return sentences
    words = script.split()
    if len(words) < count:
        return [script.strip()] * count
    boundaries = [0]
    for index in range(1, count):
        ideal = round(len(words) * index / count)
        candidates = [
            position
            for position in range(max(boundaries[-1] + 1, ideal - 3), min(len(words), ideal + 4))
            if re.search(r"[.!?][\"')\]]?$", words[position - 1])
        ]
        boundary = min(candidates, key=lambda value: abs(value - ideal)) if candidates else ideal
        boundaries.append(max(boundaries[-1] + 1, boundary))
    boundaries.append(len(words))
    return [
        " ".join(words[boundaries[index]:boundaries[index + 1]]).strip()
        for index in range(count)
    ]


def compile_visual_contract(
    topic: str,
    script: str,
    queries: list[str],
    revision_note: str = "",
) -> dict[str, Any]:
    """Turn the editorial package into a strict, machine-verifiable visual contract."""
    narration_segments = _narration_segments(script)
    prompt = f"""/no_think
Create a strict visual contract for a factual vertical video.
Topic: {topic}
Narration: {script}
Exact chronological narration beats: {json.dumps(narration_segments, ensure_ascii=False)}
Current stock searches: {json.dumps(queries, ensure_ascii=False)}
Owner revision request (mandatory when present): {revision_note or "none"}

Return JSON only with:
{{
  "primary_subject":"one concrete object that must be visibly identifiable",
  "visible_feature":"the exact physical detail being explained",
  "forbidden_visuals":["specific objects/scenes that would be misleading"],
  "hook_requirement":"what must be clearly visible in the first 3 seconds",
  "scenes":[
    {{"query":"specific English Pexels search","required_visual":"visible subject/action",
      "purpose":"hook|context|mechanism|result","narration_segment":"matching supplied beat"}}
  ]
}}
Rules:
- exactly six scenes;
- scene N must literally illustrate chronological narration beat N;
- every concrete object or action spoken in a beat must be visible in that scene;
- the primary subject must remain visible or unmistakably relevant in every stock scene;
- scene 1 must show the exact subject and feature, not a metaphor, packaging, foam, flowers or a generic object;
- queries must prioritize literal nouns and actions from their narration beat;
- translate the owner's exclusions and required visuals literally;
- queries must describe visible real-world footage, never abstract concepts."""
    contract: dict[str, Any] = {}
    if os.environ.get("MODEL_VISUAL_CONTRACT", "false").lower() in {
        "1", "true", "yes", "on",
    }:
        try:
            request_payload = {
                "model": os.environ.get("OLLAMA_MODEL", "qwen3:1.7b"),
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 480,
                    "num_ctx": 4096,
                    "num_thread": OLLAMA_NUM_THREAD,
                },
            }
            if os.environ.get("OLLAMA_USE_JSON_GRAMMAR", "false").lower() in {
                "1", "true", "yes", "on",
            }:
                request_payload["format"] = "json"
            response = requests.post(
                f"{OLLAMA_API}/api/chat",
                json=request_payload,
                timeout=600,
            )
            response.raise_for_status()
            contract = _json_content(str(response.json()["message"]["content"]))
        except (requests.RequestException, KeyError, ValueError, json.JSONDecodeError):
            contract = {}

    subject = str(contract.get("primary_subject") or _subject_fallback(topic)).strip()
    feature = str(contract.get("visible_feature") or topic).strip()
    forbidden = [
        str(item).strip()
        for item in contract.get("forbidden_visuals", [])
        if str(item).strip()
    ]
    subject_lower = f"{topic} {subject}".casefold()
    # Container substitutions are a frequent stock-search false positive:
    # liquid in a glass is not evidence of a bottle's geometry.
    if "bottle" in subject_lower or "şişe" in subject_lower:
        forbidden.extend([
            "a drinking glass, tumbler or cup when the required bottle is not visibly present",
            "a beverage can when the required bottle is not visibly present",
            "a cosmetic, lotion, perfume or medicine bottle",
        ])
    forbidden = list(dict.fromkeys(forbidden))
    scenes = [item for item in contract.get("scenes", []) if isinstance(item, dict)]
    normalized_scenes: list[dict[str, str]] = []
    purposes = ("hook", "context", "mechanism", "mechanism", "result", "result")
    fallback_queries = [
        *queries,
        f"{subject} close up detail",
        f"{subject} real world use",
    ]
    for index in range(6):
        source = scenes[index] if index < len(scenes) else {}
        query = str(
            source.get("query")
            or (fallback_queries[index] if index < len(fallback_queries) else subject)
        ).strip()
        required = str(source.get("required_visual") or f"{subject}; {feature}").strip()
        subject_terms = {
            term for term in re.findall(r"[a-z0-9]+", subject.casefold()) if len(term) >= 4
        }
        query_terms = set(re.findall(r"[a-z0-9]+", query.casefold()))
        if subject_terms and not subject_terms.intersection(query_terms):
            query = f"{subject} {query}".strip()
        if subject.casefold() not in required.casefold():
            required = f"{subject} must be visibly identifiable; {required}"
        normalized_scenes.append({
            "query": query,
            "required_visual": required,
            "purpose": str(source.get("purpose") or purposes[index]).strip(),
            "narration_segment": narration_segments[index],
        })
    if (
        ("bottle" in subject_lower or "şişe" in subject_lower)
        and any(term in f"{topic} {feature}".casefold() for term in ("feet", "bottom", "base", "petaloid"))
    ):
        # Pexels' broad "soda bottle bottom" search ranks pouring/drinking
        # footage first. This literal query surfaces the one object-level
        # result that actually shows people inspecting a plastic bottle base.
        normalized_scenes[0] = {
            "query": "bottom of a plastic bottle close up",
            "required_visual": "the underside/base of a real plastic bottle clearly visible",
            "purpose": "hook",
            "narration_segment": narration_segments[0],
        }
    return {
        "version": 1,
        "topic": topic,
        "primary_subject": subject,
        "visible_feature": feature,
        "forbidden_visuals": forbidden,
        "hook_requirement": str(
            contract.get("hook_requirement") or f"A clear close view of {subject} showing {feature}"
        ).strip(),
        "owner_revision_note": revision_note.strip(),
        "scenes": normalized_scenes,
    }


def _download_image(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "BuiltWhys/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        destination.write_bytes(response.read())
    # Pexels thumbnails can be several megapixels. A 512px inspection copy is
    # sufficient to identify the object and composition while keeping the
    # local vision model fast enough for a continuously running CPU server.
    with Image.open(destination) as source:
        frame = source.convert("RGB")
        frame.thumbnail((384, 384), Image.Resampling.LANCZOS)
        frame.save(destination, format="JPEG", quality=88, optimize=True)

def candidate_metadata_matches(candidate: dict[str, Any], contract: dict[str, Any]) -> bool:
    """Reject obvious Pexels title/slug mismatches before an unreliable vision inference."""
    subject = f"{contract.get('topic', '')} {contract.get('primary_subject', '')}".casefold()
    source = urllib.parse.unquote(str(candidate.get("url") or "")).replace("-", " ").casefold()
    primary_subject = str(contract.get("primary_subject") or "").casefold()
    ignored = {
        "close", "detail", "design", "feature", "object", "some", "their",
        "this", "with", "have", "uses", "contains",
    }
    subject_terms = {
        term[:-1] if len(term) > 4 and term.endswith("s") else term
        for term in re.findall(r"[a-z0-9]+", primary_subject)
        if len(term) >= 4 and term not in ignored
    }
    source_terms = {
        term[:-1] if len(term) > 4 and term.endswith("s") else term
        for term in re.findall(r"[a-z0-9]+", source)
    }
    required_matches = max(1, math.ceil(len(subject_terms) * 0.6))
    if subject_terms and len(subject_terms.intersection(source_terms)) < required_matches:
        return False
    if "bottle" in subject or "şişe" in subject:
        if "bottle" not in source:
            return False
        if any(term in source for term in (
            "beer bottle", "wine bottle", "perfume bottle", "cosmetic bottle",
            "medicine bottle", "glass bottle", "bottle and glass",
        )):
            return False
        if any(term in subject for term in ("plastic", "pet ", "soda", "carbonated")):
            if not any(term in source for term in (
                "plastic bottle", "pet bottle", "soda bottle", "soft drink bottle",
                "carbonated drink bottle", "bottle of soda", "bottles of soda",
            )):
                return False
    return True


def assess_candidate_thumbnails(
    candidates: list[dict[str, Any]],
    contract: dict[str, Any],
    scene: dict[str, str],
    scene_index: int,
) -> list[dict[str, Any]]:
    """Use a local vision model to reject objectively unrelated Pexels results."""
    if not candidates:
        return []
    with tempfile.TemporaryDirectory(prefix="builtwhys-vision-") as directory:
        images: list[str] = []
        valid: list[dict[str, Any]] = []
        # Four compact thumbnails are enough to choose a literal stock image.
        # Sending six provider-original images made a single CPU inference take
        # several minutes and could exhaust the 8 GB server.
        for index, candidate in enumerate(candidates[:4]):
            if not candidate_metadata_matches(candidate, contract):
                continue
            image_url = str(candidate.get("image") or "")
            if not image_url:
                continue
            path = Path(directory) / f"{index}.jpg"
            try:
                _download_image(image_url, path)
                with Image.open(path) as source:
                    prepared = source.convert("RGB")
                    prepared.thumbnail((320, 320), Image.Resampling.LANCZOS)
                    prepared.save(path, format="JPEG", quality=82, optimize=True)
            except (OSError, urllib.error.URLError):
                continue
            images.append(base64.b64encode(path.read_bytes()).decode("ascii"))
            valid.append(candidate)
        if not valid:
            return []
        prompt = f"""You are the visual quality gate for an educational Short.
Topic: {contract['topic']}
Primary subject that must be unmistakably visible: {contract['primary_subject']}
Exact feature being explained: {contract['visible_feature']}
This scene must show: {scene['required_visual']}
Scene purpose: {scene['purpose']}
Narration spoken while this image is on screen: {scene.get('narration_segment', '')}
Forbidden or misleading visuals: {json.dumps(contract.get('forbidden_visuals', []), ensure_ascii=False)}
{"The first image must be suitable as a curiosity hook and clearly show the exact object/feature." if scene_index == 1 else ""}

Evaluate the attached images in their exact order. Return JSON only:
{{"evaluations":[{{"index":0,"subject_visible":true,"primary_subject_exact_match":true,
"required_feature_visible":true,"narration_visual_match":true,
"substitute_object_visible":false,"forbidden_visible":false,
"relevance":0,"alignment":0,"interest":0,"description":"literal visible content","reason":"short reason"}}]}}
Use relevance 0-100 for factual subject/feature match, alignment 0-100 for literal agreement
with the narration spoken during this scene, and interest 0-100 for clarity, composition and hook strength.
The primary_subject_exact_match field is false when the image merely shows a related material,
liquid, glass, cup, can, packaging or another container instead of the required physical object.
The required_feature_visible field is true only when this scene's required feature/action can
actually be pointed to in the image. Never infer a bottle from a glass of soda or from foam.
The narration_visual_match field is false if any concrete object/action emphasized by the spoken
beat is missing or replaced. For example, narration about a car requires a clearly visible car or
the exact named car part, not generic traffic, a person, or an unrelated machine.
Do not infer an object that is not visibly identifiable."""
        try:
            payload = _vision_json(prompt, images, 480)
            evaluations = payload.get("evaluations", [])
        except ValueError:
            return []

    ranked: list[dict[str, Any]] = []
    for item in evaluations:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("index"))
            candidate = valid[index]
        except (TypeError, ValueError, IndexError):
            continue
        relevance = max(0, min(100, int(item.get("relevance") or 0)))
        alignment = max(0, min(100, int(item.get("alignment") or 0)))
        interest = max(0, min(100, int(item.get("interest") or 0)))
        description = str(item.get("description") or "").strip()
        reason = str(item.get("reason") or "").strip()
        schema_echo = (
            description.casefold() in {"literal visible content", "description"}
            and reason.casefold() in {"short reason", "reason"}
        )
        passed = (
            not schema_echo
            and
            bool(item.get("subject_visible"))
            and bool(item.get("primary_subject_exact_match"))
            and bool(item.get("required_feature_visible"))
            and bool(item.get("narration_visual_match"))
            and not bool(item.get("substitute_object_visible"))
            and not bool(item.get("forbidden_visible"))
            and relevance >= 82
            and alignment >= 82
            and interest >= (72 if scene_index == 1 else 65)
        )
        ranked.append({
            "candidate": candidate,
            "passed": passed,
            "relevance": relevance,
            "alignment": alignment,
            "interest": interest,
            "description": description,
            "reason": reason,
        })
    return sorted(
        ranked,
        key=lambda item: (item["passed"], item["relevance"], item["interest"]),
        reverse=True,
    )


def assess_downloaded_clip(
    path: Path,
    contract: dict[str, Any],
    scene: dict[str, str],
    scene_index: int,
) -> dict[str, Any]:
    """Verify that the beginning, middle and end of the actual clip stay on narration."""
    with tempfile.TemporaryDirectory(prefix="builtwhys-clip-vision-") as directory:
        frames: list[Path] = []
        for index, timestamp in enumerate((0.4, 2.8, 5.5)):
            frame = Path(directory) / f"frame-{index}.jpg"
            result = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-ss", str(timestamp), "-i", str(path), "-frames:v", "1",
                    "-vf", "scale=384:-2", "-q:v", "3", "-y", str(frame),
                ],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if result.returncode != 0 or not frame.is_file():
                return {
                    "passed": False, "relevance": 0, "alignment": 0, "interest": 0,
                    "reason": "could not inspect all three frames of downloaded clip",
                }
            frames.append(frame)
        sheet = Image.new("RGB", (864, 288), "#000000")
        for index, frame_path in enumerate(frames):
            with Image.open(frame_path) as source:
                panel = source.convert("RGB")
                panel.thumbnail((288, 288), Image.Resampling.LANCZOS)
                x = index * 288 + (288 - panel.width) // 2
                y = (288 - panel.height) // 2
                sheet.paste(panel, (x, y))
        sheet.thumbnail((576, 192), Image.Resampling.LANCZOS)
        sheet_path = Path(directory) / "contact-sheet.jpg"
        sheet.save(sheet_path, format="JPEG", quality=88, optimize=True)
        images = [base64.b64encode(sheet_path.read_bytes()).decode("ascii")]
    prompt = f"""Audit one contact sheet containing three chronological frames from one stock clip.
The left, middle and right panels are frame indexes 0, 1 and 2.
Topic: {contract['topic']}
Required primary subject: {contract['primary_subject']}
Required visible feature/action: {scene['required_visual']}
Narration spoken during this clip: {scene.get('narration_segment', '')}
Forbidden visuals: {json.dumps(contract.get('forbidden_visuals', []), ensure_ascii=False)}

Return JSON only:
{{"frames":[{{"index":0,"exact_subject":true,"required_action_visible":true,
"narration_visual_match":true,"forbidden_visible":false,"relevance":0,
"alignment":0,"interest":0,"description":"literal visible content"}}],
"clip_stays_on_subject":true,"reason":"short reason"}}
Judge all three panels in exact order. Do not infer an object that is not visibly identifiable.
A related liquid, road, person, machine, glass, cup, package or generic object is not a substitute
for the concrete object/action named by the narration. Set clip_stays_on_subject=false if the clip
changes to an unrelated shot at any sampled point. Different camera angles or consecutive shots of
the same exact primary subject are allowed and must not be treated as an unrelated subject."""
    try:
        payload = _vision_json(prompt, images, 480)
    except ValueError:
        return {
            "passed": False, "relevance": 0, "alignment": 0, "interest": 0,
            "reason": "local clip vision gate returned no valid result after two attempts",
        }
    frames = [item for item in payload.get("frames", []) if isinstance(item, dict)]
    if len(frames) != 3:
        return {
            "passed": False, "relevance": 0, "alignment": 0, "interest": 0,
            "reason": "local clip vision gate did not inspect exactly three frames",
        }
    relevance_scores = sorted(
        max(0, min(100, int(item.get("relevance") or 0))) for item in frames
    )
    alignment_scores = sorted(
        max(0, min(100, int(item.get("alignment") or 0))) for item in frames
    )
    # A transition frame may be less informative while the same object
    # remains visible. The median represents the clip without allowing one
    # unrelated panel to pass, because exact_subject is still required in all.
    relevance = relevance_scores[1]
    alignment = alignment_scores[1]
    interest = round(
        sum(max(0, min(100, int(item.get("interest") or 0))) for item in frames) / 3
    )
    exact_subject_count = sum(bool(item.get("exact_subject")) for item in frames)
    required_action_count = sum(bool(item.get("required_action_visible")) for item in frames)
    narration_match_count = sum(bool(item.get("narration_visual_match")) for item in frames)
    forbidden_count = sum(bool(item.get("forbidden_visible")) for item in frames)
    # All clips entering this function have already passed the provider
    # metadata subject gate. Qwen sometimes leaves its redundant numeric
    # fields at the JSON example value (0) even though all three literal
    # frame decisions are positive. Derive only those omitted numbers from
    # the objective flags; never override a non-zero score.
    if relevance == 0 and exact_subject_count == 3:
        relevance = 90
    if alignment == 0 and narration_match_count >= 2:
        alignment = 90
    if (
        interest == 0
        and exact_subject_count == 3
        and required_action_count >= 1
        and narration_match_count >= 2
        and forbidden_count == 0
    ):
        interest = 80 if scene_index == 1 else 72
    passed = (
        exact_subject_count == 3
        and required_action_count >= 1
        and narration_match_count >= 2
        and forbidden_count == 0
        and relevance >= 78
        and alignment >= 78
        and interest >= (72 if scene_index == 1 else 65)
    )
    audit_summary = (
        f"exact={exact_subject_count}/3, feature={required_action_count}/3, "
        f"narration={narration_match_count}/3, forbidden={forbidden_count}/3, "
        f"relevance={relevance}, alignment={alignment}, interest={interest}"
    )
    model_reason = str(payload.get("reason") or "").strip()
    return {
        "passed": passed,
        "relevance": relevance,
        "alignment": alignment,
        "interest": interest,
        "reason": f"{audit_summary}; {model_reason}".rstrip("; "),
        "frames": frames,
    }


def inspect_video_delivery(path: Path) -> dict[str, Any]:
    """Measure black/frozen/silent sections without relying on a constant score."""
    if not path.is_file():
        return {"black_seconds": 0.0, "freeze_seconds": 0.0, "silence_seconds": 0.0}
    filters = (
        "blackdetect=d=0.6:pix_th=0.10,"
        "freezedetect=n=-50dB:d=1.5;"
        "silencedetect=n=-42dB:d=1.2"
    )
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf", filters.split(";")[0],
         "-af", filters.split(";")[1], "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    text = result.stderr
    black = sum(float(value) for value in re.findall(r"black_duration:([0-9.]+)", text))
    freezes = [
        max(0.0, float(end) - float(start))
        for start, end in zip(
            re.findall(r"freeze_start: ([0-9.]+)", text),
            re.findall(r"freeze_end: ([0-9.]+)", text),
        )
    ]
    silence = sum(float(value) for value in re.findall(r"silence_duration: ([0-9.]+)", text))
    return {
        "black_seconds": round(black, 2),
        "freeze_seconds": round(sum(freezes), 2),
        "silence_seconds": round(silence, 2),
    }
