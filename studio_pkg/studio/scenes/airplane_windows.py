"""Why are airplane windows round?  -- family: pressure_shape.
Timing comes from timeline.json (BW_TIMELINE) when present, else from word-count estimates."""
import os, json, math
from bp import *
from families.pressure_shape import *
from timeline import build

SCRIPT = {
    "topic_label": "AIRPLANE WINDOWS",
    "chapters": [
        {"chip": "", "title": "NEVER SQUARE?", "accent": ["SQUARE"],
         "lines": ["Why are airplane windows never square?",
                   "Because square corners once tore jets apart."]},
        {"chip": "PART 1 · PRESSURE", "title": "A FLYING BALLOON", "accent": ["BALLOON"],
         "lines": ["At cruising height, the cabin is pumped up like a balloon.",
                   "About five tonnes push on every square meter of skin.",
                   "Every flight inflates it. Every landing lets it go."]},
        {"chip": "PART 2 · CORNERS", "title": "FORCE PILES UP", "accent": ["PILES"],
         "lines": ["Cut a hole, and the force has to flow around it.",
                   "At a sharp corner, it squeezes into one tiny spot."]},
        {"chip": "PLOT TWIST", "title": "THE COMET, 1954", "accent": ["COMET,"],
         "lines": ["In 1954, two Comets, the world's first jet airliners, broke apart in flight.",
                   "Tests found fatigue cracks growing from the corners of near-square openings."]},
        {"chip": "PART 3 · CURVES", "title": "SPREAD THE LOAD", "accent": ["SPREAD"],
         "lines": ["A curve lets the force flow around smoothly, with no single hot spot.",
                   "That's why airliner windows have rounded corners."]},
    ],
    "closer": {"title": "SQUARE CRACKS.\nROUND HOLDS.", "accent": ["ROUND"],
               "line": "Square corners crack. Round ones hold."},
}


def _timeline():
    p = os.environ.get("BW_TIMELINE")
    if p and os.path.exists(p):
        return json.load(open(p))
    lines = [l for c in SCRIPT["chapters"] for l in c["lines"]] + [SCRIPT["closer"]["line"]]
    durs = [len(l.split()) / 2.55 + 0.25 for l in lines]
    return build(SCRIPT, durs)


TL = _timeline()
story = Story.from_timeline(TL)
DUR = story.dur
C = [story.t_of(i) for i in range(len(story.chapters) + 1)]  # chapter starts, C[5] = closer
LN = [story.line_t(i) for i in range(len(story.lines))]
CRACK_T = LN[1][0] + 1.0        # hook: square window cracks
CUT_T = LN[5][0] + 0.2          # part 2: hole is cut
SHARP_T = LN[6][0] + 0.3        # part 2: sharp corner glows
COMET_T = LN[7][0]
TEAR_T = LN[8][1] - 0.6         # twist: panel tears

SQUARE = Hole(540, 900, 130, 170, r=6)
ROUND = Hole(540, 900, 130, 170, r=70)


