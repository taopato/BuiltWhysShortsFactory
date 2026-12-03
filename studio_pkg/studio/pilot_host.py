"""Run one Studio job without giving Studio Docker access or giving scenes secrets."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading

from render_host import render

HERE = Path(__file__).resolve().parent
IMAGE = "builtwhys-studio:1"
TOPIC_BRIEF = (
    "Limit this episode to the mechanics. No accidents, historical anecdotes, exact stress figures, "
    "or claims about all aircraft. Use a qualitative side-by-side under comparable loading and mark it "
    "as an illustration, not a simulation. Independently reviewed source evidence: "
    "NASA Contractor Report 172405, https://ntrs.nasa.gov/api/citations/19880004775/downloads/19880004775.pdf "
    "describes local stress concentration around door and window openings, with peak stresses at corner radii. "
    "NASA historical technical overview, https://ntrs.nasa.gov/api/citations/20190002562/downloads/20190002562.pdf "
    "explicitly identifies rounding viewing-window edges to reduce stress concentrations. "
    "NASA, https://ntrs.nasa.gov/api/citations/19690011486/downloads/19690011486.pdf describes hoop and longitudinal "
    "stresses from pressurizing a fuselage. These checked summaries are evidence even if PDF fetch/extraction fails. "
    "Cite only these sources for these claims. Explain that rounding reduces local peaks under comparable "
    "conditions; it does not remove stress or make the structure unbreakable."
)


def serve(listener, job, stop):
    listener.settimeout(1)
    while not stop.is_set():
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            continue
        with conn:
            conn.settimeout(5)
            try:
                request = conn.recv(1)
                if request not in (b"S", b"V"):
                    raise ValueError("invalid render request")
                with tempfile.TemporaryDirectory(prefix="bw-export-") as stage:
                    out = Path(stage) / "result"
                    render(job / "scene.py", job / "timeline.json", out, IMAGE, request == b"S")
                    for artifact in out.iterdir():
                        target = job / artifact.name
                        if target.is_dir() and not target.is_symlink():
                            shutil.rmtree(target)
                        os.replace(artifact, target)
                conn.sendall(b"1")
            except Exception as exc:
                print(f"RENDER_ERROR {type(exc).__name__}", flush=True)
                try:
                    conn.sendall(b"0")
                except OSError:
                    pass


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--smoke-scene", type=Path)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--render-review-only", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    root = args.run_dir.resolve()
    root.mkdir(exist_ok=args.resume)
    job = root / "pilot"
    job.mkdir(exist_ok=args.resume)
    stop = threading.Event()
    with tempfile.TemporaryDirectory(prefix="bw-bridge-") as bridge:
        sp = str(Path(bridge) / "render.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(sp)
            listener.listen(1)
            worker = threading.Thread(target=serve, args=(listener, job, stop))
            worker.start()
            cmd = ["docker", "run", "--pull=never", "--rm", "--security-opt=no-new-privileges",
                   "--cpus=2", "--memory=3g", "--pids-limit=128",
                   "--mount", f"type=bind,src={root},dst=/pilot",
                   "--mount", f"type=bind,src={bridge},dst=/bridge,readonly",
                   "--env", "BW_RENDER_SOCKET=/bridge/render.sock"]
            for name in ("produce_video.py", "render_client.py", "claude_api.py"):
                cmd += ["--mount", f"type=bind,src={HERE / name},dst=/studio/{name},readonly"]
            try:
                if args.smoke_scene:
                    shutil.copyfile(args.smoke_scene, job / "scene.py")
                    (job / "timeline.json").write_text("{}")
                    cmd += ["--network=none", IMAGE, "python", "-c",
                            "from render_client import run_scene; assert run_scene(True)[0]; print('PILOT_BRIDGE_OK')"]
                elif args.render_review_only:
                    if not args.resume or not all((job / f).is_file() for f in
                                                 ("scene.py", "timeline.json", "lines/durations.json")):
                        raise ValueError("review render requires an existing voiced job")
                    cmd += ["--network=none", IMAGE, "python", "-c",
                            "import produce_video as p; "
                            "f=p.step_render('/pilot/pilot','/pilot/pilot/scene.py'); "
                            "issues, duration=p.tech_check(f); "
                            "assert not issues, issues; print('REVIEW_RENDER_OK', duration)"]
                else:
                    secrets = Path("/opt/builtwhys/.env.studio")
                    if secrets.stat().st_mode & 0o077 or secrets.stat().st_uid != 0:
                        raise ValueError("Studio key file must be private and owned by root")
                    lines = [x for x in secrets.read_text().splitlines() if x.startswith("ANTHROPIC_API_KEY=sk-ant-")]
                    if len(lines) != 1:
                        raise ValueError("expected one Anthropic API key")
                    env = Path(bridge).with_suffix(".env")
                    try:
                        with env.open("x") as f:
                            f.write(lines[0] + "\n")
                        subprocess.run(cmd + ["--env-file", str(env),
                            "--mount", "type=bind,src=/opt/builtwhys-tools/kokoro-model,dst=/models,readonly",
                            "--env", "BW_JOBS_DIR=/pilot", "--env", "BW_USAGE_LOG=/pilot/api_usage.jsonl",
                            "--env", "BW_DAILY_USD_CAP=1.00", "--env", "BW_VOICE=am_michael",
                            "--env", f"BW_VERIFIED_TOPIC_BRIEF={TOPIC_BRIEF}",
                            IMAGE, "python", "/studio/produce_video.py", "--topic",
                            "Why are airplane windows round?", "--format", "why", "--job", "pilot"], check=True)
                    finally:
                        env.unlink(missing_ok=True)
                    return
                subprocess.run(cmd, check=True)
            finally:
                stop.set()
                worker.join()


if __name__ == "__main__":
    main()
