from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

try:
    from automation.visual_quality import (
        assess_candidate_thumbnails,
        assess_downloaded_clip,
        candidate_metadata_matches,
    )
except ImportError:
    from visual_quality import (
        assess_candidate_thumbnails,
        assess_downloaded_clip,
        candidate_metadata_matches,
    )

try:
    from automation.production_contract import SCENE_COUNT
except ImportError:
    from production_contract import SCENE_COUNT


ROOT = Path(__file__).resolve().parents[1]
PILOTS = ROOT / "automation" / "pilots"
PEXELS_API = "https://api.pexels.com/v1/videos/search"
PEXELS_PHOTO_API = "https://api.pexels.com/v1/search"
PIXABAY_API = "https://pixabay.com/api/videos/"
PIXABAY_PHOTO_API = "https://pixabay.com/api/"
USED_LEDGER = ROOT / "storage" / "pexels_used_ids.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

QUERIES = {
    "002-train-wheels": ["train wheels railway", "passenger train track", "train axle maintenance", "railway curve train", "train undercarriage", "railway engineering"],
    "003-escalator-grooves": ["escalator steps close up", "moving escalator", "escalator maintenance", "shopping mall escalator", "escalator landing", "escalator mechanism"],
    "004-windshield-frit": ["car windshield close up", "auto glass installation", "windshield factory", "driving through windshield", "car glass detail", "automotive glass"],
    "005-container-corrugation": ["shipping container wall", "cargo containers port", "corrugated steel", "container crane", "shipping yard containers", "freight container close up"],
    "006-keyboard-bumps": ["keyboard close up", "hands typing keyboard", "touch typing", "computer keys macro", "office keyboard", "typing fingers macro"],
    "007-soda-can-dome": ["aluminum soda can", "soda can close up", "beverage can factory", "opening soda can", "canned drinks", "aluminum can production"],
    "008-tape-hook": ["tape measure close up", "measuring wood", "carpenter tape measure", "construction measurement", "measuring wall", "tape measure workshop"],
}


