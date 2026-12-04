"""One-shot host-side scene renderer. Never mount Docker into Studio itself."""

import argparse
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import uuid


def export_file(src, dst, limit, magic=b"", offset=0):
    fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        meta = os.fstat(f.fileno())
        if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= limit:
            raise ValueError("invalid output file or size")
        if magic and f.read(offset + len(magic))[offset:] != magic:
            raise ValueError("unexpected output format")
        f.seek(0)
        with dst.open("xb") as target:
            shutil.copyfileobj(f, target)


def render(scene, timeline, destination, image, stills):
    name = "bw-render-" + uuid.uuid4().hex
    seconds = 240 if stills else 900
    with tempfile.TemporaryDirectory(prefix="bw-render-") as tmp:
        base = Path(tmp)
        inbox, outbox = base / "in", base / "out"
        inbox.mkdir(0o755)
        inbox.chmod(0o755)
        outbox.mkdir(0o700)
        os.chown(outbox, 65534, 65534)
        for source, filename in ((scene, "scene.py"), (timeline, "timeline.json")):
            if source.stat().st_size > 2_000_000:
                raise ValueError("input exceeds size limit")
            target = inbox / filename
            shutil.copyfile(source, target)
            target.chmod(0o644)
        cmd = ["docker", "run", "--pull=never", "--rm", "--name", name,
               "--network=none", "--read-only", "--user=65534:65534", "--cap-drop=ALL",
               "--security-opt=no-new-privileges", "--cpus=2", "--memory=2g", "--pids-limit=128",
               "--ulimit=fsize=134217728:134217728", "--log-driver=none",
               "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777",
               "--mount", f"type=bind,src={inbox},dst=/inputs,readonly",
               "--mount", f"type=bind,src={outbox},dst=/out",
               "--env", "BW_TIMELINE=/inputs/timeline.json", "--env", "PYTHONDONTWRITEBYTECODE=1",
               image, "timeout", "-k", "5", str(seconds), "nice", "-n", "19",
               "python", "/studio/run_scene.py", "/inputs/scene.py", "--out", "/out"]
        if stills:
            cmd.extend(["--stills", "auto"])
        try:
            subprocess.run(cmd, check=True, timeout=seconds + 30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], timeout=15, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            raise
        destination.mkdir(mode=0o700)
        export_file(outbox / "narration.json", destination / "narration.json", 512_000)
        if stills:
            src = outbox / "stills"
            if src.is_symlink() or not src.is_dir():
                raise ValueError("invalid stills directory")
            from re import fullmatch
            files = sorted(p for p in src.iterdir() if fullmatch(r"t[0-9]+\.[0-9]{2}\.jpg", p.name))
            if not 1 <= len(files) <= 20:
                raise ValueError("invalid still count")
            (destination / "stills").mkdir()
            for file in files:
                export_file(file, destination / "stills" / file.name, 4_000_000, b"\xff\xd8\xff")
        else:
            export_file(outbox / "video_sfx.mp4", destination / "video_sfx.mp4", 128_000_000, b"ftyp", 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="New directory for validated media")
    parser.add_argument("--image", default="builtwhys-studio:1")
    parser.add_argument("--stills", action="store_true")
    args = parser.parse_args()
    render(args.scene, args.timeline, args.out, args.image, args.stills)
