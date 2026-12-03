from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_WATERMARK = (
    ROOT_DIR / "automation" / "branding" / "builtwhys-watermark-white-v1.png"
)
DEFAULT_FONT = ROOT_DIR / "resource" / "fonts" / "BeVietnamPro-Bold.ttf"


def _filter_path(path: Path) -> str:
    return path.resolve().as_posix().replace(":", r"\:").replace("'", r"\'")


def layout_cover_text(
    cover_text: str,
    font_path: Path = DEFAULT_FONT,
    *,
    canvas_width: int = 1080,
    safe_margin: int = 90,
    maximum_lines: int = 3,
    maximum_font_size: int = 72,
    minimum_font_size: int = 38,
) -> dict:
    """Fit an opening title into a deterministic mobile-safe area."""
    available_width = canvas_width - (safe_margin * 2)
    words = cover_text.split()
    if not words:
        raise ValueError("cover_text cannot be empty")

    for font_size in range(maximum_font_size, minimum_font_size - 1, -2):
        font = ImageFont.truetype(str(font_path), font_size)
        probe = Image.new("RGBA", (canvas_width, 400), (0, 0, 0, 0))
        draw = ImageDraw.Draw(probe)
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            width = draw.textbbox((0, 0), candidate, font=font, stroke_width=4)[2]
            if current and width > available_width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        if len(lines) > maximum_lines:
            continue

        widths = [
            draw.textbbox((0, 0), line, font=font, stroke_width=4)[2]
            for line in lines
        ]
        if widths and max(widths) <= available_width:
            line_spacing = max(6, round(font_size * 0.16))
            text = "\n".join(lines)
            bbox = draw.multiline_textbbox(
                (0, 0),
                text,
                font=font,
                spacing=line_spacing,
                align="center",
                stroke_width=4,
            )
            return {
                "passed": True,
                "text": text,
                "lines": lines,
                "line_count": len(lines),
                "font_size": font_size,
                "line_spacing": line_spacing,
                "safe_margin": safe_margin,
                "safe_width": available_width,
                "maximum_line_width": max(widths),
                "text_width": bbox[2] - bbox[0],
                "text_height": bbox[3] - bbox[1],
            }
    raise ValueError(
        f"cover_text cannot fit inside {available_width}px using "
        f"{maximum_lines} lines at {minimum_font_size}px"
    )


def _create_cover_overlay(cover_text: str, font_path: Path, output_path: Path) -> dict:
    layout = layout_cover_text(cover_text, font_path)
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), int(layout["font_size"]))
    bbox = draw.multiline_textbbox(
        (0, 0),
        str(layout["text"]),
        font=font,
        spacing=int(layout["line_spacing"]),
        align="center",
        stroke_width=4,
    )
    x = (1080 - (bbox[2] - bbox[0])) / 2 - bbox[0]
    y = round(1920 * 0.24) - bbox[1]
    draw.multiline_text(
        (x, y),
        str(layout["text"]),
        font=font,
        fill="white",
        spacing=int(layout["line_spacing"]),
        align="center",
        stroke_width=4,
        stroke_fill=(0, 0, 0, 204),
    )
    image.save(output_path)
    layout.update(
        {
            "canvas_width": 1080,
            "canvas_height": 1920,
            "left": round(x + bbox[0]),
            "right": round(x + bbox[2]),
            "top": round(y + bbox[1]),
            "bottom": round(y + bbox[3]),
        }
    )
    layout["passed"] = (
        layout["left"] >= layout["safe_margin"]
        and layout["right"] <= 1080 - layout["safe_margin"]
        and layout["line_count"] <= 3
    )
    if not layout["passed"]:
        output_path.unlink(missing_ok=True)
        raise RuntimeError(f"opening title failed safe-area validation: {layout}")
    return layout


def brand_video(
    video_path: Path,
    watermark_path: Path = DEFAULT_WATERMARK,
    font_path: Path = DEFAULT_FONT,
    cover_text: str = "BUILT DIFFERENT",
) -> Path:
    """Add the BuiltWhys mark, a selectable opening cover, and mobile loudness."""
    video = Path(video_path).resolve()
    watermark = Path(watermark_path).resolve()
    font = Path(font_path).resolve()
    for required in (video, watermark, font):
        if not required.is_file():
            raise FileNotFoundError(f"branding input not found: {required}")
    cover_text = cover_text.strip().upper()
    allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ?!-"
    if not cover_text or len(cover_text) > 42 or any(character not in allowed for character in cover_text):
        raise ValueError("cover_text must use 1-42 safe uppercase characters")

    temporary = video.with_name(f"{video.stem}.branded{video.suffix}")
    cover_overlay = video.with_name(f"{video.stem}.cover-overlay.png")
    layout_report = video.with_name(f"{video.stem}.brand-layout.json")
    layout = _create_cover_overlay(cover_text, font, cover_overlay)
    filter_graph = (
        "[1:v]scale=150:-1:flags=lanczos,format=rgba,"
        "colorchannelmixer=aa=0.76[wm];"
        "[0:v][wm]overlay=48:72[base];"
        "[base][2:v]overlay=0:0:enable='between(t,0,0.9)'[vraw];"
        "[vraw]scale=1080:1920:flags=lanczos,setsar=1[v]"
    )
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video),
        "-i",
        str(watermark),
        "-i",
        str(cover_overlay),
        "-filter_complex",
        filter_graph,
        "-map",
        "[v]",
        "-map",
        "0:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-af",
        "loudnorm=I=-16:LRA=7:TP=-1.5",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "48000",
        "-metadata:s:v:0",
        "rotate=0",
        "-movflags",
        "+faststart",
        "-y",
        str(temporary),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
        os.replace(temporary, video)
        layout_report.write_text(json.dumps(layout, indent=2), encoding="utf-8")
    except subprocess.CalledProcessError as exc:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"video branding failed: {exc.stderr.strip()}") from exc
    finally:
        cover_overlay.unlink(missing_ok=True)
    return video