def pixabay_videos(api_key: str, query: str) -> list[dict[str, Any]]:
    if not api_key:
        return []
    params = urllib.parse.urlencode({
        "key": api_key,
        "q": query[:100],
        "lang": "en",
        "video_type": "film",
        "safesearch": "true",
        "order": "popular",
        "per_page": 50,
    })
    request = urllib.request.Request(
        f"{PIXABAY_API}?{params}",
        headers={"User-Agent": "BuiltWhys/1.0"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = json.loads(response.read().decode("utf-8"))
    normalized: list[dict[str, Any]] = []
    for item in payload.get("hits") or []:
        provider_id = int(item.get("id") or 0)
        if not provider_id:
            continue
        files: list[dict[str, Any]] = []
        for rendition in (item.get("videos") or {}).values():
            url = str((rendition or {}).get("url") or "")
            if not url:
                continue
            files.append({
                "file_type": "video/mp4",
                "link": url,
                "width": int((rendition or {}).get("width") or 0),
                "height": int((rendition or {}).get("height") or 0),
            })
        if not files:
            continue
        tags = str(item.get("tags") or "").replace(",", " ")
        user = str(item.get("user") or "Pixabay contributor")
        normalized.append({
            # Preserve the existing integer ledger without colliding with
            # Pexels' numeric IDs.
            "id": 2_000_000_000 + provider_id,
            "provider": "pixabay",
            "provider_id": provider_id,
            "url": f"{item.get('pageURL') or ''} {tags}",
            "source_url": str(item.get("pageURL") or ""),
            "duration": float(item.get("duration") or 0),
            "video_files": files,
            "image": str(((item.get("videos") or {}).get("medium") or {}).get("thumbnail") or ""),
            "user": {
                "name": user,
                "url": f"https://pixabay.com/users/{urllib.parse.quote(user)}-{int(item.get('user_id') or 0)}/",
            },
            "popularity": int(item.get("views") or 0) + int(item.get("likes") or 0) * 100,
        })
    return normalized


def api_json(api_key: str, query: str) -> dict[str, Any]:
    # Niche engineering details are often available only in landscape footage.
    # Ask for both pools and let the vision gate choose; landscape clips are
    # safely fitted to the 9:16 canvas during normalization.
    videos: list[dict[str, Any]] = []
    seen: set[int] = set()
    for orientation in ("portrait", ""):
        values: dict[str, Any] = {"query": query, "size": "medium", "per_page": 30}
        if orientation:
            values["orientation"] = orientation
        params = urllib.parse.urlencode(values)
        request = urllib.request.Request(
            f"{PEXELS_API}?{params}",
            headers={"Authorization": api_key, "User-Agent": "BuiltWhys/1.0"},
        )
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
        for video in payload.get("videos") or []:
            video_id = int(video.get("id") or 0)
            if video_id and video_id not in seen:
                seen.add(video_id)
                video["provider"] = "pexels"
                video["provider_id"] = video_id
                video["source_url"] = str(video.get("url") or "")
                videos.append(video)
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if pixabay_key:
        try:
            for video in pixabay_videos(pixabay_key, query):
                video_id = int(video["id"])
                if video_id not in seen:
                    seen.add(video_id)
                    videos.append(video)
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError) as exc:
            # One optional provider must never stop the production line.
            print(f"  Pixabay search unavailable for this scene: {exc}", flush=True)
    return {"videos": videos}


def stock_image_candidates(pexels_key: str, pixabay_key: str, query: str) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    params = urllib.parse.urlencode({"query": query, "per_page": 30})
    request = urllib.request.Request(
        f"{PEXELS_PHOTO_API}?{params}",
        headers={"Authorization": pexels_key, "User-Agent": "BuiltWhys/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
        for item in payload.get("photos") or []:
            image_url = str((item.get("src") or {}).get("large2x") or "")
            if image_url:
                candidates.append({
                    "id": int(item.get("id") or 0),
                    "provider": "pexels",
                    "provider_id": int(item.get("id") or 0),
                    "url": str(item.get("url") or ""),
                    "source_url": str(item.get("url") or ""),
                    "image": image_url,
                    "user": {
                        "name": str(item.get("photographer") or "Pexels contributor"),
                        "url": str(item.get("photographer_url") or ""),
                    },
                })
    except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError):
        pass
    if pixabay_key:
        params = urllib.parse.urlencode({
            "key": pixabay_key,
            "q": query[:100],
            "image_type": "photo",
            "safesearch": "true",
            "order": "popular",
            "per_page": 50,
        })
        request = urllib.request.Request(
            f"{PIXABAY_PHOTO_API}?{params}",
            headers={"User-Agent": "BuiltWhys/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = json.loads(response.read().decode("utf-8"))
            for item in payload.get("hits") or []:
                provider_id = int(item.get("id") or 0)
                image_url = str(item.get("largeImageURL") or item.get("webformatURL") or "")
                if not provider_id or not image_url:
                    continue
                tags = str(item.get("tags") or "").replace(",", " ")
                user = str(item.get("user") or "Pixabay contributor")
                candidates.append({
                    "id": 2_000_000_000 + provider_id,
                    "provider": "pixabay",
                    "provider_id": provider_id,
                    "url": f"{item.get('pageURL') or ''} {tags}",
                    "source_url": str(item.get("pageURL") or ""),
                    "image": image_url,
                    "user": {
                        "name": user,
                        "url": f"https://pixabay.com/users/{urllib.parse.quote(user)}-{int(item.get('user_id') or 0)}/",
                    },
                })
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError):
            pass
    pexels_items = [item for item in candidates if item.get("provider") == "pexels"]
    pixabay_items = [item for item in candidates if item.get("provider") == "pixabay"]
    mixed: list[dict[str, Any]] = []
    for index in range(max(len(pexels_items), len(pixabay_items))):
        if index < len(pexels_items):
            mixed.append(pexels_items[index])
        if index < len(pixabay_items):
            mixed.append(pixabay_items[index])
    return mixed


def scene_search_queries(
    original_query: str,
    contract: dict[str, Any],
    scene: dict[str, Any],
) -> list[str]:
    """Build a small literal fallback search set without changing subjects."""
    primary = str(contract.get("primary_subject") or "").strip()
    feature = str(contract.get("visible_feature") or "").strip()
    required = str(scene.get("required_visual") or "").strip()
    fallback_words = [
        word for word in re.findall(r"[A-Za-z0-9-]+", f"{primary} {feature} {required}")
        if len(word) >= 3 and word.casefold() not in {
            "the", "and", "with", "from", "into", "that", "this", "must",
            "show", "shows", "showing", "visible", "clearly", "exact",
        }
    ]
    fallback = " ".join(dict.fromkeys(fallback_words))[:100].strip()
    queries = [original_query.strip(), fallback, f"{primary} close up".strip()]
    return list(dict.fromkeys(query for query in queries if query))[:3]


def combined_video_results(api_key: str, queries: list[str]) -> dict[str, Any]:
    videos: list[dict[str, Any]] = []
    seen: set[int] = set()
    for query in queries:
        try:
            result = api_json(api_key, query)
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError) as exc:
            print(f"  stock search unavailable for {query!r}: {exc}", flush=True)
            continue
        for video in result.get("videos") or []:
            video_id = int(video.get("id") or 0)
            if video_id and video_id not in seen:
                seen.add(video_id)
                videos.append(video)
    return {"videos": videos}


def combined_image_candidates(
    pexels_key: str,
    pixabay_key: str,
    queries: list[str],
) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[int] = set()
    for query in queries:
        for candidate in stock_image_candidates(pexels_key, pixabay_key, query):
            candidate_id = int(candidate.get("id") or 0)
            if candidate_id and candidate_id not in seen:
                seen.add(candidate_id)
                candidates.append(candidate)
    return candidates


def image_to_video(url: str, destination: Path, scene_index: int) -> None:
    image_path = destination.with_suffix(".source.jpg")
    request = urllib.request.Request(url, headers={"User-Agent": "BuiltWhys/1.0"})
    with urllib.request.urlopen(request, timeout=180) as response, image_path.open("wb") as output:
        shutil.copyfileobj(response, output)
    # Alternate subtle motion direction instead of applying the same global
    # zoom to every still scene.
    if scene_index % 3 == 1:
        motion = "zoompan=z='min(zoom+0.00035,1.07)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif scene_index % 3 == 2:
        motion = "zoompan=z='1.05':x='(iw-iw/zoom)*on/240':y='ih/2-(ih/zoom/2)'"
    else:
        motion = "zoompan=z='1.05':x='(iw-iw/zoom)*(1-on/240)':y='ih/2-(ih/zoom/2)'"
    result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-loop", "1", "-i", str(image_path),
            "-t", "8", "-vf",
            f"scale=1200:2134:force_original_aspect_ratio=increase,crop=1200:2134,"
            f"{motion}:d=240:s=1080x1920:fps=30,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-movflags", "+faststart", "-y", str(destination),
        ],
        capture_output=True,
        text=True,
    )
    image_path.unlink(missing_ok=True)
    if result.returncode != 0:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"Stock image animation failed: {result.stderr.strip()}")


