"""Template family: LOCKS (pin tumbler). Mechanism only -- never bypass techniques.
Pure drawing functions with explicit state, used by v2/beats.py."""
import math
from bp import *

PX = [300, 420, 540, 660, 780]
SHEAR, REST, D_LEN, FULL, KEYLEN = 800, 965, 100, 860, 700
RIGHT = [930, 905, 960, 915, 940]
WRONG = [905, 950, 915, 960, 905]
L = [c - SHEAR for c in RIGHT]
KEYFILL = mix(BGC, LINE, 0.16)


def profile(u, cuts):
    if u < 0 or u > KEYLEN:
        return None
    y = 885.0 if u >= 50 else 1030 - 145 * (u / 50)
    for i, x in enumerate(PX):
        d, c = abs(u - (FULL - x)), cuts[i]
        if d < 14:
            y = max(y, c)
        elif d < 44:
            y = max(y, c - (c - 885) * ((d - 14) / 30))
    return y


def pin_y(x_tip, cuts, i):
    p = profile(x_tip - PX[i], cuts)
    return REST if p is None else min(p, REST)


def key_shape(dr, x_tip, cuts, dy=0.0, glow=0.0, markers=0.0, hero=False):
    """Side view of the key: round bow with a hole, shoulder, toothed blade. x_tip = blade tip."""
    top = [(x_tip - u, profile(u, cuts) + dy) for u in range(0, KEYLEN + 1, 4)]
    xs = x_tip - KEYLEN
    col = (255, 230, 158) if hero else mix(LINE, ACC, glow)
    fill = (201, 143, 53) if hero else KEYFILL
    if glow > 0:
        dr.poly(top + [(xs, 1030 + dy), (x_tip, 1030 + dy)], outline=mix(BGC, ACC, 0.35 * glow), width=12)
    dr.poly(top + [(xs, 870 + dy), (xs - 40, 870 + dy), (xs - 40, 1040 + dy), (x_tip, 1030 + dy)],
            fill=fill, outline=col, width=6 if hero else 4)
    dr.ellipse(xs - 120, 955 + dy, 100, fill=fill, outline=col, width=6 if hero else 4)
    dr.ellipse(xs - 150, 955 + dy, 29, fill=BGC, outline=col, width=3)
    dr.line([(xs - 10, 1000 + dy), (x_tip - 38, 1000 + dy)], (114, 68, 27) if hero else DIM, 4)
    if markers > 0:  # the five heights
        for i, x in enumerate(PX):
            a = seg(markers, i * 0.15, i * 0.15 + 0.3)
            if a <= 0:
                continue
            u = FULL - x
            px, py = x_tip - u, profile(u, cuts) + dy
            dr.line([(px, py), (px, 1030 + dy)], mix(BGC, ACC, a), 3)
            dr.ellipse(px, py, 9, fill=mix(BGC, ACC, a))
            dr.text(px, py - 34, str(i + 1), 30, mix(BGC, ACC, a))


def cutaway(dr, x_tip, cuts, jig=0.0, spring_hl=0.0, jam=0.0, align=None, line_ok=0.0):
    """Lock cylinder cut open: housing, plug, 5 pin stacks with springs, shear line, key."""
    dr.rect(200, 540, 880, 800, fill=mix(BGC, LINE, 0.05), outline=LINE, width=3, r=10)
    hatch(dr, 204, 544, 876, 796, FAINT, 22)
    dr.rect(200, 800 + jig, 880, 1060 + jig, fill=mix(BGC, ACC, 0.06), outline=mix(LINE, ACC, 0.3), width=3, r=10)
    dr.rect(200, 885 + jig, 880, 1040 + jig, fill=BGC, outline=DIM, width=2)
    for x in PX:
        dr.rect(x - 27, 568, x + 27, 800, fill=BGC, outline=DIM, width=2)
        dr.rect(x - 27, 800 + jig, x + 27, 886 + jig, fill=BGC, outline=DIM, width=2)
    if x_tip > -KEYLEN + 250:
        key_shape(dr, x_tip, cuts, jig)
    for i, x in enumerate(PX):
        yk = pin_y(x_tip, cuts, i) + jig
        kt, dt = yk - L[i], yk - L[i] - D_LEN
        pts = [(x, 570)] + [(x + (16 if k % 2 else -16), 570 + (dt - 570) * k / 18) for k in range(1, 18)] + [(x, dt)]
        dr.line(pts, mix(LINE, ACC, spring_hl), 3)
        dr.rect(x - 22, dt, x + 22, kt - 2, fill=mix(BGC, LINE, 0.25), outline=LINE, width=2, r=6)
        dr.rect(x - 22, kt, x + 22, yk, fill=mix(BGC, ACC, 0.35 + 0.4 * spring_hl), outline=ACC, width=2, r=10)
    dr.dashed(200, 880, SHEAR, LINE, 3)
    if jam > 0:
        for x in PX:
            gline(dr, [(x - 40, SHEAR), (x + 40, SHEAR)], mix(BGC, BAD, jam), 7, glow=jam)
    if align:
        for i, x in enumerate(PX):
            if align[i] > 0:
                gline(dr, [(x - 40, SHEAR), (x + 40, SHEAR)], mix(BGC, GOOD, align[i]), 7, glow=align[i])
    if line_ok > 0:
        gline(dr, [(200, SHEAR), (880, SHEAR)], mix(BGC, GOOD, line_ok), 5, glow=line_ok)


def front(dr, k, arc_a=0.0):
    """Front view: cylinder turns (k 0..1 -> 90 deg), cam pulls the bolt out of the door frame."""
    cx, cy = 540, 820
    ang = k * math.pi / 2
    phi = math.pi / 2 + ang
    bx = cx + 300 * math.cos(min(phi, math.radians(150))) - 70
    dr.rect(800, cy + 296, 940, cy + 400, outline=DIM, width=3, r=8)
    dr.text(870, cy + 440, "DOOR FRAME", 30, DIM)
    dr.rect(bx, cy + 320, bx + 470, cy + 376, fill=mix(BGC, ACC, 0.25 * k), outline=mix(LINE, ACC, k), width=3, r=8)
    dr.rect(bx + 7, cy + 290, bx + 45, cy + 322, outline=LINE, width=2)
    dr.text(bx + 300, cy + 348, "BOLT", 30, mix(LINE, ACC, k))
    tx, ty = cx + 300 * math.cos(phi), cy + 300 * math.sin(phi)
    gline(dr, [(cx, cy), (tx, ty)], ACC, 40, glow=0.5)
    dr.ellipse(cx, cy, 235, fill=mix(BGC, LINE, 0.05), outline=LINE, width=4)
    dr.ellipse(cx, cy, 152, fill=mix(BGC, ACC, 0.08), outline=mix(LINE, ACC, 0.4), width=4)
    c, s = math.cos(ang), math.sin(ang)
    R = lambda pts: [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]
    dr.poly(R([(-16, -95), (16, -95), (16, 95), (-16, 95)]), fill=BGC, outline=DIM, width=2)
    dr.poly(R([(-10, -88), (10, -88), (10, 88), (-10, 88)]), fill=KEYFILL, outline=LINE, width=2)
    dr.text(cx - 170, cy + 250, "CAM", 32, ACC)
    if arc_a > 0:
        dr.arc(cx, cy, 280, 200, 250, mix(BGC, ACC, arc_a), 7)
