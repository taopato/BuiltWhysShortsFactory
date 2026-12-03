"""Technical release gate for the server-rendered thermostat review video.

Passing here is not a factual/aesthetic approval or permission to publish.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageStat


def fail(message):
    raise SystemExit(f"QUALITY_FAIL: {message}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args()
    work = args.workdir
    story = json.loads((work / "thermostat_storyboard_v2.json").read_text(encoding="utf-8"))
    voice = json.loads((work / "audio" / "voice_manifest.json").read_text(encoding="utf-8"))
    if len(story["beats"]) != 9 or len(voice) != 9:
        fail("missing visual or narration beat")
    for beat, line in zip(story["beats"], voice):
        if beat["narration"] != line["text"] or line["duration"] > beat["end"] - beat["start"] - .1:
            fail(f"unsynced narration beat {line['index']}")
    ass = (work / "audio" / "captions.ass").read_text(encoding="utf-8")
    dialogues = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    if len(dialogues) < 25:
        fail("captions missing or too sparse")
    if any(len(line.rsplit(",", 1)[-1]) > 35 for line in dialogues):
        fail("caption exceeds safe length")
    frames = sorted((work / "frames").glob("frame_*.png"))
    if len(frames) != 180:
        fail(f"expected 180 frames, found {len(frames)}")
    if [p.name for p in frames] != [f"frame_{i:04d}.png" for i in range(1, 181)]:
        fail("non-contiguous frame numbering")
    for frame in frames[::12] + frames[-1:]:
        with Image.open(frame) as image:
            if image.size != (720, 1280):
                fail(f"wrong dimensions: {frame.name}")
            mean = ImageStat.Stat(image.convert("L")).mean[0]
            if not 15 < mean < 235:
                fail(f"near blank frame: {frame.name} mean={mean:.1f}")
    movie = work / "thermostat-3d-review-v2.mp4"
    if not movie.is_file() or movie.stat().st_size < 1_000_000:
        fail("final MP4 missing or implausibly small")
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                            "-of", "json", str(movie)], capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not video or not audio or (video["width"], video["height"]) != (720, 1280):
        fail("wrong or missing audio/video streams")
    if not 29.8 <= float(info["format"]["duration"]) <= 30.2:
        fail("movie duration out of range")
    decoded = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i",
                              str(movie), "-f", "null", "-"], capture_output=True, text=True)
    if decoded.returncode:
        fail(f"video decode failed: {decoded.stderr[-300:]}")
    black = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(movie),
                            "-vf", "blackdetect=d=0.35:pix_th=0.08", "-an", "-f", "null", "-"],
                           capture_output=True, text=True)
    if re.search(r"black_start:", black.stderr):
        fail("black interval detected")
    print("QUALITY_PASS: 9 aligned beats, captions, 180 rendered frames, 30s playable 720x1280 AV")


if __name__ == "__main__":
    main()