def choose_video(
    data: dict[str, Any],
    used_ids: set[int],
    contract: dict[str, Any],
    scene: dict[str, str],
    scene_index: int,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    candidates: list[tuple[int, dict[str, Any], dict[str, Any]]] = []
    semantic_text = f"{scene.get('query', '')} {scene.get('required_visual', '')}".casefold()
    for video in data.get("videos") or []:
        if not candidate_metadata_matches(video, contract):
            continue
        video_id = int(video.get("id") or 0)
        # A complete scene needs a stable continuous excerpt. Very short stock
        # clips forced the verifier to inspect outro/transition frames and were
        # then either rejected or visually repeated by the renderer.
        if not video_id or video_id in used_ids or float(video.get("duration") or 0) < 6:
            continue
        for media in video.get("video_files") or []:
            if media.get("file_type") != "video/mp4" or not media.get("link"):
                continue
            width, height = int(media.get("width") or 0), int(media.get("height") or 0)
            if min(width, height) < 720:
                continue
            portrait_bonus = 10_000_000 if height > width else 0
            target_penalty = abs(width - 1080) + abs(height - 1920)
            exact_size_bonus = 5_000_000 if (width, height) == (1080, 1920) else 0
            practical_size_bonus = 2_000_000 if width <= 1440 and height <= 2560 else 0
            slug = urllib.parse.unquote(str(video.get("url") or "")).replace("-", " ").casefold()
            semantic_terms = {
                term for term in re.findall(r"[a-z]+", semantic_text)
                if len(term) >= 5 and term not in {"visible", "showing", "scene", "exactly", "distinct"}
            }
            semantic_bonus = sum(1 for term in semantic_terms if term in slug) * 20_000_000
            if any(term in semantic_text for term in ("bottom", "base", "feet", "petaloid")):
                if any(term in slug for term in ("bottom", "base", "feet", "petaloid")):
                    semantic_bonus += 250_000_000
            score = (
                semantic_bonus
                +
                portrait_bonus
                + exact_size_bonus
                + practical_size_bonus
                + min(width * height, 2_500_000)
                + min(int(video.get("popularity") or 0), 2_000_000)
                - target_penalty * 1000
            )
            candidates.append((score, video, media))
    if not candidates:
        raise RuntimeError("Stock providers returned no unused clip with acceptable resolution")
    # Keep only the best practical encode for each Pexels video before asking
    # the local vision model to judge the actual visible content.
    best_media: dict[int, tuple[int, dict[str, Any], dict[str, Any]]] = {}
    for candidate in candidates:
        video_id = int(candidate[1]["id"])
        if video_id not in best_media or candidate[0] > best_media[video_id][0]:
            best_media[video_id] = candidate
    ranked_media = sorted(best_media.values(), key=lambda item: item[0], reverse=True)
    # The downloaded clip is verified from beginning, middle and end below.
    # Running a second multimodal inference over six Pexels thumbnails first
    # doubled CPU time without adding evidence about the actual moving clip.
    # Metadata/query ranking chooses the candidate; the stricter clip gate
    # remains authoritative and rejects it before rendering when it drifts.
    _, video, media = ranked_media[0]
    accepted = {
        "passed": True,
        "relevance": 100,
        "alignment": 100,
        "interest": 100,
        "description": str(video.get("url") or "stock metadata match"),
        "reason": "selected by literal query and metadata; actual clip frames are verified next",
    }
    assessment = {key: accepted[key] for key in (
        "passed", "relevance", "alignment", "interest", "description", "reason"
    )}
    return video, media, assessment


def stable_excerpt_start(path: Path, fallback: float = 0.0, excerpt_seconds: float = 6.0) -> float:
    """Choose the middle of the longest shot instead of crossing an edit."""
    duration_result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    try:
        duration = float(duration_result.stdout.strip())
    except (TypeError, ValueError):
        return max(0.0, fallback)
    if duration <= excerpt_seconds:
        return 0.0

    # Scene scores are computed on a small proxy so cut detection stays cheap.
    cuts_result = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "info", "-i", str(path),
            "-an", "-vf", r"scale=320:-2,select=gt(scene\,0.22),showinfo",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    cuts = [
        float(value)
        for value in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", cuts_result.stderr)
    ]
    boundaries = [0.0, *sorted(value for value in cuts if 0.0 < value < duration), duration]
    segments = [
        (start, end)
        for start, end in zip(boundaries, boundaries[1:])
        if end - start >= excerpt_seconds
    ]
    if not segments:
        return min(max(0.0, fallback), max(0.0, duration - excerpt_seconds))
    # Prefer the longest uninterrupted shot. Centering inside it also avoids
    # transition frames immediately adjacent to either detected edit.
    start, end = max(segments, key=lambda item: item[1] - item[0])
    return max(start, start + ((end - start - excerpt_seconds) / 2.0))


def download(url: str, destination: Path, start_seconds: float = 0.0) -> float:
    request = urllib.request.Request(url, headers={"User-Agent": "BuiltWhys/1.0"})
    temporary = destination.with_suffix(destination.suffix + ".part")
    normalized = destination.with_suffix(".normalized.mp4")
    with urllib.request.urlopen(request, timeout=240) as response, temporary.open("wb") as output:
        shutil.copyfileobj(response, output)
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(temporary)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded Pexels clip is invalid: {result.stderr.strip()}")
    selected_start = stable_excerpt_start(temporary, start_seconds)
    transcode = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-ss", f"{selected_start:.2f}", "-i", str(temporary),
            "-t", "6", "-vf",
            "scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
            "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart",
            "-y", str(normalized),
        ],
        capture_output=True,
        text=True,
    )
    temporary.unlink(missing_ok=True)
    if transcode.returncode != 0:
        normalized.unlink(missing_ok=True)
        raise RuntimeError(f"Pexels normalization failed: {transcode.stderr.strip()}")
    normalized.replace(destination)
    return selected_start


