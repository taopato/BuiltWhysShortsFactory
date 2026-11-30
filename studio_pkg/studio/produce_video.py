"""End-to-end: topic -> finished, voiced, QA'd video in a job folder (status ready_for_review / needs_human).

    python produce_video.py --topic "What happens if an elevator cable snaps?" [--format inside] [--job ID]

Voice first, picture second: the narration is synthesized before the animation is written, so the
animation is timed to the real voice (no stretching, no cut-off lines).

Env (see claude_api.py too):
  BW_JOBS_DIR      default /opt/builtwhys/storage/studio/jobs
  BW_KOKORO_PY     python of the Kokoro venv, default /opt/builtwhys-tools/kokoro-venv/bin/python
  BW_VOICE         default am_michael
Steps are idempotent: re-running a job skips steps whose output already exists.
"""
import argparse, datetime, json, os, re, subprocess, sys, time, traceback, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude_api as C  # noqa: E402

JOBS = os.environ.get("BW_JOBS_DIR", "/opt/builtwhys/storage/studio/jobs")
KPY = os.environ.get("BW_KOKORO_PY", "/opt/builtwhys-tools/kokoro-venv/bin/python")
PY = sys.executable
EXAMPLES = [os.path.join(HERE, "scenes", f) for f in ("elevator_cable_snaps.py", "tire_grooves.py")]


def status(job, state, **kw):
    p = os.path.join(job, "status.json")
    s = json.load(open(p)) if os.path.exists(p) else {}
    s.update(kw)
    s["state"] = state
    s["updated"] = datetime.datetime.utcnow().isoformat() + "Z"
    json.dump(s, open(p, "w"), indent=2)
    print(f"[{os.path.basename(job)}] {state} {kw if kw else ''}", flush=True)


def fetch_text(url, limit=6000):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BuiltWhysFactCheck"})
        html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
        txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
        txt = re.sub(r"<[^>]+>", " ", txt)
        return re.sub(r"\s+", " ", txt)[:limit]
    except Exception as e:
        return f"(could not fetch: {e})"


def step_script(job, topic, fmt):
    p = os.path.join(job, "script.json")
    if os.path.exists(p):
        return json.load(open(p))
    ask = f"Topic: {topic}\nPreferred format: {fmt or 'any'}\nWrite the script."
    for attempt in range(3):
        sc = C.parse_json(C.call(C.prompt("script_writer.md"), ask, job=job, step="script"))
        sources = "\n\n".join(f"SOURCE {i + 1} {c['source']}\n{fetch_text(c['source'])}"
                              for i, c in enumerate(sc.get("claims", [])[:6]))
        fc = C.parse_json(C.call(C.prompt("fact_checker.md"),
                                 f"SCRIPT:\n{json.dumps(sc, indent=1)}\n\nSOURCE TEXTS:\n{sources}",
                                 job=job, step="factcheck"))
        json.dump(fc, open(os.path.join(job, f"factcheck_{attempt}.json"), "w"), indent=2)
        if fc.get("ok") and fc.get("risk") != "high":
            json.dump(sc, open(p, "w"), indent=2)
            return sc
        ask = (f"Topic: {topic}\nPrevious script:\n{json.dumps(sc)}\n\nFact-check issues to fix:\n"
               f"{json.dumps(fc.get('issues', []))}\nRewrite the script fixing every issue.")
    raise RuntimeError("script failed fact-check 3 times")


def all_lines(sc):
    return [l for ch in sc["chapters"] for l in ch["lines"]] + [sc["closer"]["line"]]


def step_voice(job, sc):
    ld = os.path.join(job, "lines")
    if os.path.exists(os.path.join(ld, "durations.json")):
        return
    tl = os.path.join(job, "lines_text.json")
    json.dump(all_lines(sc), open(tl, "w"))
    subprocess.run([KPY, os.path.join(HERE, "tts_kokoro.py"), "--text-lines", tl, "--out", ld], check=True)


def step_timeline(job):
    out = os.path.join(job, "timeline.json")
    if not os.path.exists(out):
        subprocess.run([PY, os.path.join(HERE, "timeline.py"), "--script", os.path.join(job, "script.json"),
                        "--durations", os.path.join(job, "lines", "durations.json"), "--out", out], check=True)
    return json.load(open(out))


def run_stills(job, scene):
    env = dict(os.environ, BW_TIMELINE=os.path.join(job, "timeline.json"))
    r = subprocess.run([PY, os.path.join(HERE, "run_scene.py"), scene, "--out", job, "--stills", "auto"],
                       capture_output=True, text=True, env=env, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr)[-4000:]


def narration_at(tl, t):
    for l in tl["lines"]:
        if l["start"] <= t <= l["end"] + 0.3:
            return l["text"]
    return ""


