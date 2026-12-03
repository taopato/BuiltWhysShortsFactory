"""Assemble a server-rendered, review-only thermostat pilot.

Reads completed 3D frames and offline speech. Does not touch the live factory.
"""

import argparse
import json
import subprocess
from pathlib import Path


def run(cmd):
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--audio-only", action="store_true")
    args = parser.parse_args()
    work = args.workdir
    manifest = json.loads((work / "audio" / "voice_manifest.json").read_text(encoding="utf-8"))
    if len(manifest) != 9:
        raise SystemExit("expected nine voice beats")
    inputs = []
    filters = []
    for index, item in enumerate(manifest):
        path = work / "audio" / item["path"]
        if not path.is_file():
            raise SystemExit(f"missing voice {path}")
        inputs.extend(("-i", str(path)))
        ms = round(item["start"] * 1000)
        filters.append(f"[{index}:a]adelay={ms}|{ms},aresample=48000[a{index}]")
    filters.append("".join(f"[a{i}]" for i in range(len(manifest))) +
                   f"amix=inputs={len(manifest)},"
                   "apad=pad_dur=30,atrim=duration=30,"
                   "loudnorm=I=-16:TP=-1.5:LRA=11[a]")
    audio = work / "audio" / "narration.wav"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs,
         "-filter_complex", ";".join(filters), "-map", "[a]", "-ac", "2",
         "-ar", "48000", str(audio)])
    if args.audio_only:
        print(f"AUDIO={audio}")
        return
    frames = work / "frames"
    if len(list(frames.glob("frame_*.png"))) != 180:
        raise SystemExit("expected 180 completed source frames")
    captions = work / "audio" / "captions.ass"
    if not captions.is_file():
        raise SystemExit("captions missing")
    output = work / "thermostat-3d-review-v2.mp4"
    run(["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y",
         "-framerate", "6", "-start_number", "1", "-i", str(frames / "frame_%04d.png"),
         "-i", str(audio),
         "-filter_complex", f"[0:v]minterpolate=fps=24:mi_mode=mci:mc_mode=obmc:me_mode=bidir,"
         f"ass={captions}[v]",
         "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-t", "30", "-movflags", "+faststart", str(output)])
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration", "-of", "default=nw=1:nk=1", str(output)],
                           check=True, capture_output=True, text=True)
    duration = float(probe.stdout.strip())
    if not 29.9 <= duration <= 30.1:
        raise SystemExit(f"bad duration {duration}")
    print(f"REVIEW_VIDEO={output} DURATION={duration:.2f}")


if __name__ == "__main__":
    main()