def scene(t):
    img = grid()
    dr = D(img)
    if t < C[1]:  # ---------------- HOOK
        clouds(dr, t, 220, a=1)
        k = ease(seg(t, 0.2, 2.2))
        if t < LN[1][0]:
            airplane(dr, 520, 900, 0.86, t, windows="round", win_hl=9)
        else:
            # big square window cracking at its corners
            a = ease(seg(t, LN[1][0], LN[1][0] + 0.4))
            w, h = 150, 200
            dr.rect(540 - w - 30, 900 - h - 30, 540 + w + 30, 900 + h + 30, outline=mix(BGC, LINE, a), width=3, r=8)
            dr.rect(540 - w, 900 - h, 540 + w, 900 + h, outline=mix(BGC, LINE, a), width=4, r=2)
            cr = seg(t, CRACK_T, CRACK_T + 0.9)
            if cr > 0:
                for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    x, y = 540 + sx * w, 900 + sy * h
                    pts = [(x, y)]
                    for j in range(int(2 + 9 * cr)):
                        x += sx * (14 + 6 * ((j * 7) % 3))
                        y += sy * (10 + 7 * ((j * 5) % 3))
                        pts.append((x, y))
                    gline(dr, pts, BAD, 4, glow=1)
    elif t < C[2]:  # ---------------- PART 1: PRESSURE
        clouds(dr, t, 200)
        cyc = 0.5 - 0.5 * math.cos((t - LN[4][0]) * 2 * math.pi / 1.6) if t > LN[4][0] else 1.0
        infl = ease(seg(t, C[1] + 0.3, C[1] + 1.5)) * (cyc if t > LN[4][0] else 1)
        airplane(dr, 520, 860, 0.86, t, windows="round", inflate=infl, glow=0.4 * infl)
        if infl > 0.05:
            dr.text(520, 700, "CABIN PRESSURE PUSHES OUT", 26, mix(BGC, ACC, min(1, infl * 1.5)), weight="SemiBold")
        square_meter(dr, 640, 1130, fade_in_out(t, LN[3][0] + 0.3, C[2], 0.3), "1 m² OF SKIN", "≈ 5.5 TONNES")
        if t > LN[4][0]:
            n = int((t - LN[4][0]) / 1.6) + 1
            counter(dr, 300, 1120, "FLIGHTS", n, fade_in_out(t, LN[4][0], C[2], 0.3))
    elif t < C[3]:  # ---------------- PART 2: CORNERS
        cut = seg(t, CUT_T, CUT_T + 1.0)
        crowd = ease(seg(t, CUT_T + 0.9, CUT_T + 1.8))
        sharp = seg(t, SHARP_T, SHARP_T + 0.5)
        panel(dr, (150, 640, 930, 1160), t, hole=SQUARE if t > CUT_T else None, cut=cut if t > CUT_T else 0,
              crowd=crowd, hot=BAD)
        dr.text(540, 600, "FUSELAGE SKIN UNDER TENSION", 26, DIM, weight="SemiBold")
        if sharp > 0:
            qx, qy = SQUARE.corners()[2]
            dr.text(qx + 120, qy - 40, "HOT SPOT", 30, mix(BGC, BAD, sharp))
            dr.line([(qx + 60, qy - 30), (qx + 18, qy - 10)], mix(BGC, BAD, sharp), 3)
    elif t < C[4]:  # ---------------- TWIST: COMET
        if t < LN[8][0]:
            clouds(dr, t, 200)
            airplane(dr, 520, 880, 0.86, t, windows="square", crack=seg(t, COMET_T + 1.4, COMET_T + 3.0),
                     label="DE HAVILLAND COMET 1 · 1954", label_col=ACC)
        else:
            s0 = LN[8][0]
            crack = seg(t, s0 + 0.4, TEAR_T)
            tear = seg(t, TEAR_T, TEAR_T + 0.5)
            panel(dr, (150, 640, 930, 1160), t, hole=SQUARE, cut=1, crowd=1, hot=BAD, crack=crack, tear=tear)
            n = 1 + 3059 * ease(seg(t, s0 + 0.2, TEAR_T))
            counter(dr, 540, 1260, "PRESSURE CYCLES (TEST TANK)", n, fade_in_out(t, s0 + 0.2, C[4], 0.3),
                    col=BAD if tear > 0 else ACC)
    elif t < C[5]:  # ---------------- PART 3: CURVES
        if t < LN[10][0]:
            k = ease(seg(t, C[4], C[4] + 0.6))
            sq = Hole(310, 880, 95, 125, r=5)
            rd = Hole(770, 880, 95, 125, r=55)
            panel(dr, (120, 660, 500, 1100), t, hole=sq, crowd=1, hot=BAD, lines=11, pull=False, dim=0.0)
            panel(dr, (580, 660, 960, 1100), t, hole=rd, crowd=1, hot=GOOD, good=True, lines=11, pull=False)
            dr.text(310, 620, "SHARP", 32, BAD)
            dr.text(770, 620, "ROUNDED", 32, GOOD)
            dr.text(310, 1150, "PEAK AT ONE POINT", 24, mix(BGC, BAD, 0.9), weight="SemiBold")
            dr.text(770, 1150, "SPREAD ALONG THE CURVE", 24, mix(BGC, GOOD, 0.9), weight="SemiBold")
        else:
            clouds(dr, t, 120)
            window_closeup(dr, 540, 890, 150, 210, 110, t, glow=0.6, flow=ease(seg(t, LN[10][0], LN[10][0] + 0.8)),
                           ok=True)
    else:  # ---------------- CLOSER
        clouds(dr, t, 120)
        window_closeup(dr, 540, 890, 150, 210, 110, t, flow=1, ok=True)
    return img


