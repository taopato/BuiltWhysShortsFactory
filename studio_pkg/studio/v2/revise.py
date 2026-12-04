"""Owner revision -> new version of a studio video. One Sonnet call (~$0.02), one Haiku fact check (~$0.001).

The Control Center bridge (automation/studio_ingest.py) writes  <studio>/revisions/<rev_id>.json :
    {"rev_id": "...", "parent_job": "<studio job folder>", "type": "visuals|hook|script|voice|subtitles|metadata|full",
     "note": "owner's words", "state": "queued"}
This module rewrites the storyboard inside what the beat library can draw, renders it as a NEW studio job
("<parent>-r<N>", status.json carries revision_of so it is not ingested as a separate video) and sets
state to done | needs_developer | failed. The bridge then attaches the result to the revision row.

needs_developer = the owner asked for a picture the library cannot draw (e.g. "the key looks ugly").
That is reported honestly instead of pretending: it needs new drawing code, not another model call.
"""
import json, os, subprocess, sys, traceback
from pathlib import Path

V2 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, V2)
import llm  # noqa: E402
from catalog import CATALOG, validate  # noqa: E402
import prompts as P  # noqa: E402

STUDIO = os.environ.get("BW_STUDIO_DIR", "/data/storage/studio")
JOBS = os.environ.get("BW_JOBS_DIR", os.path.join(STUDIO, "jobs"))
REV = os.path.join(STUDIO, "revisions")

REVISE = """You revise ONE storyboard of BuiltWhys (English YouTube Shorts: why everyday things are built the way they
are) after the channel owner watched the video. The owner wrote the note in Turkish or English.
You may change: narration lines, chapter titles/chips/accents, beat parameters, which beats are used and their order
(ONLY beats of the storyboard's family plus stat/year), the closer, metadata, and voice_speed (0.9-1.15).
You may NOT invent new kinds of pictures: the renderer only draws the beats in the catalog below.
If the request needs a picture the catalog cannot draw (new object, nicer drawing style, 3D, real footage...),
return feasible=false and in "reason" say in ONE short Turkish sentence what new drawing would be needed.
Keep facts true and keep the claims list (you may drop a claim you no longer use; keep >= 2 distinct sources,
preferably en.wikipedia.org pages that the fact-checker can download).
Rules: 85-105 words (hard limit 108), sentences <= 16 words, titles <= 22 chars ALL CAPS, 4-7 chapters, first chapter keeps the
family's opening beat. Change only what the note asks for; keep everything else identical.

""" + CATALOG + """
Output ONLY JSON: {"feasible": true|false, "reason": "", "changed": "one Turkish sentence: what you changed",
 "voice_speed": null|number, "storyboard": {...full storyboard...}}"""


def _load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _save(p, data):
    tmp = Path(str(p) + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def next_job_name(parent):
    n = 1
    while os.path.exists(os.path.join(JOBS, f"{parent}-r{n}")):
        n += 1
    return f"{parent}-r{n}"


def propose(rev, sb):
    """Model step, kept separate so tests can replace it."""
    user = json.dumps({"revision_type": rev["type"], "owner_note": rev.get("note", ""), "storyboard": sb},
                      ensure_ascii=False)
    out = llm.parse_json(llm.ask(REVISE, user, max_tokens=2600, job=rev["rev_id"], step="revise"))
    new = out.get("storyboard") or {}
    if out.get("feasible", True) and validate(new):
        fixed = llm.parse_json(llm.ask(P.REPAIR, json.dumps({"problems": validate(new), "storyboard": new}),
                                       max_tokens=2600, job=rev["rev_id"], step="revise_repair"))
        out["storyboard"] = fixed
    return out


def render(job_dir, sb, voice_speed=None):
    """Fact-check the new lines, then the normal zero-API pipeline renders it."""
    import pipeline_v2 as PV
    os.makedirs(job_dir, exist_ok=True)
    sb = PV.step_factcheck(job_dir, sb)
    fc = _load(os.path.join(job_dir, "factcheck.json"))
    sb_path = os.path.join(job_dir, "revised_storyboard.json")
    _save(sb_path, sb)
    env = dict(os.environ)
    if voice_speed:
        env["BW_VOICE_SPEED"] = str(max(0.9, min(1.15, float(voice_speed))))
    r = subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--storyboard", sb_path,
                        "--job", os.path.basename(job_dir)], env=env, timeout=2400)
    _save(os.path.join(job_dir, "factcheck.json"), fc)  # the pipeline writes a "hand-made" note; keep the real check
    return r.returncode, _load(os.path.join(job_dir, "status.json"))


def run(rev_path, propose_fn=propose, render_fn=render):
    rev = _load(rev_path)
    if rev.get("state") != "queued":
        return rev
    rev["state"] = "working"
    _save(rev_path, rev)
    try:
        parent_sb = _load(os.path.join(JOBS, rev["parent_job"], "storyboard.json"))
        out = propose_fn(rev, parent_sb)
        if not out.get("feasible", True):
            rev.update(state="needs_developer", reason=out.get("reason") or "Bu istek yeni çizim kodu gerektiriyor.")
            return rev
        sb = out["storyboard"]
        problems = validate(sb)
        if problems:
            rev.update(state="failed", reason="Düzeltilmiş senaryo kurallara uymadı: " + "; ".join(problems[:3]))
            return rev
        name = next_job_name(rev["parent_job"])
        job_dir = os.path.join(JOBS, name)
        os.makedirs(job_dir, exist_ok=True)
        _save(os.path.join(job_dir, "status.json"), {"state": "started", "revision_of": rev["rev_id"]})
        code, st = render_fn(job_dir, sb, out.get("voice_speed"))
        if st.get("state") == "ready_for_review":
            rev.update(state="done", job=name, changed=out.get("changed", ""))
        else:
            rev.update(state="failed", job=name,
                       reason="Yeni sürüm kalite kontrolünden geçmedi: " + "; ".join(map(str, st.get("reasons", [st.get("reason", "")])))[:300])
    except llm.BudgetStop as e:
        rev.update(state="queued", waiting=str(e))  # retried when budget allows
    except Exception as e:
        rev.update(state="failed", reason=f"{type(e).__name__}: {e}"[:300], trace=traceback.format_exc()[-1500:])
    finally:
        rev["spent_usd"] = round(llm.spent(rev["rev_id"])["video"], 4)
        _save(rev_path, rev)
    return rev


def pending():
    if not os.path.isdir(REV):
        return []
    out = []
    for f in sorted(os.listdir(REV)):
        if f.endswith(".json"):
            try:
                if _load(os.path.join(REV, f)).get("state") == "queued":
                    out.append(os.path.join(REV, f))
            except ValueError:
                continue
    return out


if __name__ == "__main__":
    for p in pending():
        print(json.dumps(run(p), ensure_ascii=False)[:400], flush=True)
