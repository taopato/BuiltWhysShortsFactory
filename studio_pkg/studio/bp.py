"""BuiltWhys 'blueprint' style framework: grid background, HUD, chapter titles, karaoke subtitles, gauges."""
import math
from common import *

MONO = FD + "DejaVuSansMono-Bold.ttf"
_mono = {}


def mono(size):
    if size not in _mono:
        _mono[size] = ImageFont.truetype(MONO, size)
    return _mono[size]


NAVY = (10, 18, 36)
LINE = (196, 220, 255)
DIM = (84, 112, 160)
FAINT = (40, 58, 92)
ACC = (255, 197, 61)
BAD = (255, 92, 92)
GOOD = (80, 225, 150)
WATER = (90, 170, 255)
BGC = (11, 19, 38)


def make_grid():
    img = make_bg((14, 24, 48), (6, 11, 24))
    d = ImageDraw.Draw(img)
    for x in range(0, W + 1, 40):
        c = (24, 36, 64) if x % 200 else (32, 48, 82)
        d.line([(S(x), 0), (S(x), S(H))], fill=c, width=1 if x % 200 else 2)
    for y in range(0, H + 1, 40):
        c = (24, 36, 64) if y % 200 else (32, 48, 82)
        d.line([(0, S(y)), (S(W), S(y))], fill=c, width=1 if y % 200 else 2)
    return img


GRID = None


def grid():
    global GRID
    if GRID is None:
        GRID = make_grid()
    return GRID.copy()


def gline(dr, pts, col, w=3, glow=0.0):
    if glow > 0:
        dr.line(pts, mix(BGC, col, 0.28 * glow), w + 12)
        dr.line(pts, mix(BGC, col, 0.5 * glow), w + 5)
    dr.line(pts, col, w)


def gcircle(dr, cx, cy, r, col, w=3, glow=0.0, fill=None):
    if glow > 0:
        dr.ellipse(cx, cy, r, outline=mix(BGC, col, 0.3 * glow), width=w + 10)
    dr.ellipse(cx, cy, r, fill=fill, outline=col, width=w)


def grect(dr, x0, y0, x1, y1, col, w=3, glow=0.0, fill=None, r=0):
    if glow > 0:
        dr.rect(x0 - 3, y0 - 3, x1 + 3, y1 + 3, outline=mix(BGC, col, 0.3 * glow), width=w + 8, r=r)
    dr.rect(x0, y0, x1, y1, fill=fill, outline=col, width=w, r=r)


def hatch(dr, x0, y0, x1, y1, col, step=14):
    """diagonal hatching inside a rect (cross-section look)."""
    k = -(y1 - y0)
    while k < (x1 - x0):
        ax, ay = x0 + max(k, 0), y0 + max(-k, 0)
        bx = x0 + min(k + (y1 - y0), x1 - x0)
        by = y0 + (bx - x0 - k)
        dr.line([(ax, ay), (bx, by)], col, 1.5)
        k += step


def dim_label(dr, x0, x1, y, txt, col=DIM):
    """engineering dimension line with label."""
    dr.line([(x0, y), (x1, y)], col, 2)
    dr.line([(x0, y - 10), (x0, y + 10)], col, 2)
    dr.line([(x1, y - 10), (x1, y + 10)], col, 2)
    dr.text((x0 + x1) / 2, y - 22, txt, 24, col, weight="SemiBold")


# ---------------- overlay (1x) ----------------

