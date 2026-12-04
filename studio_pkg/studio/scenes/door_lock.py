"""How a pin tumbler door lock works (mechanism only, no bypass content). Blueprint style."""
import os, json, math
from bp import *
from timeline import build

SCRIPT = {
    "topic_label": "DOOR LOCK",
    "chapters": [
        {"chip": "", "title": "HOW KEYS WORK", "accent": ["KEYS"],
         "lines": ["How does a key actually open a lock?", "It's just five tiny heights."]},
        {"chip": "PART 1 · PINS", "title": "SPRING-LOADED PINS", "accent": ["PINS"],
         "lines": ["Inside, five stacks of pins are pushed down by springs.",
                   "Each stack is split in two, at a different height."]},
        {"chip": "PART 2 · WRONG KEY", "title": "STUCK ACROSS THE GAP", "accent": ["STUCK"],
         "lines": ["The wrong key lifts the pins to random heights.",
                   "They jam across the gap, so the cylinder can't turn."]},
        {"chip": "PLOT TWIST", "title": "THE RIGHT KEY", "accent": ["RIGHT"],
         "lines": ["The right key lifts every split to the exact same line.", "Now nothing crosses the gap."]},
        {"chip": "PART 3 · TURN", "title": "CAM PULLS THE BOLT", "accent": ["BOLT"],
         "lines": ["The cylinder turns, and a cam pulls the bolt back. The door opens."]},
    ],
    "closer": {"title": "FIVE HEIGHTS.\nONE KEY.", "accent": ["ONE"], "line": "Five exact heights. That's all your key is."},
}


def _timeline():
    p = os.environ.get("BW_TIMELINE")
    if p and os.path.exists(p):
        return json.load(open(p))
    ls = [l for c in SCRIPT["chapters"] for l in c["lines"]] + [SCRIPT["closer"]["line"]]
    return build(SCRIPT, [len(l.split()) / 2.55 + 0.25 for l in ls])


story = Story.from_timeline(_timeline())
DUR = story.dur
C = [story.t_of(i) for i in range(len(story.chapters) + 1)]
LN = [story.line_t(i) for i in range(len(story.lines))]

PX = [300, 420, 540, 660, 780]
SHEAR, REST, D_LEN, FULL, KEYLEN = 800, 965, 100, 860, 700
RIGHT = [930, 905, 960, 915, 940]
L = [c - SHEAR for c in RIGHT]
WRONG = [905, 950, 915, 960, 905]
ALIGN_T = LN[7][0] + 0.2
JAM_T = LN[5][0] + 0.3
HOOK_ALIGN = 2.6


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


def key_state(t):
    if t < C[1]:  # hook: right key slides in fast
        return lerp(-60, FULL, ease(seg(t, 0.15, 2.2))), RIGHT
    if t < LN[4][0]:
        return lerp(FULL, -80, ease(seg(t, C[1], C[1] + 0.6))), RIGHT
    if t < C[3]:
        return lerp(-80, FULL, ease(seg(t, LN[4][0], LN[4][0] + 2.0))), WRONG
    if t < LN[6][0]:
        return lerp(FULL, -80, ease(seg(t, C[3], C[3] + 0.5))), WRONG
    return lerp(-80, FULL, ease(seg(t, LN[6][0] + 0.1, LN[6][0] + 2.0))), RIGHT


def pin_y(x_tip, cuts, i):
    p = profile(x_tip - PX[i], cuts)
    return REST if p is None else min(p, REST)


