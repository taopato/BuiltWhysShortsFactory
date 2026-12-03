import math, os, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
SS = 2
FPS = 30
SR = 48000
FD = os.environ.get("BW_FONT_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")) + "/"
_fonts = {}


def font(size, weight="Bold"):
    k = (size, weight)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(FD + f"Inter-{weight}.otf", size)
    return _fonts[k]


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def seg(t, a, b):
    """0..1 progress of t inside [a,b]"""
    return clamp01((t - a) / (b - a))


def lerp(a, b, k):
    return a + (b - a) * k


def mix(c1, c2, k):
    return tuple(int(lerp(a, b, k)) for a, b in zip(c1, c2))


def S(v):
    return int(round(v * SS))


def make_bg(top=(14, 20, 36), bot=(4, 6, 12)):
    g = np.linspace(0, 1, H * SS)[:, None]
    arr = np.zeros((H * SS, W * SS, 3), np.uint8)
    for i in range(3):
        arr[:, :, i] = (top[i] * (1 - g) + bot[i] * g).astype(np.uint8)
    return Image.fromarray(arr)


class D:
    """Drawing helper in 1080x1920 logical units on an SS-scaled image."""

    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=0, r=0):
        box = [S(x0), S(y0), S(x1), S(y1)]
        if r:
            self.d.rounded_rectangle(box, radius=S(r), fill=fill, outline=outline, width=S(width) if width else 0)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=S(width) if width else 0)

    def ellipse(self, cx, cy, rx, ry=None, fill=None, outline=None, width=0):
        ry = rx if ry is None else ry
        self.d.ellipse([S(cx - rx), S(cy - ry), S(cx + rx), S(cy + ry)], fill=fill, outline=outline,
                       width=S(width) if width else 0)

    def line(self, pts, fill, width=2):
        self.d.line([(S(x), S(y)) for x, y in pts], fill=fill, width=max(1, S(width)), joint="curve")

    def poly(self, pts, fill=None, outline=None, width=0):
        self.d.polygon([(S(x), S(y)) for x, y in pts], fill=fill, outline=outline, width=S(width) if width else 0)

    def arc(self, cx, cy, r, a0, a1, fill, width):
        self.d.arc([S(cx - r), S(cy - r), S(cx + r), S(cy + r)], a0, a1, fill=fill, width=S(width))

    def text(self, x, y, txt, size, fill, anchor="mm", weight="Bold"):
        self.d.text((S(x), S(y)), txt, font=font(int(size * SS), weight), fill=fill, anchor=anchor)

    def dashed(self, x0, x1, y, fill, width=3, dash=14, gap=10):
        x = x0
        while x < x1:
            self.line([(x, y), (min(x + dash, x1), y)], fill, width)
            x += dash + gap


# ---------- text overlay at 1x with alpha ----------

