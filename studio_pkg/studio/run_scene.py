"""Render a BuiltWhys scene module.

A scene module (see scenes/*.py) must define:
    DUR: float                      total length in seconds
    story: bp.Story                 chapters, narration lines, closer
    frame(t) -> PIL.Image           scene at SS scale (camera applied)
    post(img, t) -> PIL.Image       1x post-processing + story.overlay(...)
    audio(path)                     writes the sound-effects bed (wav)

Usage:
    python run_scene.py scenes/x.py --out OUT --stills auto      # fast QA stills only
    python run_scene.py scenes/x.py --out OUT                    # full render
Outputs in OUT: video_sfx.mp4 (picture + SFX), sfx.wav, narration.json, stills/*.jpg
"""
import argparse, importlib.util, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import render, still, mux  # noqa: E402


def load(path):
    spec = importlib.util.spec_from_file_location("scene_mod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("DUR", "story", "frame", "post", "audio"):
        if not hasattr(mod, name):
            raise SystemExit(f"scene module missing `{name}`")
    return mod


def qa_times(mod):
    s = mod.story
    ts = []
    marks = [c[0] for c in s.chapters] + ([s.closer[0]] if s.closer else []) + [mod.DUR]
    for a, b in zip(marks, marks[1:]):
        ts += [a + (b - a) * 0.35, a + (b - a) * 0.8]
    return [round(min(t, mod.DUR - 0.5), 2) for t in ts]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stills", help="'auto' or comma-separated seconds; renders stills only")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    mod = load(a.scene)
    json.dump([{"start": s0, "end": s1, "text": tx} for s0, s1, tx in mod.story.lines],
              open(os.path.join(a.out, "narration.json"), "w"), indent=2)
    if a.stills:
        sd = os.path.join(a.out, "stills")
        os.makedirs(sd, exist_ok=True)
        ts = qa_times(mod) if a.stills == "auto" else [float(x) for x in a.stills.split(",")]
        for t in ts:
            still(os.path.join(sd, f"t{t:06.2f}.jpg"), t, mod.frame, None, mod.post)
        print(json.dumps({"stills": sorted(os.listdir(sd))}))
        return
    t0 = time.time()
    v = os.path.join(a.out, "video_silent.mp4")
    render(v, mod.DUR, mod.frame, None, mod.post)
    w = os.path.join(a.out, "sfx.wav")
    mod.audio(w)
    mux(v, w, os.path.join(a.out, "video_sfx.mp4"))
    os.remove(v)
    print(json.dumps({"ok": True, "seconds": round(time.time() - t0, 1), "duration": mod.DUR}))


if __name__ == "__main__":
    main()