def side(dr, t):
    x_tip, cuts = key_state(t)
    jig = 6 * math.sin((t - JAM_T) * 20) * (1 - seg(t, JAM_T, JAM_T + 1.2)) if JAM_T < t < JAM_T + 1.2 else 0
    pin_hl = fade_in_out(t, C[1], C[2], 0.3)
    dr.rect(200, 540, 880, 800, fill=mix(BGC, LINE, 0.05), outline=LINE, width=3, r=10)
    hatch(dr, 204, 544, 876, 796, FAINT, 22)
    dr.rect(200, 800 + jig, 880, 1060 + jig, fill=mix(BGC, ACC, 0.06), outline=mix(LINE, ACC, 0.3), width=3, r=10)
    dr.rect(200, 885 + jig, 880, 1040 + jig, fill=BGC, outline=DIM, width=2)
    for x in PX:
        dr.rect(x - 27, 568, x + 27, 800, fill=BGC, outline=DIM, width=2)
        dr.rect(x - 27, 800 + jig, x + 27, 886 + jig, fill=BGC, outline=DIM, width=2)
    if x_tip > -KEYLEN:  # key
        top = [(x_tip - u, profile(u, cuts) + jig) for u in range(0, KEYLEN + 1, 4)]
        xs = x_tip - KEYLEN
        dr.poly(top + [(xs, 870 + jig), (xs - 30, 870 + jig), (xs - 30, 1030 + jig), (x_tip, 1030 + jig)],
                fill=mix(BGC, LINE, 0.12), outline=LINE, width=3)
        dr.rect(xs - 230, 840 + jig, xs - 28, 1080 + jig, fill=mix(BGC, LINE, 0.12), outline=LINE, width=3, r=60)
        dr.ellipse(xs - 160, 960 + jig, 34, fill=BGC, outline=LINE, width=3)
    for i, x in enumerate(PX):
        yk = pin_y(x_tip, cuts, i) + jig
        kt, dt = yk - L[i], yk - L[i] - D_LEN
        n, pts = 9, [(x, 570)]
        for k in range(1, 18):
            pts.append((x + (16 if k % 2 else -16), 570 + (dt - 570) * k / 18))
        pts.append((x, dt))
        dr.line(pts, mix(LINE, ACC, pin_hl), 3)
        dr.rect(x - 22, dt, x + 22, kt - 2, fill=mix(BGC, LINE, 0.25), outline=LINE, width=2, r=6)
        dr.rect(x - 22, kt, x + 22, yk, fill=mix(BGC, ACC, 0.35 + 0.4 * pin_hl), outline=ACC, width=2, r=10)
    dr.dashed(200, 880, SHEAR, LINE, 3)
    jam = fade_in_out(t, JAM_T - 0.2, C[3], 0.2)
    if jam > 0:
        for x in PX:
            gline(dr, [(x - 40, SHEAR), (x + 40, SHEAR)], mix(BGC, BAD, jam), 7, glow=jam)
        dr.text(540, 1120, "CAN'T TURN", 44, mix(BGC, BAD, jam))
    for t0 in (HOOK_ALIGN, ALIGN_T):
        if t > t0 and (t0 == ALIGN_T or t < C[1]):
            for i, x in enumerate(PX):
                a = seg(t, t0 + i * 0.12, t0 + i * 0.12 + 0.15)
                if a > 0:
                    gline(dr, [(x - 40, SHEAR), (x + 40, SHEAR)], mix(BGC, GOOD, a), 7, glow=a)
            a = seg(t, t0 + 0.7, t0 + 0.9)
            if a > 0:
                gline(dr, [(200, SHEAR), (880, SHEAR)], mix(BGC, GOOD, a), 5, glow=a)
                if t0 == ALIGN_T:
                    dr.text(540, 1120, "ALL ON ONE LINE", 44, mix(BGC, GOOD, a))
    if pin_hl > 0:
        for txt, x, y in (("SPRINGS", 300, 505), ("SPLIT LINE", 660, 505)):
            dr.text(x, y, txt, 34, mix(BGC, ACC, pin_hl))