def step_scene(job, sc, tl):
    scene = os.path.join(job, "scene.py")
    if os.path.exists(os.path.join(job, "qa.json")) and json.load(open(os.path.join(job, "qa.json"))).get("pass"):
        return scene
    examples = "\n\n".join(f"### EXAMPLE MODULE {os.path.basename(e)} (older version: hard-coded timings; "
                           f"you must use Story.from_timeline instead)\n{open(e).read()}" for e in EXAMPLES)
    system = C.prompt("scene_author.md") + "\n\n" + examples
    ask = f"SCRIPT:\n{json.dumps(sc, indent=1)}\n\nTIMELINE:\n{json.dumps(tl, indent=1)}\n\nWrite the module."
    code = C.strip_code(C.call(system, ask, max_tokens=16000, job=job, step="scene"))
    for fix in range(6):
        open(scene, "w").write(code)
        ok, log = run_stills(job, scene)
        if not ok:
            code = C.strip_code(C.call(system, f"{ask}\n\nYOUR MODULE:\n{code}\n\nIT CRASHED:\n{log}\n"
                                                f"Return the full corrected module.", max_tokens=16000,
                                       job=job, step="scene_fix"))
            continue
        sd = os.path.join(job, "stills")
        content = []
        for f in sorted(os.listdir(sd)):
            t = float(f[1:-4])
            content.append({"type": "text", "text": f"t={t:.2f}s  narration: \"{narration_at(tl, t)}\""})
            content.append(C.image_block(os.path.join(sd, f)))
        qa = C.parse_json(C.call(C.prompt("qa_vision.md"), content, max_tokens=3000, job=job, step="qa"))
        json.dump(qa, open(os.path.join(job, "qa.json"), "w"), indent=2)
        if qa.get("pass"):
            return scene
        if fix >= 3:
            break
        code = C.strip_code(C.call(system, f"{ask}\n\nYOUR MODULE:\n{code}\n\nVISUAL QA FOUND:\n"
                                            f"{json.dumps(qa['issues'])}\nReturn the full corrected module.",
                                   max_tokens=16000, job=job, step="scene_fix"))
        for f in os.listdir(os.path.join(job, "stills")):
            os.remove(os.path.join(job, "stills", f))
    return None


def step_render(job, scene):
    final = os.path.join(job, "final.mp4")
    if os.path.exists(final):
        return final
    env = dict(os.environ, BW_TIMELINE=os.path.join(job, "timeline.json"))
    subprocess.run(["nice", "-n", "19", PY, os.path.join(HERE, "run_scene.py"), scene, "--out", job],
                   check=True, env=env)
    subprocess.run([PY, os.path.join(HERE, "voice_mix.py"), "--video", os.path.join(job, "video_sfx.mp4"),
                    "--narration", os.path.join(job, "narration.json"), "--lines", os.path.join(job, "lines"),
                    "--out", final], check=True)
    return final


def tech_check(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,duration",
                        "-of", "json", path], capture_output=True, text=True, check=True)
    st = json.loads(r.stdout)["streams"]
    v = next(s for s in st if s["codec_type"] == "video")
    a = [s for s in st if s["codec_type"] == "audio"]
    dur = float(v.get("duration", 0))
    problems = []
    if (v["width"], v["height"]) != (1080, 1920):
        problems.append("resolution")
    if not a:
        problems.append("no audio")
    if not (15 <= dur <= 175):
        problems.append(f"duration {dur:.1f}s")
    return problems, dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--format", default="")
    ap.add_argument("--job")
    a = ap.parse_args()
    jid = a.job or datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    job = os.path.join(JOBS, jid)
    os.makedirs(job, exist_ok=True)
    status(job, "started", topic=a.topic)
    try:
        sc = step_script(job, a.topic, a.format)
        status(job, "script_ok")
        step_voice(job, sc)
        tl = step_timeline(job)
        status(job, "voiced", duration=tl["duration"])
        scene = step_scene(job, sc, tl)
        if not scene:
            status(job, "needs_human", reason="visual QA failed after fixes")
            return
        final = step_render(job, scene)
        problems, dur = tech_check(final)
        if problems:
            status(job, "needs_human", reason=", ".join(problems))
            return
        meta = C.parse_json(C.call(C.prompt("metadata.md"), json.dumps(sc), model=C.LIGHT, max_tokens=1500,
                                   job=job, step="metadata"))
        json.dump(meta, open(os.path.join(job, "metadata.json"), "w"), indent=2)
        cost = sum(json.loads(l)["usd"] for l in open(C.LOG) if json.loads(l).get("job") == job)
        status(job, "ready_for_review", final=final, duration=dur, title=meta["title"], api_usd=round(cost, 3))
    except C.BudgetExceeded as e:
        status(job, "waiting_budget", reason=str(e))
    except Exception as e:
        status(job, "failed", reason=str(e), trace=traceback.format_exc()[-3000:])
        raise


if __name__ == "__main__":
    main()
