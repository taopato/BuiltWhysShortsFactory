"""Template family: PRESSURE & SHAPE.

Reusable, deterministic drawing blocks for topics where a pressurised or loaded skin meets a shape:
airplane windows, soda-can bottoms, eggs, arches, boiler ends, submarine hatches...

Every function draws in logical 1080x1920 units on a bp.D drawer. No randomness without a seed.
Typical use from a scene module:
    from families.pressure_shape import *
    airplane(dr, 540, 820, 1.0, t, windows="round")
    panel(dr, (140, 560, 940, 1200), t, hole=Hole(540, 880, 120, 150, r=8), cut=1, crowd=1)
"""
import math
import numpy as np
from bp import *


# ---------------------------------------------------------------- sky / airplane

_rng = np.random.default_rng(3)
CLOUDS = [(_rng.random() * 1400, 380 + _rng.random() * 900, 0.5 + _rng.random(), 40 + _rng.random() * 60)
          for _ in range(10)]


def clouds(dr, t, speed=160, a=1.0, y0=0, y1=1920):
    col = mix(BGC, DIM, 0.55 * a)
    for x, y, v, r in CLOUDS:
        if not (y0 <= y <= y1):
            continue
        xx = (x - t * speed * v) % 1500 - 200
        for dx, dy, k in ((0, 0, 1.0), (r * 0.9, 8, 0.8), (-r * 0.8, 10, 0.7), (r * 0.3, -r * 0.35, 0.75)):
            dr.ellipse(xx + dx, y + dy, r * k, r * k * 0.62, outline=col, width=2)


def airplane(dr, cx, cy, s, t, windows="round", inflate=0.0, glow=0.0, crack=0.0, label=None, label_col=None,
             win_hl=-1):
    """Side view of an airliner, nose to the right. inflate 0..1 bulges the fuselage; crack 0..1 draws a
    red roof crack; win_hl = index of a window to highlight."""
    L, Hh = 430 * s, (46 + 6 * inflate) * s
    col = mix(LINE, ACC, glow)
    x0, x1 = cx - L, cx + L * 0.86
    # tail fin + stabiliser
    dr.poly([(x0 + 20 * s, cy - Hh), (x0 - 40 * s, cy - Hh - 150 * s), (x0 + 30 * s, cy - Hh - 150 * s),
             (x0 + 130 * s, cy - Hh)], outline=col, width=3)
    dr.poly([(x0 + 10 * s, cy - 8 * s), (x0 - 50 * s, cy - 30 * s), (x0 - 20 * s, cy - 30 * s),
             (x0 + 90 * s, cy - 4 * s)], outline=DIM, width=2)
    # fuselage
    dr.rect(x0, cy - Hh, x1, cy + Hh, outline=col, width=3, r=Hh)
    dr.ellipse(x1, cy, 90 * s, Hh, outline=col, width=3)
    dr.rect(x1 - 10 * s, cy - Hh + 4, x1 + 1, cy + Hh - 4, fill=BGC)
    dr.line([(x1 - 10 * s, cy - Hh), (x1, cy - Hh)], col, 3)
    dr.line([(x1 - 10 * s, cy + Hh), (x1, cy + Hh)], col, 3)
    # cockpit
    dr.poly([(x1 + 40 * s, cy - Hh * 0.55), (x1 + 66 * s, cy - Hh * 0.3), (x1 + 30 * s, cy - Hh * 0.3)],
            outline=col, width=2)
    # wing + engine
    dr.poly([(cx - 40 * s, cy + Hh * 0.4), (cx - 200 * s, cy + Hh + 110 * s), (cx - 150 * s, cy + Hh + 110 * s),
             (cx + 70 * s, cy + Hh * 0.4)], outline=DIM, width=2)
    dr.rect(cx - 150 * s, cy + Hh + 20 * s, cx - 60 * s, cy + Hh + 58 * s, outline=DIM, width=2, r=18 * s)
    # windows
    n = 16
    for i in range(n):
        wx = x0 + 150 * s + i * (L * 1.55 / n)
        hl = i == win_hl
        c = ACC if hl else mix(DIM, LINE, 0.6)
        w, h = 12 * s, 17 * s
        if windows == "round":
            dr.rect(wx - w, cy - h - 6 * s, wx + w, cy + h - 6 * s, outline=c, width=3 if hl else 2, r=w * 0.95)
        else:
            dr.rect(wx - w, cy - h - 6 * s, wx + w, cy + h - 6 * s, outline=c, width=3 if hl else 2, r=1)
        if hl:
            dr.rect(wx - w - 8, cy - h - 14 * s, wx + w + 8, cy + h + 2 * s, outline=mix(BGC, ACC, 0.35), width=6,
                    r=w + 6)
    # pressure arrows (inflate)
    if inflate > 0.02:
        ac = mix(BGC, ACC, inflate)
        for i in range(9):
            ax = x0 + 120 * s + i * (L * 1.6 / 9)
            for sg in (-1, 1):
                y_a = cy + sg * (Hh - 16 * s)
                y_b = cy + sg * (Hh + 26 * s * inflate)
                dr.line([(ax, y_a), (ax, y_b)], ac, 3)
                dr.poly([(ax, y_b + sg * 12), (ax - 8, y_b), (ax + 8, y_b)], fill=ac)
    # crack on the roof (Comet story)
    if crack > 0.01:
        rx = cx - 40 * s
        pts = [(rx, cy - Hh)]
        segs = int(2 + 8 * crack)
        for k in range(1, segs):
            pts.append((rx + k * 9 * s * (1 if k % 2 else 0.4), cy - Hh + k * 12 * s * crack))
        dr.line(pts, BAD, 4)
        dr.rect(rx - 16 * s, cy - Hh - 2, rx + 16 * s, cy - Hh + 22 * s, outline=BAD, width=3, r=2)
    if label:
        dr.text(cx, cy - Hh - 190 * s, label, 30, label_col or DIM, weight="SemiBold")