def front(dr, t):
    cx, cy = 540, 820
    k = ease(seg(t, C[4] + 0.6, C[4] + 2.4))
    ang = k * math.pi / 2
    phi = math.pi / 2 + ang
    tipx = cx + 300 * math.cos(min(phi, math.radians(150)))
    bx = tipx - 70
    dr.rect(800, cy + 296, 940, cy + 400, outline=DIM, width=3, r=8)
    dr.text(870, cy + 440, "DOOR FRAME", 30, DIM)
    dr.rect(bx, cy + 320, bx + 470, cy + 376, fill=mix(BGC, ACC, 0.25 * k), outline=mix(LINE, ACC, k), width=3, r=8)
    dr.rect(bx + 7, cy + 290, bx + 45, cy + 322, outline=LINE, width=2)
    dr.text(bx + 300, cy + 348, "BOLT", 30, mix(LINE, ACC, k))
    tx, ty = cx + 300 * math.cos(phi), cy + 300 * math.sin(phi)
    gline(dr, [(cx, cy), (tx, ty)], ACC, 40, glow=0.5)
    dr.ellipse(cx, cy, 235, fill=mix(BGC, LINE, 0.05), outline=LINE, width=4)
    hatch(dr, cx - 230, cy - 230, cx + 230, cy - 160, FAINT, 18)
    dr.ellipse(cx, cy, 152, fill=mix(BGC, ACC, 0.08), outline=mix(LINE, ACC, 0.4), width=4)
    c, s = math.cos(ang), math.sin(ang)
    R = lambda pts: [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]
    dr.poly(R([(-16, -95), (16, -95), (16, 95), (-16, 95)]), fill=BGC, outline=DIM, width=2)
    dr.poly(R([(-10, -88), (10, -88), (10, 88), (-10, 88)]), fill=mix(BGC, LINE, 0.2), outline=LINE, width=2)
    dr.text(cx - 170, cy + 250, "CAM", 32, ACC)
    a = fade_in_out(t, C[4] + 0.4, C[4] + 2.8, 0.3)
    if a > 0:
        dr.arc(cx, cy, 280, 200, 250, mix(BGC, ACC, a), 7)


def frame(t):
    img = grid()
    dr = D(img)
    if t < C[4]:
        side(dr, t)
        z, cx, cy = 1.3 + 0.05 * seg(t, 0, C[4]), 540, 820
    else:
        front(dr, t)
        z, cx, cy = 1.15 + 0.05 * seg(t, C[4], DUR), 540, 900
    out = cam_crop(img, z, cx, cy).resize((W, H), Image.LANCZOS)
    if C[4] <= t < C[4] + 0.35:
        p = grid()
        side(D(p), t)
        out = Image.blend(cam_crop(p, 1.35, 540, 820).resize((W, H), Image.LANCZOS), out, ease(seg(t, C[4], C[4] + 0.35)))
    return out


def post(img, t):
    if JAM_T < t < JAM_T + 0.5:
        img = Image.blend(img, Image.new("RGB", img.size, (150, 20, 20)), 0.22 * (1 - seg(t, JAM_T, JAM_T + 0.5)))
    if t > C[5]:
        img = Image.blend(img, Image.new("RGB", img.size, (6, 10, 20)), 0.72 * seg(t, C[5], C[5] + 0.6))
    k = clamp01((DUR - t) / 0.4)
    if k < 1:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, k)
    return story.overlay(img, t, None)


def audio(path):
    au = Audio(DUR, seed=12)
    au.pad(0, DUR, freqs=(82.4, 123.5, 164.8, 207.7), gain=0.05)
    for c in C[1:5]:
        au.whoosh(c - 0.25, 0.5, 0.2)
    prev, last = None, [-1] * 5
    for f in range(int(C[4] * 30)):
        t = f / 30
        x, cuts = key_state(t)
        ys = [pin_y(x, cuts, i) for i in range(5)]
        if prev:
            for i in range(5):
                if abs(ys[i] - prev[i]) > 5 and t - last[i] > 0.07:
                    au.click(t, 2600 + i * 250, 0.3)
                    last[i] = t
        prev = ys
    for t0 in (HOOK_ALIGN, ALIGN_T):
        for i, f in enumerate([660, 740, 830, 880, 990]):
            au.chime(t0 + i * 0.12, f, 0.18, 0.4)
    au.buzz(JAM_T, 0.25)
    for k in range(3):
        au.thunk(JAM_T + 0.1 + k * 0.3, 0.35)
    au.whoosh(C[4] + 0.6, 1.8, 0.18)
    au.thunk(C[4] + 2.4, 0.9)
    au.click(C[4] + 2.4, 1800, 0.6)
    au.chime(C[5] + 0.1, 523, 0.25, 2.0)
    au.chime(C[5] + 0.1, 784, 0.18, 2.0)
    au.write(path)
