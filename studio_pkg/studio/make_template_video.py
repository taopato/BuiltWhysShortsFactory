"""Template pipeline: render a voiced video from a TEMPLATE scene module with ZERO Claude API calls.

The scene module defines SCRIPT (chapters/lines/closer) and reads its timing from BW_TIMELINE.
Order: voice first (real durations) -> timeline -> picture -> mix.

    python make_template_video.py scenes/airplane_windows.py --out /data/storage/studio/jobs/aw-review
Env: BW_KOKORO_PY (python with kokoro-onnx), BW_VOICE (default am_michael).
Render runs through render_client/sandbox if available (scene code is ours, but keep one path).
"""
import argparse, importlib.util, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PY = sys.executable
KPY = os.environ.get("BW_KOKORO_PY", PY)


def load_script(scene):
    spec = importlib.util.spec_from_file_location("scene_mod_script", scene)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.SCRIPT


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("--out", required=True)
    ap.add_argument("--voice", default=os.environ.get("BW_VOICE", "am_michael"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sc = load_script(a.scene)
    json.dump(sc, open(os.path.join(a.out, "script.json"), "w"), indent=2)
    lines = [l for c in sc["chapters"] for l in c["lines"]] + [sc["closer"]["line"]]
    lt = os.path.join(a.out, "lines_text.json")
    json.dump(lines, open(lt, "w"))
    ld = os.path.join(a.out, "lines")
    subprocess.run([KPY, os.path.join(HERE, "tts_kokoro.py"), "--text-lines", lt, "--voice", a.voice, "--out", ld],
                   check=True)
    tl = os.path.join(a.out, "timeline.json")
    subprocess.run([PY, os.path.join(HERE, "timeline.py"), "--script", os.path.join(a.out, "script.json"),
                    "--durations", os.path.join(ld, "durations.json"), "--out", tl], check=True)
    env = dict(os.environ, BW_TIMELINE=tl)
    subprocess.run(["nice", "-n", "19", PY, os.path.join(HERE, "run_scene.py"), a.scene, "--out", a.out],
                   check=True, env=env)
    final = os.path.join(a.out, "final.mp4")
    subprocess.run([PY, os.path.join(HERE, "voice_mix.py"), "--video", os.path.join(a.out, "video_sfx.mp4"),
                    "--narration", os.path.join(a.out, "narration.json"), "--lines", ld, "--out", final], check=True)
    print(json.dumps({"ok": True, "final": final, "api_usd": 0}))


if __name__ == "__main__":
    main()