def text_layer(items):
    """items: dicts with text,cx,cy,size,color,alpha,(weight),(box color),(anchor)"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for it in items:
        a = it.get("alpha", 1.0)
        if a <= 0.01:
            continue
        f = font(it["size"], it.get("weight", "Bold"))
        lines = it["text"].split("\n")
        lh = int(it["size"] * 1.22)
        widths = [d.textlength(l, font=f) for l in lines]
        tw, th = max(widths), lh * len(lines)
        cx, cy = it["cx"], it["cy"]
        if "box" in it and it["box"]:
            px, py = 34, 22
            bc = it["box"]
            d.rounded_rectangle([cx - tw / 2 - px, cy - th / 2 - py, cx + tw / 2 + px, cy + th / 2 + py - 6],
                                radius=26, fill=bc + (int(215 * a),))
        col = it.get("color", (255, 255, 255))
        hl = it.get("hl")  # words to highlight
        rev = it.get("reveal")  # 0..1 progress -> words appear one by one
        if rev is not None:
            nw = sum(len(l.split(" ")) for l in lines)
            wi_all = 0
            for i, l in enumerate(lines):
                y0 = cy - th / 2 + i * lh
                xx = cx - widths[i] / 2
                words = l.split(" ")
                for wi, word in enumerate(words):
                    k = clamp01((rev * nw - wi_all) * 1.6)
                    wi_all += 1
                    piece = word + (" " if wi < len(words) - 1 else "")
                    if k > 0:
                        c = hl[1] if (hl and word.strip(".,!?:").lower() in hl[0]) else col
                        y = y0 + (1 - ease(k)) * 16
                        aa = a * k
                        d.text((xx + 3, y + 4), piece, font=f, fill=(0, 0, 0, int(160 * aa)))
                        d.text((xx, y), piece, font=f, fill=c + (int(255 * aa),))
                    xx += d.textlength(piece, font=f)
            continue
        for i, l in enumerate(lines):
            y = cy - th / 2 + i * lh
            if it.get("align") == "left":
                x = cx
            else:
                x = cx - widths[i] / 2
            if hl:
                xx = x
                for wi, word in enumerate(l.split(" ")):
                    c = hl[1] if word.strip(".,!?:").lower() in hl[0] else col
                    piece = word + (" " if wi < len(l.split(" ")) - 1 else "")
                    if it.get("shadow", True):
                        d.text((xx + 3, y + 4), piece, font=f, fill=(0, 0, 0, int(160 * a)))
                    d.text((xx, y), piece, font=f, fill=c + (int(255 * a),))
                    xx += d.textlength(piece, font=f)
            else:
                if it.get("shadow", True):
                    d.text((x + 3, y + 4), l, font=f, fill=(0, 0, 0, int(160 * a)))
                d.text((x, y), l, font=f, fill=col + (int(255 * a),))
    return layer


def overlay_lines(img, segs):
    """segs: list of (pts, color, width, alpha) drawn at 1x RGBA."""
    pass


def fade_in_out(t, a, b, f=0.25):
    return clamp01((t - a) / f) * clamp01((b - t) / f)


# ---------- render ----------

def render(path, duration, frame_fn, text_fn=None, post_fn=None):
    tmp = path + ".tmp.mp4"
    n = int(round(duration * FPS))
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                          "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    prog = os.environ.get("BW_PROGRESS_FILE")
    started = __import__("time").time()
    for i in range(n):
        if prog and (i % 15 == 0 or i == n - 1):
            try:
                with open(prog + ".tmp", "w") as fh:
                    fh.write('{"frame": %d, "total": %d, "started": %.1f}' % (i + 1, n, started))
                os.replace(prog + ".tmp", prog)
            except OSError:
                pass
        t = i / FPS
        big = frame_fn(t)
        img = big.resize((W, H), Image.LANCZOS)
        if post_fn:
            img = post_fn(img, t)
        if text_fn:
            items = text_fn(t)
            if items:
                img = img.convert("RGBA")
                img.alpha_composite(text_layer(items))
                img = img.convert("RGB")
        p.stdin.write(img.tobytes())
    p.stdin.close()
    assert p.wait() == 0
    os.replace(tmp, path)


def still(path, t, frame_fn, text_fn=None, post_fn=None):
    img = frame_fn(t).resize((W, H), Image.LANCZOS)
    if post_fn:
        img = post_fn(img, t)
    if text_fn:
        items = text_fn(t)
        if items:
            img = img.convert("RGBA")
            img.alpha_composite(text_layer(items))
            img = img.convert("RGB")
    img.save(path, quality=90)


# ---------- audio ----------

class Audio:
    def __init__(self, duration, seed=1):
        self.buf = np.zeros(int(duration * SR) + SR, np.float32)
        self.rng = np.random.default_rng(seed)

    def add(self, t, sig, gain=1.0):
        i = int(t * SR)
        if i < 0:
            return
        j = min(len(self.buf), i + len(sig))
        self.buf[i:j] += sig[: j - i] * gain

    def env(self, n, a=0.002, r=0.05):
        tt = np.arange(n) / SR
        return np.minimum(1, tt / max(a, 1e-4)) * np.exp(-tt / r)

    def click(self, t, pitch=3200, gain=0.5):
        n = int(0.06 * SR)
        tt = np.arange(n) / SR
        s = (self.rng.standard_normal(n) * 0.5 + np.sin(2 * np.pi * pitch * tt)) * self.env(n, 0.0005, 0.008)
        s += np.sin(2 * np.pi * pitch * 0.5 * tt) * self.env(n, 0.001, 0.02) * 0.5
        self.add(t, s.astype(np.float32), gain)

    def thunk(self, t, gain=0.8):
        n = int(0.25 * SR)
        tt = np.arange(n) / SR
        f = 140 * np.exp(-tt * 8) + 60
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * self.env(n, 0.002, 0.07)
        s += self.rng.standard_normal(n) * self.env(n, 0.0005, 0.01) * 0.4
        self.add(t, s.astype(np.float32), gain)

    def chime(self, t, freq=880, gain=0.35, dur=0.6):
        n = int(dur * SR)
        tt = np.arange(n) / SR
        s = (np.sin(2 * np.pi * freq * tt) + 0.4 * np.sin(2 * np.pi * freq * 2 * tt) + 0.15 * np.sin(
            2 * np.pi * freq * 3 * tt)) * self.env(n, 0.003, dur / 3)
        self.add(t, s.astype(np.float32), gain)

    def buzz(self, t, gain=0.3, dur=0.35):
        n = int(dur * SR)
        tt = np.arange(n) / SR
        s = np.sign(np.sin(2 * np.pi * 110 * tt)) * 0.6 + np.sin(2 * np.pi * 116 * tt) * 0.4
        s *= np.minimum(1, tt / 0.01) * np.minimum(1, (dur - tt) / 0.05)
        self.add(t, s.astype(np.float32), gain)

    def whoosh(self, t, dur=0.6, gain=0.35, up=True):
        n = int(dur * SR)
        noise = self.rng.standard_normal(n)
        # simple one-pole lowpass with moving cutoff
        out = np.zeros(n)
        y = 0.0
        for i in range(0, n):
            k = i / n
            c = 0.02 + 0.25 * (k if up else 1 - k)
            y += c * (noise[i] - y)
            out[i] = y
        e = np.sin(np.pi * np.arange(n) / n) ** 2
        self.add(t, (out * e * 3).astype(np.float32), gain)

    def lowpass_noise(self, n, c):
        noise = self.rng.standard_normal(n).astype(np.float32)
        k = max(1, int(1 / c))
        ker = np.ones(k, np.float32) / k
        out = np.convolve(noise, ker, mode="same")
        out = np.convolve(out, ker, mode="same")
        return out / (np.std(out) + 1e-6)

    def bed(self, t0, t1, gain=0.08, smooth=8, gain_curve=None):
        n = int((t1 - t0) * SR)
        s = self.lowpass_noise(n, 1 / smooth) * 0.3
        if gain_curve is not None:
            tt = t0 + np.arange(n) / SR
            s *= np.vectorize(gain_curve)(tt[::100]).repeat(100)[:n]
        fade = np.minimum(1, np.minimum(np.arange(n), n - np.arange(n)) / (0.3 * SR))
        self.add(t0, (s * fade).astype(np.float32), gain)

    def pad(self, t0, t1, freqs=(110, 164.8, 220, 277.2), gain=0.05):
        n = int((t1 - t0) * SR)
        tt = np.arange(n) / SR
        s = np.zeros(n)
        for f in freqs:
            s += np.sin(2 * np.pi * f * tt + np.sin(2 * np.pi * 0.2 * tt) * 0.5)
        s /= len(freqs)
        fade = np.minimum(1, np.minimum(tt, (t1 - t0) - tt) / 1.0)
        self.add(t0, (s * fade).astype(np.float32), gain)

    def drip(self, t, gain=0.4):
        n = int(0.15 * SR)
        tt = np.arange(n) / SR
        f = 900 + 1400 * tt / 0.15
        s = np.sin(2 * np.pi * np.cumsum(f) / SR) * self.env(n, 0.002, 0.04)
        self.add(t, s.astype(np.float32), gain)

    def crack(self, t, gain=0.6):
        for k in range(6):
            self.click(t + k * 0.03 + self.rng.random() * 0.02, pitch=1200 + 900 * self.rng.random(), gain=gain)

    def write(self, path):
        b = self.buf
        peak = np.max(np.abs(b)) + 1e-6
        b = np.tanh(b / peak * 1.4) * 0.85
        pcm = (b * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())


def mux(video, wav, out):
    tmp = out + ".tmp.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", tmp], check=True)
    os.replace(tmp, out)
