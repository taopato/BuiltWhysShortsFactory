"""Automatic quality gate -- no API, no human. Measures the finished video and returns pass/fail + reasons.

Checks
  format      1080x1920, ~30 fps, 30-70 s, audio present
  loudness    integrated -15.5..-12.5 LUFS, true peak < -1.0 dBTP
  hook        frame 0 not dark; something changes within the first 1.2 s
  motion      no stretch > 1.6 s where the picture is frozen (closer excluded)
  coverage    the drawing fills enough of the action zone (y 450-1300) in every chapter
  narration   mix_report has no line that did not fit
    python auto_qa.py JOB_DIR   -> writes JOB_DIR/auto_qa.json, exit 0 pass / 4 fail
"""
import json, os, re, subprocess, sys
import numpy as np

W, H = 108, 192  # analysis resolution (1/10)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def loudness(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", s)
    p = re.search(r"Peak:\s+(-?[\d.]+) dBFS", s)
    return (float(i.group(1)) if i else None), (float(p.group(1)) if p else None)


def frames(path, fps=4):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={W}:{H},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)


def run(job):
    final = os.path.join(job, "final.mp4")
    tl = json.load(open(os.path.join(job, "timeline.json")))
    issues = []
    info = probe(final)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    dur = float(info["format"]["duration"])
    if (v["width"], v["height"]) != (1080, 1920):
        issues.append("resolution")
    num, den = map(int, v["r_frame_rate"].split("/"))
    if abs(num / den - 30) > 0.5:
        issues.append("fps")
    if not any(s["codec_type"] == "audio" for s in info["streams"]):
        issues.append("no audio")
    if not (30 <= dur <= 70):
        issues.append(f"duration {dur:.1f}s")
    li, tp = loudness(final)
    if li is None or not (-15.5 <= li <= -12.5):
        issues.append(f"loudness {li}")
    if tp is not None and tp > -1.0:
        issues.append(f"true peak {tp}")
    rep = os.path.join(job, "mix_report.json")
    if os.path.exists(rep) and json.load(open(rep)).get("too_long"):
        issues.append("narration line did not fit")
    F = frames(final)
    fps = 4
    zone = F[:, 45:130, :]  # y 450-1300
    bg = np.median(zone, axis=0)
    # hook
    if F[0].mean() < 8:
        issues.append("first frame too dark")
    early = np.abs(F[1:5] - F[0]).mean() if len(F) > 5 else 0
    if early < 0.6:
        issues.append("nothing moves in the first second")
    # motion (exclude closer)
    end_t = tl["closer"]["t0"] if tl.get("closer") else dur
    d = np.abs(np.diff(F, axis=0)).mean(axis=(1, 2))
    still = 0
    worst = 0
    for i, x in enumerate(d):
        if i / fps >= end_t:
            break
        still = still + 1 if x < 0.15 else 0
        worst = max(worst, still)
    if worst / fps > 1.6:
        issues.append(f"frozen picture for {worst / fps:.1f}s")
    # coverage per chapter (bright-line pixels in the action zone)
    marks = [c["t0"] for c in tl["chapters"]] + [end_t]
    cov = []
    for a, b in zip(marks, marks[1:]):
        k = int(((a + b) / 2) * fps)
        if k < len(F):
            z = F[k, 45:130, :]
            cov.append(float((z > z.mean() + 25).mean()))
    if cov and min(cov) < 0.012:
        issues.append(f"thin picture in chapter {int(np.argmin(cov))} ({min(cov):.3f})")
    res = {"pass": not issues, "issues": issues, "duration": round(dur, 1), "lufs": li, "true_peak": tp,
           "coverage": [round(c, 3) for c in cov], "early_motion": round(float(early), 2), "longest_still_s": worst / fps}
    json.dump(res, open(os.path.join(job, "auto_qa.json"), "w"), indent=2)
    return res


if __name__ == "__main__":
    r = run(sys.argv[1])
    print(json.dumps(r))
    sys.exit(0 if r["pass"] else 4)
