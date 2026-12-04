"""Local preview (no API, no server): storyboard -> estimated timeline -> stills or silent mp4.

    python v2/preview_local.py v2/examples/elevator_brake.json --out OUT --stills auto
    python v2/preview_local.py v2/examples/elevator_brake.json --out OUT            # full silent render
Durations are estimated from word counts (0.36 s/word); the real pipeline uses the voice durations instead.
"""
import argparse, json, os, subprocess, sys
V2 = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(V2)
sys.path.insert(0, STUDIO)
import timeline  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stills")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sb = json.load(open(a.storyboard, encoding="utf-8"))
    script = {"topic_label": sb["topic_label"], "chapters": sb["chapters"],
              "closer": {"title": sb["closer"]["title"], "accent": sb["closer"]["accent"], "line": sb["closer"]["line"]}}
    lines = [l for c in sb["chapters"] for l in c["lines"]] + [sb["closer"]["line"]]
    durs = [round(0.3 + 0.36 * len(l.split()), 2) for l in lines]
    tl = timeline.build(script, durs)
    tlp = os.path.join(a.out, "timeline.json")
    json.dump(tl, open(tlp, "w"), indent=2)
    json.dump(sb, open(os.path.join(a.out, "storyboard.json"), "w"), indent=2)
    env = dict(os.environ, BW_TIMELINE=tlp, BW_STORYBOARD=os.path.join(a.out, "storyboard.json"))
    cmd = [sys.executable, os.path.join(STUDIO, "run_scene.py"), os.path.join(V2, "beats.py"), "--out", a.out]
    if a.stills:
        cmd += ["--stills", a.stills]
    subprocess.run(cmd, check=True, env=env)
    print(json.dumps({"duration": tl["duration"], "chapters": [c["t0"] for c in tl["chapters"]], "closer": tl["closer"]["t0"]}))


if __name__ == "__main__":
    main()