def _shade():
    a = np.zeros((H, W), np.float32)
    y = np.arange(H)[:, None]
    a += np.clip((510 - y) / 90, 0, 1) * 0.97
    a += np.clip((y - 1380) / 300, 0, 1) * 0.85
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = 8, 14, 30
    arr[..., 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


SHADE = _shade()

class Story:
    def __init__(self, topic, dur, chapters, lines, closer=None):
        self.topic = topic
        self.dur = dur
        self.chapters = chapters  # (t0, chip, title, accent_words)
        self.lines = lines  # (t0, t1, text)
        self.closer = closer  # (t0, big_text, accent_words)

    @classmethod
    def from_timeline(cls, tl):
        """Build a Story from timeline.json (see timeline.py)."""
        ch = [(c["t0"], c["chip"], c["title"], set(a.upper() for a in c["accent"])) for c in tl["chapters"]]
        ln = [(l["start"], l["end"], l["text"]) for l in tl["lines"]]
        c = tl["closer"]
        return cls(tl["topic_label"], tl["duration"], ch, ln, (c["t0"], c["title"], set(a.upper() for a in c["accent"])))

    def t_of(self, chapter_index):
        """start time of chapter i (closer = len(chapters))."""
        if chapter_index >= len(self.chapters):
            return self.closer[0]
        return self.chapters[chapter_index][0]

    def line_t(self, i):
        """(start, end) of narration line i."""
        return self.lines[i][0], self.lines[i][1]

    def chapter_at(self, t):
        cur = None
        for i, c in enumerate(self.chapters):
            if t >= c[0]:
                cur = i
        return cur

    def overlay(self, img, t, extra=None):
        img = img.convert("RGBA")
        img.alpha_composite(SHADE)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        A = lambda c, a: c + (int(255 * clamp01(a)),)
        fin = clamp01(t / 0.4) * clamp01((self.dur - t) / 0.4)
        # HUD
        ha = fin * (1 - (seg(t, self.closer[0] - 0.3, self.closer[0]) if self.closer else 0))
        d.rectangle([60, 120, 84, 144], outline=A(ACC, ha), width=3)
        d.line([(66, 138), (78, 126)], fill=A(ACC, ha), width=3)
        d.text((100, 116), "BUILTWHYS", font=mono(28), fill=A(LINE, ha))
        d.text((100 + d.textlength("BUILTWHYS ", font=mono(28)), 116), "/ " + self.topic, font=mono(28),
               fill=A(DIM, ha))
        n = len(self.chapters)
        ci = self.chapter_at(t)
        for i in range(n):
            x = 1020 - (n - 1 - i) * 30
            on = ci is not None and i <= ci
            if on:
                d.ellipse([x - 9, 123, x + 9, 141], fill=A(ACC if i == ci else LINE, ha))
            else:
                d.ellipse([x - 9, 123, x + 9, 141], outline=A(DIM, ha), width=3)
        d.line([(60, 172), (1020, 172)], fill=A(FAINT, ha), width=2)
        # chapter chip + title
        if ci is not None:
            t0, chip, title, acc = self.chapters[ci]
            t1 = self.chapters[ci + 1][0] if ci + 1 < n else (self.closer[0] if self.closer else self.dur)
            a = clamp01((t - t0) / 0.35) * clamp01((t1 - t) / 0.25) * fin
            rise = (1 - ease_out(seg(t, t0, t0 + 0.45))) * 26
            if chip:
                f = mono(26)
                tw = d.textlength(chip, font=f)
                # typewriter chip
                nch = int(len(chip) * clamp01((t - t0) / 0.5)) if t - t0 < 0.5 else len(chip)
                d.rounded_rectangle([540 - tw / 2 - 18, 238, 540 + tw / 2 + 18, 282], radius=10,
                                    outline=A(ACC, a), width=2, fill=(10, 18, 36, int(180 * a)))
                d.text((540 - tw / 2, 245), chip[:nch], font=f, fill=A(ACC, a))
            if title:
                fs = 92
                f = font(fs, "Black")
                while d.textlength(title, font=f) > 960 and fs > 50:
                    fs -= 4
                    f = font(fs, "Black")
                words = title.split(" ")
                tw = d.textlength(title, font=f)
                x = 540 - tw / 2
                y = 310 + rise
                for wi, w in enumerate(words):
                    piece = w + (" " if wi < len(words) - 1 else "")
                    c = ACC if w.strip("?.!,").upper() in acc else (240, 244, 252)
                    d.text((x + 3, y + 5), piece, font=f, fill=(0, 0, 0, int(150 * a)))
                    d.text((x, y), piece, font=f, fill=A(c, a))
                    x += d.textlength(piece, font=f)
        # subtitles (karaoke)
        for li, (s0, s1, txt) in enumerate(self.lines):
            nxt = self.lines[li + 1][0] if li + 1 < len(self.lines) else 1e9
            if not (s0 <= t < min(s1 + 0.3, nxt)):
                continue
            import re
            sents = [x for x in re.split(r'(?<=[.?!])\s+', txt) if x]
            tot = sum(len(x) for x in sents)
            st = s0
            for si, sx in enumerate(sents):
                en = s0 + (s1 - s0) * sum(len(y) for y in sents[:si + 1]) / tot
                last = si == len(sents) - 1
                if st <= t < (en if not last else min(s1 + 0.3, nxt)):
                    a = clamp01((t - st) / 0.15) * (clamp01((min(s1 + 0.3, nxt) - t) / 0.2) if last else 1) * fin
                    self._karaoke(d, sx, st, en, t, a)
                st = en
        # closer
        if self.closer and t >= self.closer[0]:
            c0, big, acc = self.closer
            a = clamp01((t - c0) / 0.4) * fin
            f = font(84, "Black")
            lines = big.split("\n")
            y = 760
            for li, l in enumerate(lines):
                la = a * clamp01((t - c0 - li * 0.5) / 0.4)
                tw = d.textlength(l, font=f)
                x = 540 - tw / 2
                for wi, w in enumerate(l.split(" ")):
                    piece = w + " "
                    c = ACC if w.strip("?.!,").upper() in acc else (240, 244, 252)
                    d.text((x, y + (1 - la) * 20), piece, font=f, fill=A(c, la))
                    x += d.textlength(piece, font=f)
                y += 104
            la = a * clamp01((t - c0 - 1.2) / 0.4)
            f2 = mono(30)
            tag = "BUILTWHYS  —  BUILT THIS WAY FOR A REASON"
            tw = d.textlength(tag, font=f2)
            d.text((540 - tw / 2, y + 60), tag, font=f2, fill=A(DIM, la))
        if extra:
            extra(d, t, A)
        img.alpha_composite(layer)
        return img.convert("RGB")

    def _karaoke(self, d, txt, s0, s1, t, a):
        f = font(54, "Bold")
        words = txt.split(" ")
        # wrap ~24 chars
        rows, cur = [], []
        for w in words:
            if cur and len(" ".join(cur + [w])) > 24:
                rows.append(cur)
                cur = []
            cur.append(w)
        rows.append(cur)
        # per-word timing proportional to length
        lens = [len(w) + 2 for w in words]
        tot = sum(lens)
        span = (s1 - s0) * 0.92
        starts, acc_ = [], 0
        for L in lens:
            starts.append(s0 + span * acc_ / tot)
            acc_ += L
        idx = 0
        y = 1500
        for row in rows:
            rt = " ".join(row)
            tw = d.textlength(rt, font=f)
            x = 540 - tw / 2
            for w in row:
                st = starts[idx]
                en = starts[idx + 1] if idx + 1 < len(starts) else s1
                piece = w + " "
                if t >= st:
                    k = clamp01((t - st) / 0.12)
                    c = ACC if t < en else (245, 248, 255)
                    d.text((x + 3, y + 5 + (1 - k) * 10), piece, font=f, fill=(0, 0, 0, int(170 * a * k)))
                    d.text((x, y + (1 - k) * 10), piece, font=f, fill=c + (int(255 * a * k),))
                x += d.textlength(piece, font=f)
                idx += 1
            y += 68


def gauge(d, A, t, x, y, label, value, vmax, thresh=None, unit="%", a=1.0, bad_above=True, w=520):
    """1x overlay gauge panel. value numeric."""
    if a <= 0.01:
        return
    d.rounded_rectangle([x, y, x + w, y + 120], radius=14, fill=(10, 18, 36, int(220 * a)), outline=A(DIM, a), width=2)
    d.text((x + 22, y + 16), label, font=mono(24), fill=A(DIM, a))
    over = thresh is not None and ((value >= thresh) if bad_above else (value <= thresh))
    col = BAD if over else ACC
    vs = f"{value:.0f}{unit}" if unit != "mm" else f"{value:.1f} {unit}"
    f = font(56, "Black")
    tw = d.textlength(vs, font=f)
    d.text((x + w - 22 - tw, y + 4), vs, font=f, fill=A(col, a))
    bx0, bx1, by = x + 22, x + w - 22, y + 86
    d.rounded_rectangle([bx0, by, bx1, by + 14], radius=7, fill=A((30, 44, 72), a))
    fw = (bx1 - bx0) * clamp01(value / vmax)
    if fw > 4:
        d.rounded_rectangle([bx0, by, bx0 + fw, by + 14], radius=7, fill=A(col, a))
    if thresh is not None:
        tx = bx0 + (bx1 - bx0) * thresh / vmax
        d.line([(tx, by - 10), (tx, by + 24)], fill=A(LINE, a), width=3)
        lab = f"{thresh:g}{'' if unit == 'mm' else unit}"
        d.text((tx - d.textlength(lab, font=mono(20)) / 2, by + 26), lab, font=mono(20), fill=A(LINE, a))


def cam_crop(img, z, cx, cy):
    w, h = W / z, H / z
    cx = min(max(cx, w / 2), W - w / 2)
    cy = min(max(cy, h / 2), H - h / 2)
    return img.crop((S(cx - w / 2), S(cy - h / 2), S(cx + w / 2), S(cy + h / 2)))


def cam_path(t, keys):
    """keys: list of (t, z, cx, cy); eased interpolation between consecutive keys."""
    if t <= keys[0][0]:
        return keys[0][1:]
    for (t0, z0, x0, y0), (t1, z1, x1, y1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            k = ease(seg(t, t0, t1))
            return lerp(z0, z1, k), lerp(x0, x1, k), lerp(y0, y1, k)
    return keys[-1][1:]