def local_asset(pilot_name: str, path: Path, asset_type: str, license_text: str) -> dict[str, Any]:
    relative = path.relative_to(ROOT).as_posix()
    asset: dict[str, Any] = {
        "type": asset_type,
        "source_url": f"local://{relative}",
        "license": license_text,
        "commercial_use": True,
    }
    if asset_type == "ai_generated_image":
        asset["generation_status"] = "generated"
    return asset


def main() -> int:
    parser = argparse.ArgumentParser(description="Build visual packs from licensed multi-source stock footage.")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--pilot", help="Generate only one pilot visual pack")
    parser.add_argument("--scene-count", type=int, choices=(SCENE_COUNT, 8), default=SCENE_COUNT)
    args = parser.parse_args()
    api_key = os.environ.get("PEXELS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("PEXELS_API_KEY is missing. Use run_pexels_assets.ps1.")
    allow_image_fallback = (
        os.environ.get("ALLOW_STOCK_IMAGE_FALLBACK", "false").strip().lower()
        in {"1", "true", "yes", "on"}
    )

    try:
        used_history = [int(item) for item in json.loads(USED_LEDGER.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        used_history = []
    used_ids: set[int] = set(used_history[-120:])
    if args.pilot:
        pilot_path = PILOTS / args.pilot
        query_path = pilot_path / "pexels_queries.json"
        if args.pilot in QUERIES:
            pilot_queries = QUERIES[args.pilot]
        elif query_path.is_file():
            pilot_queries = json.loads(query_path.read_text(encoding="utf-8"))
        else:
            raise RuntimeError(f"No Pexels query plan found for {args.pilot}")
        if not isinstance(pilot_queries, list) or len(pilot_queries) < SCENE_COUNT:
            raise RuntimeError(f"Pexels query plan must contain at least {SCENE_COUNT} searches")
        selected = {args.pilot: [str(item) for item in pilot_queries[:args.scene_count]]}
    else:
        selected = QUERIES
    for pilot_name, queries in selected.items():
        pilot = PILOTS / pilot_name
        source_assets = pilot / "assets"
        destination = pilot / "assets-v3"
        destination.mkdir(parents=True, exist_ok=True)
        original_manifest = json.loads((pilot / "manifest.json").read_text(encoding="utf-8"))
        contract_path = pilot / "visual_contract.json"
        if not contract_path.is_file():
            raise RuntimeError(f"Visual contract is missing: {contract_path}")
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        scenes = [item for item in contract.get("scenes", []) if isinstance(item, dict)]
        if len(scenes) < args.scene_count:
            raise RuntimeError(f"Visual contract must contain at least {args.scene_count} scenes")
        queries = [
            str(scene.get("query") or contract.get("primary_subject") or "engineering object")
            for scene in scenes[:args.scene_count]
        ]

        # Forced visual revisions exclude the clips used by the previous pack.
        for previous in destination.glob("scene-*-pexels.json") if args.force else ():
            try:
                used_ids.add(int(json.loads(previous.read_text(encoding="utf-8"))["pexels_id"]))
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                pass
        if args.force:
            for previous in destination.glob("scene-*"):
                previous.unlink(missing_ok=True)

        manifest_assets: list[dict[str, Any]] = []

        print(f"\n{pilot_name}: downloading {args.scene_count} verified Pexels clips", flush=True)
        for index, query in enumerate(queries, start=1):
            output = destination / f"scene-{index:02d}-pexels.mp4"
            metadata_file = destination / f"scene-{index:02d}-pexels.json"
            if output.exists() and metadata_file.exists() and not args.force:
                metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
                assessment = metadata.get("visual_assessment") or {}
                if not assessment.get("passed"):
                    raise RuntimeError(f"Existing scene {index} has no passing visual assessment")
                used_ids.add(int(metadata["pexels_id"]))
                print(f"  {output.name}: already exists", flush=True)
            else:
                search_queries = scene_search_queries(query, contract, scenes[index - 1])
                search_results = combined_video_results(api_key, search_queries)
                clip_assessment: dict[str, Any] = {}
                for _attempt in range(2):
                    video, media, assessment = choose_video(
                        search_results, used_ids, contract, scenes[index - 1], index,
                    )
                    print(
                        f"  scene {index}: testing {video.get('provider', 'pexels')} "
                        f"{video.get('provider_id', video.get('id'))}",
                        flush=True,
                    )
                    duration = max(6.0, float(video.get("duration") or 6.0))
                    # Provider clips commonly contain title cards or a cut to
                    # another shot near the start/end. Use the stable middle
                    # excerpt instead of blindly taking the first eight seconds.
                    clip_start = max(0.0, (duration - 6.0) / 2.0)
                    clip_start = download(str(media["link"]), output, clip_start)
                    used_ids.add(int(video["id"]))
                    clip_assessment = assess_downloaded_clip(
                        output, contract, scenes[index - 1], index,
                    )
                    if clip_assessment.get("passed"):
                        assessment = {
                            **assessment,
                            "relevance": min(
                                int(assessment.get("relevance") or 0),
                                int(clip_assessment.get("relevance") or 0),
                            ),
                            "alignment": min(
                                int(assessment.get("alignment") or 0),
                                int(clip_assessment.get("alignment") or 0),
                            ),
                            "interest": min(
                                int(assessment.get("interest") or 0),
                                int(clip_assessment.get("interest") or 0),
                            ),
                            "clip_verification": clip_assessment,
                        }
                        break
                    output.unlink(missing_ok=True)
                else:
                    if not allow_image_fallback:
                        raise RuntimeError(
                            f"No verified moving stock clip from "
                            f"{len(search_queries)} literal searches stayed aligned "
                            f"with narration for scene {index}: "
                            f"{clip_assessment.get('reason') or 'visual verification failed'}. "
                            "The topic was stopped instead of substituting a still photo."
                        )
                    image_rankings = assess_candidate_thumbnails(
                        [
                            item for item in combined_image_candidates(
                                api_key,
                                os.environ.get("PIXABAY_API_KEY", "").strip(),
                                search_queries,
                            )
                            if int(item.get("id") or 0) not in used_ids
                        ],
                        contract,
                        scenes[index - 1],
                        index,
                    )
                    image_choice = next(
                        (item for item in image_rankings if item.get("passed")),
                        None,
                    )
                    if not image_choice:
                        raise RuntimeError(
                            f"No downloaded stock clip or verified stock image from "
                            f"{len(search_queries)} literal searches stayed aligned "
                            f"with narration for scene {index}: "
                            f"{clip_assessment.get('reason') or 'visual verification failed'}"
                        )
                    video = dict(image_choice["candidate"])
                    clip_start = 0.0
                    media = {
                        "link": video["image"],
                        "width": 1080,
                        "height": 1920,
                    }
                    image_to_video(str(video["image"]), output, index)
                    used_ids.add(int(video["id"]))
                    assessment = {
                        "passed": True,
                        "relevance": int(image_choice.get("relevance") or 0),
                        "alignment": int(image_choice.get("alignment") or 0),
                        "interest": int(image_choice.get("interest") or 0),
                        "description": str(image_choice.get("description") or ""),
                        "reason": "verified stock photo animated with scene-specific camera motion",
                        "media_kind": "stock_image_animation",
                    }
                provider = str(video.get("provider") or "pexels")
                provider_id = int(video.get("provider_id") or video["id"])
                metadata = {
                    "pexels_id": int(video["id"]),
                    "stock_provider": provider,
                    "stock_id": provider_id,
                    "query": query,
                    "source_url": video.get("source_url") or video.get("url", ""),
                    "contributor": (video.get("user") or {}).get("name", f"{provider.title()} contributor"),
                    "contributor_url": (video.get("user") or {}).get("url", ""),
                    "width": media.get("width"),
                    "height": media.get("height"),
                    "stock_start_seconds": round(float(clip_start), 2),
                    "required_visual": scenes[index - 1].get("required_visual", ""),
                    "narration_segment": scenes[index - 1].get("narration_segment", ""),
                    "scene_purpose": scenes[index - 1].get("purpose", ""),
                    "media_kind": assessment.get("media_kind", "stock_video"),
                    "visual_assessment": assessment,
                }
                metadata_file.write_text(
                    json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8",
                )
                print(f"  {output.name}: {query} / {metadata['contributor']}", flush=True)
            manifest_assets.append({
                "type": (
                    "stock_image_animation"
                    if metadata.get("media_kind") == "stock_image_animation"
                    else "stock_video"
                ),
                "pexels_id": metadata["pexels_id"],
                "stock_provider": metadata.get("stock_provider", "pexels"),
                "stock_id": metadata.get("stock_id", metadata["pexels_id"]),
                "search_query": metadata["query"],
                "source_url": metadata["source_url"],
                "license": (
                    "Pixabay Content License; edited as part of an original educational video"
                    if metadata.get("stock_provider") == "pixabay"
                    else "Pexels License; edited as part of an original educational video"
                ),
                "commercial_use": True,
                "contributor": metadata["contributor"],
                "contributor_url": metadata["contributor_url"],
                "local_file": output.relative_to(ROOT).as_posix(),
                "required_visual": metadata.get("required_visual", ""),
                "narration_segment": metadata.get("narration_segment", ""),
                "scene_purpose": metadata.get("scene_purpose", ""),
                "media_kind": metadata.get("media_kind", "stock_video"),
                "visual_assessment": metadata.get("visual_assessment", {}),
            })

        manifest_v3 = dict(original_manifest)
        manifest_v3["assets"] = manifest_assets
        manifest_v3["visual_contract"] = contract
        assessments = [
            asset.get("visual_assessment", {}) for asset in manifest_assets
            if asset.get("type") == "stock_video"
        ]
        manifest_v3["visual_verification"] = {
            "status": "pass" if len(assessments) == args.scene_count and all(item.get("passed") for item in assessments) else "blocked",
            "average_relevance": round(sum(int(item.get("relevance") or 0) for item in assessments) / max(1, len(assessments))),
            "average_alignment": round(sum(int(item.get("alignment") or 0) for item in assessments) / max(1, len(assessments))),
            "minimum_alignment": min((int(item.get("alignment") or 0) for item in assessments), default=0),
            "average_interest": round(sum(int(item.get("interest") or 0) for item in assessments) / max(1, len(assessments))),
            "hook_relevance": int((assessments[0] if assessments else {}).get("relevance") or 0),
            "hook_alignment": int((assessments[0] if assessments else {}).get("alignment") or 0),
            "hook_interest": int((assessments[0] if assessments else {}).get("interest") or 0),
            "scene_count": len(assessments),
        }
        moving_video_count = sum(
            asset.get("media_kind", "stock_video") == "stock_video"
            for asset in manifest_assets
        )
        manifest_v3["moving_video_scene_count"] = moving_video_count
        manifest_v3["moving_video_ratio"] = round(
            moving_video_count / max(1, args.scene_count), 3
        )
        manifest_v3["verified_stock_only"] = (
            args.scene_count >= 6 and moving_video_count == args.scene_count
        )
        manifest_v3["visual_strategy"] = (
            f"{moving_video_count}/{args.scene_count} distinct moving, locally "
            "vision-verified multi-source stock clips; no unrelated generated "
            "diagrams, no scene reuse, no global zoom"
        )
        (pilot / "manifest-v3.json").write_text(json.dumps(manifest_v3, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    USED_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    merged_history = (used_history + [item for item in used_ids if item not in used_history])[-120:]
    USED_LEDGER.write_text(json.dumps(merged_history, indent=2) + "\n", encoding="utf-8")
    print("\nAll free multi-source stock visual packs are ready.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
