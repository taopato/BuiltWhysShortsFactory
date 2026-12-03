"""Request a render through the one-shot host bridge; no in-process fallback."""
import os
import socket


def run_scene(stills=False):
    path = os.getenv("BW_RENDER_SOCKET")
    if not path:
        raise RuntimeError("isolated render bridge is required")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(950)
        conn.connect(path)
        conn.sendall(b"S" if stills else b"V")
        ok = conn.recv(1) == b"1"
    if not ok:
        # Bridge failures must not trigger paid scene-rewrite retries blindly.
        raise RuntimeError("isolated renderer failed; check the host pilot log")
    return True, ""