CAM = None


def camera(t):
    keys = [(0, 1.0, 540, 960), (LN[0][1], 1.45, 640, 900), (LN[1][0], 1.0, 540, 960), (C[1], 1.0, 540, 960),
            (C[1] + 0.1, 1.0, 540, 930), (C[2] - 0.2, 1.08, 540, 930), (C[2], 1.0, 540, 930),
            (SHARP_T, 1.05, 560, 920), (SHARP_T + 0.8, 1.55, 640, 800), (C[3] - 0.1, 1.6, 640, 800),
            (C[3], 1.0, 540, 940), (LN[8][0] - 0.1, 1.06, 540, 920), (LN[8][0], 1.0, 540, 960),
            (TEAR_T, 1.12, 560, 900), (C[4], 1.0, 540, 930), (LN[10][0], 1.0, 540, 930), (LN[10][0] + 0.1, 1.0, 540, 930),
            (C[5], 1.15, 540, 900), (DUR, 1.22, 540, 900)]
    return cam_path(t, keys)


def frame(t):
    img = scene(t)
    z, cx, cy = camera(t)
    for t0, dur, amp in ((CRACK_T, 0.6, 10), (TEAR_T, 0.7, 14)):
        if t0 < t < t0 + dur:
            e = 1 - seg(t, t0, t0 + dur)
            cx += amp * e * math.sin(t * 90)
            cy += amp * 0.8 * e * math.cos(t * 77)
    return cam_crop(img, z, cx, cy)


def extra(d, t, A):
    pass


def post(img, t):
    for t0 in (CRACK_T, TEAR_T):
        if t0 < t < t0 + 0.5:
            img = Image.blend(img, Image.new("RGB", img.size, (150, 20, 20)), 0.24 * (1 - seg(t, t0, t0 + 0.5)))
    if t > C[5]:
        img = Image.blend(img, Image.new("RGB", img.size, (6, 10, 20)), 0.72 * seg(t, C[5], C[5] + 0.6))
    k = min(clamp01(t / 0.3), clamp01((DUR - t) / 0.4))
    if k < 1:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, k)
    return story.overlay(img, t, extra)


def audio(path):
    au = Audio(DUR, seed=31)
    au.pad(0, DUR, freqs=(73.4, 110, 138.6, 164.8), gain=0.05)
    au.bed(0, C[2], gain=0.09, smooth=30)  # cabin / wind hum
    au.bed(C[3], LN[8][0], gain=0.09, smooth=30)
    for c in C[1:5]:
        au.whoosh(c - 0.25, 0.5, 0.2)
        au.click(c, 2400, 0.25)
    au.crack(CRACK_T, 0.8)
    au.thunk(CRACK_T + 0.05, 0.8)
    for k in range(6):  # inflate / deflate breaths
        au.whoosh(LN[4][0] + k * 1.6, 0.8, 0.12, up=(k % 2 == 0))
    au.whoosh(CUT_T, 1.0, 0.15)
    au.buzz(SHARP_T, 0.12)
    tt = LN[8][0] + 0.2
    while tt < TEAR_T:
        au.click(tt, 1600, 0.12)
        tt += max(0.05, 0.35 * (1 - seg(tt, LN[8][0], TEAR_T)))
    au.crack(TEAR_T, 1.0)
    au.thunk(TEAR_T + 0.05, 1.0)
    au.chime(LN[10][0] + 0.3, 784, 0.2, 0.9)
    au.chime(C[5] + 0.1, 523, 0.25, 2.0)
    au.chime(C[5] + 0.1, 784, 0.18, 2.0)
    au.write(path)
