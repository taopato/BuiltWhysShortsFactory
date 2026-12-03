"""Studio v2: topic -> voiced, auto-QA'd video. Typical API cost $0.02-0.04, hard cap $0.06 per video.

    python v2/pipeline_v2.py --topic "Why are airplane windows round?" --job JOBID
    python v2/pipeline_v2.py --storyboard sb.json --job JOBID      # skip the model entirely (cost $0)

Steps (resumable; each skips if its output exists):
  1 storyboard.json   Sonnet 5.5, effort low, no up-front thinking, cached catalog prompt     (~$0.015)
  2 validate          pure Python; one Sonnet repair call only if invalid                       (~$0.015 rare)
  3 factcheck.json    Haiku 5.5 on fetched public source excerpts; one repair + recheck if needed (~$0.001)
  4 lines/            Kokoro voice (local CPU)                                                   ($0)
  5 timeline.json     from real voice durations                                                  ($0)
  6 video_sfx.mp4     beats engine render (our code, no model-written code)                      ($0)
  7 final.mp4         voice mix, two-pass loudnorm -14 LUFS                                      ($0)
  8 auto_qa.json      measured quality gate                                                      ($0)
  -> status.json: ready_for_review | rejected_auto (with reasons) | waiting_budget | failed
"""
import argparse, datetime, ipaddress, json, os, re, socket, subprocess, sys, traceback, urllib.parse, urllib.request
from pathlib import Path

V2 = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(V2)
sys.path.insert(0, V2)
sys.path.insert(0, STUDIO)
import llm  # noqa: E402
import progress  # noqa: E402
from catalog import validate  # noqa: E402
import prompts as P  # noqa: E402

JOBS = os.environ.get("BW_JOBS_DIR", "/data/storage/studio/jobs")
KPY = os.environ.get("BW_KOKORO_PY", sys.executable)
PY = sys.executable


def status(job, state, **kw):
    p = os.path.join(job, "status.json")
    s = json.load(open(p)) if os.path.exists(p) else {}
    s.update(kw, state=state, updated=datetime.datetime.utcnow().isoformat() + "Z")
    json.dump(s, open(p, "w"), indent=2)
    print(json.dumps({"job": os.path.basename(job), "state": state, **{k: v for k, v in kw.items() if k != "trace"}}),
          flush=True)


