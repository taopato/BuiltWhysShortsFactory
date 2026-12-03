"""Offline English pilot voice and short, beat-bound captions.

Uses a local Kokoro ONNX model; no ChatGPT/Claude or Edge TTS calls.
Word boundaries are estimated proportionally within each verified voice beat.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro


def ass_time(seconds):
    units = round(seconds * 100)
    return f"{units // 360000}:{units // 6000 % 60:02d}:{units // 100 % 60:02d}.{units % 100:02d}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--story", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--voices", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    story = json.loads(args.story.read_text(encoding="utf-8"))
    engine = None
    captions = []
    headings = ["30°C ISN'T FASTER", "SO WHAT CHANGES?", "OPEN THE CASE",
                "AIR SENSOR", "COMPARE TO TARGET", "RELAY CLOSES",
                "BOILER HEATS WATER", "RADIATOR WARMS", "RUNS LONGER"]
    manifest = []
    for index, beat in enumerate(story["beats"]):
        phrase = beat["narration"]
        budget = beat["end"] - beat["start"] - 0.15
        speed = 1.08
        path = args.out / f"line_{index:02d}.wav"
        if path.is_file():
            duration = sf.info(path).duration
            speed = None  # Existing audio is reused; its prior synthesis speed is not re-inferred.
        else:
            if engine is None:
                engine = Kokoro(str(args.model), str(args.voices))
            for _ in range(4):
                samples, rate = engine.create(phrase, voice="am_michael", speed=speed, lang="en-us")
                duration = len(samples) / rate
                if duration <= budget:
                    break
                speed = min(1.4, speed * (duration / budget) * 1.03)
            sf.write(path, samples, rate)
        if duration > budget:
            raise RuntimeError(f"beat {index} speech {duration:.2f}s exceeds {budget:.2f}s")
        words = phrase.split()
        groups = [words[pos:pos + 3] for pos in range(0, len(words), 3)]
        weights = [sum(max(1, len(re.sub(r"[^A-Za-z]", "", word))) for word in group)
                   for group in groups]
        cursor = beat["start"]
        for group, weight in zip(groups, weights):
            length = duration * weight / sum(weights)
            end = min(beat["end"] - 0.02, cursor + length + 0.04)
            if end > cursor + 0.04:
                captions.append(f"Dialogue: 0,{ass_time(cursor)},{ass_time(end)},Main,,0,0,0,,"
                                + " ".join(group).replace("{", "(").replace("}", ")"))
            cursor += duration * weight / sum(weights)
        manifest.append({"index": index, "start": beat["start"], "end": beat["end"],
                         "text": phrase, "duration": round(duration, 3),
                         "speed": round(speed, 3) if speed is not None else None,
                         "path": path.name})
        print(f"VOICE_OK {index} {duration:.2f}s/{budget:.2f}s", flush=True)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,DejaVu Sans,54,&H00FFFFFF,&H0000D9FF,&H00201A11,&H90000000,-1,0,0,0,100,100,0,0,1,4,1,2,65,65,255,1
Style: Top,DejaVu Sans,47,&H000094FF,&H000094FF,&H00160C05,&H50000000,-1,0,0,0,100,100,0,0,1,3,0,8,45,45,155,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    for beat, heading in zip(story["beats"], headings):
        captions.append(f"Dialogue: 1,{ass_time(beat['start'])},{ass_time(beat['end'])},"
                        f"Top,,0,0,0,,{heading}")
    (args.out / "captions.ass").write_text(header + "\n".join(captions) + "\n", encoding="utf-8")
    (args.out / "voice_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
