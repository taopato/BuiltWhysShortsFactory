"""Place narration lines on the video timeline, duck the SFX under the voice, normalize, mux.

    python voice_mix.py --video OUT/video_sfx.mp4 --narration OUT/narration.json \
        --lines OUT/lines --out OUT/final.mp4

Rules
- Each line_XX.wav starts at its narration "start".
- If a line is longer than its slot, it is sped up (max BW_MAX_TEMPO, default 1.12).
  If it still does not fit before the next line starts, the script exits with code 3 and writes
  mix_report.json with "too_long" -> the pipeline should shorten that line (never silently cut).
- SFX/music are ducked ~8 dB while the voice speaks.
- Final loudness -14 LUFS integrated, -1.5 dBTP (YouTube's reference level). Video stream is copied.
"""
import argparse, json, os, subprocess, sys
import numpy as np

SR = 48000
MAX_TEMPO = float(os.environ.get("BW_MAX_TEMPO", "1.12"))


def read_audio(path, tempo=1.0):
    af = ["-af", f"atempo={tempo:.4f}"] if abs(tempo - 1.0) > 1e-3 else []
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", path, *af, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def smooth_env(x, win):
    k = np.ones(win, np.float32) / win
    return np.convolve(np.abs(x), k, mode="same")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--narration", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--duck-db", type=float, default=8.0)
    a = ap.parse_args()
    nar = json.load(open(a.narration))
    bed = read_audio(a.video)
    total = len(bed)
    voice = np.zeros(total, np.float32)
    report = {"lines": [], "too_long": []}
    for i, ln in enumerate(nar):
        p = os.path.join(a.lines, f"line_{i:02d}.wav")
        x = read_audio(p)
        dur = len(x) / SR
        slot = ln["end"] - ln["start"]
        nxt = nar[i + 1]["start"] if i + 1 < len(nar) else total / SR
        room = max(slot, nxt - ln["start"] - 0.08)
        tempo = 1.0
        if dur > slot:
            tempo = min(dur / slot, MAX_TEMPO)
            x = read_audio(p, tempo)
        fits = len(x) / SR <= room + 1e-3
        report["lines"].append({"i": i, "text": ln["text"], "dur": round(dur, 2), "slot": round(slot, 2),
                                "tempo": round(tempo, 3), "fits": fits})
        if not fits:
            report["too_long"].append(i)
        s = int(ln["start"] * SR)
        e = min(total, s + len(x))
        voice[s:e] += x[: e - s]
    json.dump(report, open(os.path.join(os.path.dirname(a.out) or ".", "mix_report.json"), "w"), indent=2)
    if report["too_long"]:
        print(json.dumps({"ok": False, "too_long": report["too_long"]}))
        sys.exit(3)
    # ducking
    env = smooth_env(voice, int(0.06 * SR))
    thr = max(1e-4, np.percentile(env[env > 0], 60) * 0.5) if np.any(env > 0) else 1.0
    duck = 1.0 - (1.0 - 10 ** (-a.duck_db / 20)) * np.clip(env / thr, 0, 1)
    duck = np.convolve(duck, np.ones(int(0.12 * SR)) / int(0.12 * SR), mode="same").astype(np.float32)
    vpk = np.max(np.abs(voice)) + 1e-6
    mix = bed * duck * 0.7 + voice / vpk * 0.8
    tmpwav = a.out + ".mix.f32"
    mix.astype(np.float32).tofile(tmpwav)
    tmp = a.out + ".tmp.mp4"
    # two-pass loudnorm: measure, then apply with measured values (lands within ~0.5 LU of -14)
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", tmpwav,
                           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    m = json.loads(meas[meas.rfind("{"):meas.rfind("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-f", "f32le", "-ar", str(SR), "-ac", "1",
                    "-i", tmpwav, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-af", ln, "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "128k",
                    # Instagram Reels rejects files whose index (moov) sits at the end: put it first
                    "-movflags", "+faststart", "-shortest", tmp], check=True)
    os.remove(tmpwav)
    os.replace(tmp, a.out)
    print(json.dumps({"ok": True, "out": a.out}))


if __name__ == "__main__":
    main()
