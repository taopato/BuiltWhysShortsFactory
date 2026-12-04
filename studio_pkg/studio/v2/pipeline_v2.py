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
import argparse, copy, datetime, json, os, re, subprocess, sys, traceback
from pathlib import Path

V2 = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(V2)
sys.path.insert(0, V2)
sys.path.insert(0, STUDIO)
import llm  # noqa: E402
import progress  # noqa: E402
from sandbox import fetch_public  # noqa: E402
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


def excerpt(url, limit=2500):
    try:
        raw = fetch_public(url, {"User-Agent": "Mozilla/5.0 BuiltWhysFactCheck"}, timeout=15, max_bytes=600_000)
        if raw.startswith((b"%PDF-", b"PK\x03\x04")):
            return "(skipped: source requires document extraction)"
        html = raw.decode("utf-8", "ignore")
        txt = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
        txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", txt))
        return txt[:limit]
    except Exception as e:
        return f"(could not fetch: {type(e).__name__})"


def lines_of(sb):
    return [l for c in sb["chapters"] for l in c["lines"]] + [sb["closer"]["line"]]


def unwrap(sb, depth=3):
    """Models sometimes wrap the storyboard: {"storyboard": {...}} or {"topic": ..., "result": {"storyboard": {...}}}."""
    if not isinstance(sb, dict) or "chapters" in sb or depth == 0:
        return sb
    found = [unwrap(v, depth - 1) for v in sb.values() if isinstance(v, dict)]
    found = [f for f in found if isinstance(f, dict) and "chapters" in f]
    return found[0] if len(found) == 1 else sb


def _model_json(job, step, text):
    """Parse model JSON; keep the raw text next to the job so a failure can be diagnosed, not guessed."""
    Path(job, f"raw_{step}.txt").write_text(text, encoding="utf-8")
    return unwrap(llm.parse_json(text))


def step_storyboard(job, topic):
    p = os.path.join(job, "storyboard.json")
    if os.path.exists(p):
        return json.load(open(p))
    sb = _model_json(job, "storyboard", llm.ask(P.STORYBOARD, f"Topic: {topic}", max_tokens=3200, job=job,
                                                 step="storyboard"))
    if sb.get("error"):
        raise ValueError(f"model says topic does not fit the beats: {sb['error']}")
    probs = validate(sb)
    if probs:
        sb = _model_json(job, "repair", llm.ask(P.REPAIR, json.dumps({"problems": probs, "storyboard": sb}),
                                                 max_tokens=3200, job=job, step="repair"))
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
        if json.loads(Path(p).read_text(encoding="utf-8")).get("ok") is True:
            return sb
        raise ValueError("cached fact-check did not pass")

    urls = list(dict.fromkeys(c["source"] for c in sb.get("claims", []) if c.get("source")))
    sources = [(url, excerpt(url)) for url in urls[:3]]
    available = [(url, body) for url, body in sources
                 if len(body.split()) >= 20 and not body.startswith(("(could not", "(skipped"))]
    if len(available) < 2:
        report = {"ok": False, "reason": "fewer than two readable source excerpts",
                  "source_count": len(available)}
        Path(p + ".failed").write_text(json.dumps(report, indent=2), encoding="utf-8")
        raise ValueError(report["reason"])
    src = "\n\n".join(f"{url}\n{body}" for url, body in available)

    def check(candidate, step):
        payload = {"lines": dict(enumerate(lines_of(candidate))), "claims": candidate["claims"],
                   "visuals": [ch["beat"] for ch in candidate["chapters"]]}
        return llm.parse_json(llm.ask(P.FACTCHECK_PATCH, f"SCRIPT:\n{json.dumps(payload)}\n\nSOURCES:\n{src}",
                                    model=llm.HAIKU, max_tokens=1500, job=job, step=step))

    def diagnostic(filename, value):
        Path(job, filename).write_text(json.dumps(value, indent=2), encoding="utf-8")

    fc = check(sb, "factcheck")
    diagnostic("factcheck.first.json", fc)
    if fc.get("ok") is not True:
        try:
            revised = apply_narration_edits(sb, fc.get("edits"))
        except ValueError as exc:
            diagnostic("factcheck.json.failed", {"ok": False, "reason": str(exc), "review": fc})
            raise
        fc = check(revised, "factcheck2")
        if fc.get("ok") is not True:
            diagnostic("factcheck.json.failed", fc)
            raise ValueError("fact-check failed after one narration patch")
        sb = revised
        diagnostic("storyboard.json", sb)
    diagnostic("factcheck.json", fc)
    return sb


def apply_narration_edits(sb, edits):
    """Accept only bounded edits to existing narration; preserve scene positions and claims."""
    if not isinstance(edits, list) or not 1 <= len(edits) <= 3:
        raise ValueError("fact-check requires more than a bounded narration correction")
    candidate = copy.deepcopy(sb)
    refs = [(ch["lines"], i) for ch in candidate["chapters"] for i in range(len(ch["lines"]))]
    refs.append((candidate["closer"], "line"))
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"index", "text"}:
            raise ValueError("invalid fact-check edit shape")
        i, line = edit["index"], edit["text"]
        if type(i) is not int or not 0 <= i < len(refs) or i in seen:
            raise ValueError("invalid or repeated narration index")
        if not isinstance(line, str) or not line.strip() or len(line) > 250 or "\n" in line:
            raise ValueError("invalid narration replacement")
        target, key = refs[i]
        target[key] = line.strip()
        seen.add(i)
    problems = validate(candidate)
    if problems:
        raise ValueError("invalid narration patch: " + "; ".join(problems[:4]))
    return candidate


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
    import custom_families
    import sandbox
    custom = custom_families.files_for(sb.get("family"))  # owner drawing: render only inside the sandbox
    progress.step("hook")
    if custom:
        ok, log = sandbox.run_beats(job, os.path.join(job, "storyboard.json"), tl, custom, stills="0,0.6,1.2,2.1",
                                    stills_dir=preview, timeout=180)
        if not ok:
            raise RuntimeError("owner drawing failed in hook preview: " + log[-800:])
    else:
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
        if custom:
            ok, log = sandbox.run_beats(job, os.path.join(job, "storyboard.json"), tl, custom, timeout=1800)
            if not ok:
                raise RuntimeError("owner drawing failed while rendering: " + log[-800:])
        else:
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
