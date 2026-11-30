"""Narration -> one WAV per line with Kokoro (Apache-2.0, runs on CPU).

    python tts_kokoro.py --narration narration.json --voice am_michael --out OUT/lines
    python tts_kokoro.py --text-lines script_lines.json --voice am_michael --out OUT/lines   # list of strings

Writes line_00.wav, line_01.wav ... and durations.json.
Supports both the `kokoro` package (KPipeline) and `kokoro-onnx`. The server already has a Kokoro
environment (/opt/builtwhys-tools/kokoro-venv); run this file with that venv's python. If the server's
existing script (automation/pilots_3d/thermostat_audio_kokoro.py) loads Kokoro differently, adapt
`_load()` / `synth()` to match it -- the rest of the pipeline only needs WAV files.
"""
import argparse, json, os, wave
import numpy as np

MODEL_DIR = os.environ.get("BW_KOKORO_MODEL", "/opt/builtwhys-tools/kokoro-model")
_engine = None


def _load(voice):
    global _engine
    if _engine is not None:
        return _engine
    try:
        from kokoro import KPipeline  # type: ignore
        lang = "b" if voice.startswith("b") else "a"
        _engine = ("kpipe", KPipeline(lang_code=lang))
        return _engine
    except Exception:
        pass
    from kokoro_onnx import Kokoro  # type: ignore
    files = os.listdir(MODEL_DIR)
    model = next(os.path.join(MODEL_DIR, f) for f in files if f.endswith(".onnx"))
    voices = next(os.path.join(MODEL_DIR, f) for f in files if f.endswith((".bin", ".npz", ".json")) and "voice" in f)
    _engine = ("onnx", Kokoro(model, voices))
    return _engine


def synth(text, voice, speed=1.0):
    kind, eng = _load(voice)
    if kind == "kpipe":
        parts = [np.asarray(audio, dtype=np.float32) for _, _, audio in eng(text, voice=voice, speed=speed)]
        return np.concatenate(parts), 24000
    lang = "en-gb" if voice.startswith("b") else "en-us"
    samples, sr = eng.create(text, voice=voice, speed=speed, lang=lang)
    return np.asarray(samples, dtype=np.float32), sr


def trim(x, sr, thr=0.01):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(0.02 * sr))
    b = min(len(x), idx[-1] + int(0.08 * sr))
    return x[a:b]


def write_wav(path, x, sr):
    x = np.clip(x, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--narration")
    ap.add_argument("--text-lines")
    ap.add_argument("--voice", default=os.environ.get("BW_VOICE", "am_michael"))
    ap.add_argument("--speed", type=float, default=float(os.environ.get("BW_VOICE_SPEED", "1.0")))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.narration:
        lines = [x["text"] for x in json.load(open(a.narration))]
    else:
        lines = json.load(open(a.text_lines))
    os.makedirs(a.out, exist_ok=True)
    durs = []
    for i, text in enumerate(lines):
        x, sr = synth(text, a.voice, a.speed)
        x = trim(x, sr)
        write_wav(os.path.join(a.out, f"line_{i:02d}.wav"), x, sr)
        durs.append(round(len(x) / sr, 3))
    json.dump({"voice": a.voice, "speed": a.speed, "durations": durs},
              open(os.path.join(a.out, "durations.json"), "w"), indent=2)
    print(json.dumps({"lines": len(lines), "total_seconds": round(sum(durs), 2)}))


if __name__ == "__main__":
    main()
