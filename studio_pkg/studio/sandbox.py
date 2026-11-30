"""Isolation for everything that is driven by model output or by web content.

- Scene modules are Python written by the model: they run as an unprivileged user, with an
  environment that holds no API keys, inside job/render/. Only expected media files are copied back.
- Source URLs are chosen by the model: only public http(s) addresses are fetched.
"""
import ipaddress, os, shutil, socket, stat, subprocess, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
UID = GID = 65534  # nobody
SAFE_ENV = ("PATH", "LANG", "LC_ALL", "BW_FONT_DIR")


def _clean_env(**extra):
    env = {k: os.environ[k] for k in SAFE_ENV if k in os.environ}
    env.update(HOME="/tmp", PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1", **extra)
    return env


def _read_regular(path, magic_at, magic):
    """Read a file the sandbox produced: no symlinks, and it must really be the expected media type
    (ffmpeg guesses formats from content, so a disguised playlist must never reach it)."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise RuntimeError(f"sandbox output is not a regular file: {os.path.basename(path)}")
        data = f.read()
    if magic is not None and data[magic_at:magic_at + len(magic)] != magic:
        raise RuntimeError(f"sandbox output has the wrong file type: {os.path.basename(path)}")
    return data


def _take(src, dst, magic_at=0, magic=None):
    data = _read_regular(src, magic_at, magic)
    if os.path.lexists(dst):
        os.remove(dst)
    with open(dst, "wb") as f:
        f.write(data)


def run_scene(job, scene, stills=False, timeout=1800):
    """Run run_scene.py on a model-written module. Returns (ok, log); copies results into job/."""
    work = os.path.join(job, "render")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    shutil.copyfile(scene, os.path.join(work, "scene.py"))
    shutil.copyfile(os.path.join(job, "timeline.json"), os.path.join(work, "timeline.json"))
    drop = {}
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        for p in (work, os.path.join(work, "scene.py"), os.path.join(work, "timeline.json")):
            os.chown(p, UID, GID)
        drop = {"user": UID, "group": GID, "extra_groups": []}
    cmd = ["nice", "-n", "19", sys.executable, os.path.join(HERE, "run_scene.py"),
           os.path.join(work, "scene.py"), "--out", work]
    if stills:
        cmd += ["--stills", "auto"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", cwd=work, timeout=timeout,
                           env=_clean_env(BW_TIMELINE=os.path.join(work, "timeline.json")), **drop)
    except subprocess.TimeoutExpired:
        return False, f"scene did not finish within {timeout} s"
    log = (r.stdout + r.stderr)[-4000:]
    if r.returncode != 0:
        return False, log
    try:
        _take(os.path.join(work, "narration.json"), os.path.join(job, "narration.json"))
        if stills:
            src, dst = os.path.join(work, "stills"), os.path.join(job, "stills")
            if os.path.islink(src):
                raise RuntimeError("sandbox stills folder is a symlink")
            shutil.rmtree(dst, ignore_errors=True)
            os.makedirs(dst)
            names = sorted(n for n in os.listdir(src) if n.startswith("t") and n.endswith(".jpg"))
            if not names:
                raise RuntimeError("scene produced no stills")
            for n in names[:20]:
                _take(os.path.join(src, n), os.path.join(dst, n), magic=b"\xff\xd8\xff")
        else:
            _take(os.path.join(work, "video_sfx.mp4"), os.path.join(job, "video_sfx.mp4"), 4, b"ftyp")
    except (OSError, RuntimeError) as e:
        return False, f"{log}\n{e}"
    shutil.rmtree(work, ignore_errors=True)
    return True, log


def check_public_url(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("only public http(s) URLs are fetched")
    for info in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80)):
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("URL resolves to a non-public address")


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public(url, headers=None, timeout=15, max_bytes=2_000_000):
    check_public_url(url)
    opener = urllib.request.build_opener(_CheckedRedirect, urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, headers=headers or {}), timeout=timeout) as r:
        return r.read(max_bytes)