def public_url(url):
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        for fam, _, _, _, addr in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(addr[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
    except OSError:
        return False
    return True


def excerpt(url, limit=2500):
    if not public_url(url):
        return "(skipped: not a public URL)"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 BuiltWhysFactCheck"})
        html = urllib.request.urlopen(req, timeout=15).read(600_000).decode("utf-8", "ignore")
        txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", txt))
        return txt[:limit]
    except Exception as e:
        return f"(could not fetch: {type(e).__name__})"


def lines_of(sb):
    return [l for c in sb["chapters"] for l in c["lines"]] + [sb["closer"]["line"]]


def step_storyboard(job, topic):
    p = os.path.join(job, "storyboard.json")
    if os.path.exists(p):
        return json.load(open(p))
    sb = llm.parse_json(llm.ask(P.STORYBOARD, f"Topic: {topic}", max_tokens=3200, job=job, step="storyboard"))
    if sb.get("error"):
        raise ValueError(f"model says topic does not fit the beats: {sb['error']}")
    probs = validate(sb)
    if probs:
        sb = llm.parse_json(llm.ask(P.REPAIR, json.dumps({"problems": probs, "storyboard": sb}), max_tokens=3200,
                                    job=job, step="repair"))
        probs = validate(sb)
        if probs:
            raise ValueError("storyboard invalid after repair: " + "; ".join(probs[:5]))
    if os.environ.get("BW_POOL_META"):  # measured demand from the topic pool travels with the video (ranking)
        try:
            sb["pool"] = json.loads(os.environ["BW_POOL_META"])
        except ValueError:
            pass
    json.dump(sb, open(p, "w"), indent=2)
    return sb


def step_factcheck(job, sb):
    p = os.path.join(job, "factcheck.json")
    if os.path.exists(p):
        return sb
    src = "\n\n".join(f"[{i + 1}] {c['source']}\n{excerpt(c['source'])}" for i, c in enumerate(sb.get("claims", [])[:3]))
    script = "\n".join(lines_of(sb)) + "\nCLAIMS: " + json.dumps(sb.get("claims", []))
    fc = llm.parse_json(llm.ask(P.FACTCHECK, f"SCRIPT:\n{script}\n\nSOURCES:\n{src}", model=llm.HAIKU, max_tokens=1500,
                                job=job, step="factcheck"))
    if not fc.get("ok"):
        sb = llm.parse_json(llm.ask(P.REPAIR, json.dumps({"problems": fc.get("issues", []), "storyboard": sb}),
                                    max_tokens=3200, job=job, step="fact_repair"))
        if validate(sb):
            raise ValueError("storyboard invalid after fact repair")
        fc = llm.parse_json(llm.ask(P.FACTCHECK, "SCRIPT:\n" + "\n".join(lines_of(sb)) + f"\n\nSOURCES:\n{src}",
                                    model=llm.HAIKU, max_tokens=1500, job=job, step="factcheck2"))
        if not fc.get("ok"):
            json.dump(fc, open(p + ".failed", "w"), indent=2)
            raise ValueError("fact-check failed twice")
        json.dump(sb, open(os.path.join(job, "storyboard.json"), "w"), indent=2)
    json.dump(fc, open(p, "w"), indent=2)
    return sb


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def write_layout_report(job, sb):
    """Measure the opening title against the 90 px side safe area (same fitting rule as bp.Story.overlay)."""
    from PIL import Image, ImageDraw
    from common import font
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    worst = None
    for ch in sb["chapters"]:
        fs = 92
        while d.textlength(ch["title"], font=font(fs, "Black")) > 900 and fs > 50:
            fs -= 4
        tw = d.textlength(ch["title"], font=font(fs, "Black"))
        row = {"left": round(540 - tw / 2), "right": round(540 + tw / 2), "font_size": fs, "text": ch["title"]}
        worst = worst if worst and worst["left"] <= row["left"] else row
        if ch is sb["chapters"][0]:
            first = row
    ok = worst["left"] >= 90
    Path(job, "final.brand-layout.json").write_text(json.dumps({
        "passed": ok, "left": first["left"], "right": first["right"], "safe_margin": 90, "line_count": 1,
        "font_size": first["font_size"], "narrowest_margin_left": worst["left"]}, indent=2), encoding="utf-8")


def produce(job, sb):
    ld = os.path.join(job, "lines")
    progress.step("voice")
    if not os.path.exists(os.path.join(ld, "durations.json")):
        lt = os.path.join(job, "lines_text.json")
        json.dump(lines_of(sb), open(lt, "w"))
        run([KPY, os.path.join(STUDIO, "tts_kokoro.py"), "--text-lines", lt, "--out", ld])
    tl = os.path.join(job, "timeline.json")
    progress.step("timeline")
    if not os.path.exists(tl):
        run([PY, os.path.join(STUDIO, "timeline.py"), "--script", os.path.join(job, "storyboard.json"),
             "--durations", os.path.join(ld, "durations.json"), "--out", tl])
    env = dict(os.environ, BW_TIMELINE=tl, BW_STORYBOARD=os.path.join(job, "storyboard.json"))
    preview = os.path.join(job, "preflight")
    progress.step("hook")
    run([PY, os.path.join(STUDIO, "run_scene.py"), os.path.join(V2, "beats.py"),
         "--out", preview, "--stills", "0,0.6,1.2,2.1"], env=env, timeout=90)
    from hook_qa import check_hook
    hook = check_hook(Path(preview) / "stills")
    Path(job, "hook_qa.json").write_text(json.dumps(hook, indent=2), encoding="utf-8")
    if hook["issues"]:
        status(job, "rejected_auto", reasons=hook["issues"], api_usd=round(llm.spent(job)["video"], 4))
        progress.finish("rejected_auto", "; ".join(map(str, hook["issues"])))
        return None
    progress.step("render")
    if not os.path.exists(os.path.join(job, "video_sfx.mp4")):
        env["BW_PROGRESS_FILE"] = os.path.join(job, "render_progress.json")
        run(["nice", "-n", "19", PY, os.path.join(STUDIO, "run_scene.py"), os.path.join(V2, "beats.py"), "--out", job],
            env=env, timeout=1800)
    final = os.path.join(job, "final.mp4")
    progress.step("mix")
    if not os.path.exists(final):
        run([PY, os.path.join(STUDIO, "voice_mix.py"), "--video", os.path.join(job, "video_sfx.mp4"),
             "--narration", os.path.join(job, "narration.json"), "--lines", ld, "--out", final])
    return final


def main():
    ap = argparse.ArgumentParser()
    inputs = ap.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--topic")
    inputs.add_argument("--storyboard")
    inputs.add_argument("--next-local", action="store_true", help="Select an unused local template; no API")
    ap.add_argument("--allow-paid-api", action="store_true")
    ap.add_argument("--job")
    a = ap.parse_args()
    if a.topic and not a.allow_paid_api:
        ap.error("--topic requires --allow-paid-api; use a local storyboard for zero API cost")
    if a.next_local:
        from local_catalog import choose
        entry = choose(Path(JOBS))
        if not entry:
            print(json.dumps({"state": "idle", "reason": "no unused local templates"}))
            return
        a.job, a.storyboard = entry[0], str(Path(V2, "examples", entry[1]))
    jid = a.job or datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    job = os.path.join(JOBS, jid)
    os.makedirs(job, exist_ok=True)
    prev = json.loads(Path(job, "status.json").read_text(encoding="utf-8")) if Path(job, "status.json").exists() else {}
    title = (a.topic or "").splitlines()[0] if a.topic else ""
    if a.storyboard:
        try:
            title = json.loads(Path(a.storyboard).read_text(encoding="utf-8")).get("metadata", {}).get("title", "")
        except (OSError, ValueError):
            pass
    progress.begin(job, title, "revision" if prev.get("revision_of") else "new")
    progress.step("script")
    try:
        if a.storyboard:
            sb = json.loads(Path(a.storyboard).read_text(encoding="utf-8"))
            probs = validate(sb)
            if probs:
                raise ValueError("; ".join(probs))
            cached = Path(job, "storyboard.json")
            if cached.exists() and json.loads(cached.read_text(encoding="utf-8")) != sb:
                raise ValueError("job already belongs to a different storyboard; use a new job id")
            json.dump(sb, open(os.path.join(job, "storyboard.json"), "w"), indent=2)
            json.dump({"ok": True, "note": "hand-made storyboard"}, open(os.path.join(job, "factcheck.json"), "w"))
        else:
            status(job, "started", topic=a.topic)
            sb = step_storyboard(job, a.topic)
            sb = step_factcheck(job, sb)
        status(job, "script_ok")
        final = produce(job, sb)
        if not final:
            return
        write_layout_report(job, sb)
        progress.step("qa")
        qa_path = Path(job, "auto_qa.json")
        qa_path.unlink(missing_ok=True)
        qa = subprocess.run([PY, os.path.join(V2, "auto_qa.py"), job],
                            capture_output=True, text=True, timeout=180)
        if qa.returncode not in (0, 4) or not qa_path.is_file():
            raise RuntimeError("final quality check did not complete")
        res = json.loads(qa_path.read_text(encoding="utf-8"))
        if res.get("pass") is not (qa.returncode == 0):
            raise RuntimeError("final quality report does not match checker exit code")
        cost = llm.spent(job)["video"]
        json.dump(sb.get("metadata", {}), open(os.path.join(job, "metadata.json"), "w"), indent=2)
        if res["pass"]:
            status(job, "ready_for_review", final=final, api_usd=round(cost, 4), title=sb["metadata"]["title"])
            progress.finish("ready_for_review")
        else:
            status(job, "rejected_auto", reasons=res["issues"], api_usd=round(cost, 4))
            progress.finish("rejected_auto", "; ".join(map(str, res["issues"])))
    except llm.BudgetStop as e:
        status(job, "waiting_budget", reason=str(e))
        progress.finish("waiting_budget", str(e))
    except Exception as e:
        status(job, "failed", reason=str(e)[:500], trace=traceback.format_exc()[-2500:])
        progress.finish("failed", str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
