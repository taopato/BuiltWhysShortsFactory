"""One-off repair (2026-12-04): re-render owner-drawing videos that opened on another topic's shared "hook" scene.

Reuses the cached storyboard, fact-check, voice and timeline, so it costs $0: only the picture is drawn again.
Run inside the studio-worker container:  python v2/rerender_openings.py JOB [JOB ...]
Writes rerender_openings.json in each job so the ingest side can refresh the existing Control Center row.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

V2 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, V2)
import custom_families  # noqa: E402

JOBS = os.environ.get("BW_STUDIO_JOBS", "/data/storage/studio/jobs")
HOOK_ALIAS = {"table_saw", "pressure_cooker", "guardrail"}  # the topics whose own scene IS the shared hook
DERIVED = ["preflight", "render", "video_sfx.mp4", "final.mp4", "render_progress.json", "hook_qa.json",
           "auto_qa.json", "viral.json", "ingest_rejected.json", "thumbnail.jpg"]


def repair(name, shots=False):
    """shots=True (--shots): also re-render when only the shot variety is missing (custom_families.vary_shots)."""
    job = Path(JOBS, name)
    sb = json.loads((job / "storyboard.json").read_text(encoding="utf-8"))
    if not custom_families.files_for(sb.get("family")):
        return "skip: not an owner drawing"
    opened = custom_families.own_opening(sb)
    varied = custom_families.vary_shots(sb)
    main = sb["chapters"][0]["beat"]["mode"]
    if not (opened or (shots and varied)):
        return "skip: already opens on its own scene" + (" with varied shots" if shots else "")
    if not shots and main in HOOK_ALIAS:
        return f"skip: {main} is the shared opening scene itself"
    # the ingest side refreshes the row when the new marker appears at the end; drop the old pair so it neither
    # refreshes mid-render nor thinks this job is already done
    for m in ("rerender_openings.json", "rerender_refreshed.json"):
        (job / m).unlink(missing_ok=True)
    prev = json.loads((job / "status.json").read_text(encoding="utf-8"))
    (job / "storyboard.json").write_text(json.dumps(sb, indent=2), encoding="utf-8")
    for d in DERIVED:
        p = job / d
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    topic = prev.get("topic") or sb.get("metadata", {}).get("title", name)
    subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--topic", topic, "--allow-paid-api",
                    "--job", name], check=False)
    now = json.loads((job / "status.json").read_text(encoding="utf-8"))
    (job / "rerender_openings.json").write_text(json.dumps({
        "control_center_job": prev.get("control_center_job", ""), "opening": main, "state": now.get("state")}),
        encoding="utf-8")
    if prev.get("control_center_job"):  # keep the link so the ingest does not treat it as a new video
        now["control_center_job"] = prev["control_center_job"]
        (job / "status.json").write_text(json.dumps(now, indent=2), encoding="utf-8")
    return f"{now.get('state')}: opens on {main}"


if __name__ == "__main__":
    shots = "--shots" in sys.argv
    for n in [a for a in sys.argv[1:] if a != "--shots"]:
        try:
            print(n, "->", repair(n, shots), flush=True)
        except Exception as exc:  # one broken job must not stop the rest
            print(n, "-> error:", exc, flush=True)