def square_meter(dr, x, y, a, label="1 m²", load="≈ 5.5 t"):
    """A 1 m^2 tile with a load tag, e.g. on a fuselage skin."""
    if a <= 0:
        return
    c = mix(BGC, ACC, a)
    dr.rect(x - 34, y - 34, x + 34, y + 34, outline=c, width=3)
    hatch(dr, x - 32, y - 32, x + 32, y + 32, mix(BGC, ACC, 0.35 * a), 10)
    dr.text(x, y + 62, label, 26, c, weight="SemiBold")
    dr.text(x, y - 66, load, 40, c, weight="Black")


# ---------------------------------------------------------------- skin panel with a hole

class Hole:
    """Rounded rectangle cut-out: centre, half width a, half height b, corner radius r."""

    def __init__(self, cx, cy, a, b, r):
        self.cx, self.cy, self.a, self.b, self.r = cx, cy, a, b, r

    def draw(self, dr, col, width=3, cut=1.0, glow=0.0):
        if cut <= 0:
            return
        r = min(self.r, self.a, self.b)
        if cut < 1:  # dashed "being cut" outline
            per = 2 * (self.a + self.b) * 2
            n = int(40 * cut)
            pts = self.outline_pts(80)
            for i in range(0, n, 2):
                j = int(i / 40 * len(pts))
                k = int((i + 1) / 40 * len(pts))
                dr.line(pts[j:k + 1], col, width)
            return
        if glow > 0:
            dr.rect(self.cx - self.a - 4, self.cy - self.b - 4, self.cx + self.a + 4, self.cy + self.b + 4,
                    outline=mix(BGC, col, 0.35 * glow), width=width + 8, r=r + 4)
        dr.rect(self.cx - self.a, self.cy - self.b, self.cx + self.a, self.cy + self.b, fill=BGC, outline=col,
                width=width, r=max(r, 1))

    def outline_pts(self, n):
        r = max(min(self.r, self.a, self.b), 0.5)
        pts = []
        corners = [(self.cx + self.a - r, self.cy - self.b + r, -90), (self.cx + self.a - r, self.cy + self.b - r, 0),
                   (self.cx - self.a + r, self.cy + self.b - r, 90), (self.cx - self.a + r, self.cy - self.b + r, 180)]
        for ccx, ccy, a0 in corners:
            for k in range(n // 4 + 1):
                ang = math.radians(a0 + 90 * k / (n // 4))
                pts.append((ccx + r * math.cos(ang), ccy + r * math.sin(ang)))
        pts.append(pts[0])
        return pts

    def corners(self):
        r = min(self.r, self.a, self.b)
        d = r * (1 - math.cos(math.pi / 4))
        return [(self.cx + sx * (self.a - d), self.cy + sy * (self.b - d)) for sx in (-1, 1) for sy in (-1, 1)]


def flow_y(x, y0, hole, Hh, k):
    """Map a straight force line (offset y0 from the hole centre) around the hole.
    k = 0 straight lines, 1 = full detour. Sharp holes bend abruptly, round ones smoothly."""
    if hole is None or k <= 0:
        return y0
    r = min(hole.r, hole.a, hole.b)
    L = 26 + 2.2 * r
    dx = max(0.0, abs(x - hole.cx) - hole.a + r * 0.6)
    w = math.exp(-(dx / L) ** 2) * k
    g = 10
    sgn = 1 if y0 >= 0 else -1
    yy = sgn * ((hole.b + g) + abs(y0) * (Hh - hole.b - g) / Hh)
    return y0 + (yy - y0) * w


def panel(dr, box, t, hole=None, cut=1.0, crowd=0.0, lines=13, speed=70, crack=0.0, tear=0.0,
          hot=None, good=False, pull=True, dim=0.0, seed=1):
    """Skin panel under tension with flowing force lines.
    crowd 0..1: lines detour around the hole and corners glow; hot = glow colour (BAD for sharp, GOOD for round)."""
    x0, y0, x1, y1 = box
    cy = hole.cy if hole else (y0 + y1) / 2
    Hh = (y1 - y0) / 2 - 18
    dm = lambda c: mix(c, BGC, dim * 0.7)
    shift = 26 * ease(tear)
    # panel outline (two halves when torn)
    if tear > 0 and hole:
        dr.rect(x0, y0, hole.cx + hole.a * 0.2, y1, outline=dm(LINE), width=3)
        dr.rect(hole.cx + hole.a * 0.2 + shift, y0 - shift * 0.4, x1 + shift, y1 - shift * 0.4, outline=dm(LINE), width=3)
    else:
        dr.rect(x0, y0, x1, y1, outline=dm(LINE), width=3)
    # pull arrows
    if pull:
        for i in range(5):
            yy = y0 + (i + 0.5) * (y1 - y0) / 5
            for sx, xe in ((-1, x0), (1, x1)):
                dr.line([(xe + sx * 6, yy), (xe + sx * 46, yy)], dm(DIM), 3)
                dr.poly([(xe + sx * 58, yy), (xe + sx * 44, yy - 9), (xe + sx * 44, yy + 9)], fill=dm(DIM))
    # force lines
    hk = (cut if hole else 0) * crowd
    for i in range(lines):
        off = -Hh + (i + 0.5) * 2 * Hh / lines
        pts = []
        x = x0 + 8
        while x <= x1 - 8:
            if tear > 0 and hole and x > hole.cx + hole.a * 0.2:
                pts.append((x + shift, cy + flow_y(x, off, hole, Hh, hk) - shift * 0.4))
            else:
                pts.append((x, cy + flow_y(x, off, hole, Hh, hk)))
            x += 8
        near = abs(off) < (hole.b + 60) if hole else False
        c = mix(DIM, LINE, 0.55 + 0.35 * (hk if near else 0))
        dr.line(pts, dm(c), 2)
        # moving dots
        for j in range(3):
            xx = x0 + 8 + ((t * speed + j * (x1 - x0) / 3 + i * 37) % (x1 - x0 - 16))
            yy = cy + flow_y(xx, off, hole, Hh, hk)
            if tear > 0 and hole and xx > hole.cx + hole.a * 0.2:
                xx, yy = xx + shift, yy - shift * 0.4
            dr.ellipse(xx, yy, 4, fill=dm(mix(LINE, ACC, 0.6)))
    if hole:
        hole.draw(dr, dm(ACC if crowd > 0.3 and not good else LINE), 3, cut=cut)
        # corner hot spots
        if crowd > 0.05 and cut >= 1:
            r = min(hole.r, hole.a, hole.b)
            sharp = clamp01(1 - r / 45)
            col = hot or (BAD if sharp > 0.5 else GOOD)
            pulse = 0.75 + 0.25 * math.sin(t * 7)
            for (qx, qy) in hole.corners():
                rad = (14 + 22 * sharp) * crowd
                inten = crowd * (0.35 + 0.65 * sharp) * pulse
                dr.ellipse(qx, qy, rad + 14, outline=mix(BGC, col, 0.3 * inten), width=10)
                dr.ellipse(qx, qy, rad, fill=mix(BGC, col, 0.55 * inten))
    # crack from the top-right corner
    if crack > 0.01 and hole:
        qx, qy = hole.corners()[2]
        pts = [(qx, qy)]
        rng = np.random.default_rng(seed)
        steps = int(3 + 22 * crack)
        x, y = qx, qy
        for _ in range(steps):
            x += 10 + rng.random() * 6
            y -= 7 + rng.random() * 10
            pts.append((x, y))
        dr.line(pts, BAD, 4)
        dr.line([(p[0], p[1] + 2) for p in pts], mix(BGC, BAD, 0.4), 9)


def window_closeup(dr, cx, cy, w, h, r, t, glow=0.0, flow=0.0, ok=False):
    """Modern cabin window from outside: frame, pane, clouds drifting behind, force lines circling."""
    if flow > 0:
        for k in range(5):
            rr = 1.0 + 0.16 * (k + 1)
            c = mix(BGC, GOOD if ok else LINE, flow * (0.7 - k * 0.12))
            dr.rect(cx - w * rr, cy - h * rr, cx + w * rr, cy + h * rr, outline=c, width=2, r=r * rr)
            ang = t * (0.9 + 0.2 * k) + k
            per = 2 * (w + h) * rr
            # one moving dot per ring
            dr.ellipse(cx + w * rr * math.cos(ang), cy + h * rr * math.sin(ang), 5, fill=c)
    dr.rect(cx - w - 26, cy - h - 26, cx + w + 26, cy + h + 26, outline=LINE, width=3, r=r + 24)
    dr.rect(cx - w, cy - h, cx + w, cy + h, outline=mix(LINE, ACC, glow), width=4, r=r)
    # sky through the pane
    for i in range(3):
        yy = cy - h * 0.3 + i * h * 0.35
        xx = cx - w + ((t * 60 + i * 140) % (2 * w + 120)) - 60
        rr = 26 + 8 * i
        if cx - w + 10 < xx < cx + w - 10:
            dr.ellipse(xx, yy, rr, rr * 0.6, outline=mix(BGC, DIM, 0.8), width=2)


def counter(dr, x, y, label, value, a=1.0, col=None):
    if a <= 0:
        return
    c = col or ACC
    dr.text(x, y - 34, label, 24, mix(BGC, DIM, a), weight="SemiBold")
    dr.text(x, y + 10, f"{int(value):,}", 64, mix(BGC, c, a), weight="Black")
