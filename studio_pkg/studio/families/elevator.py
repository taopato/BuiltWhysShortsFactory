"""Template family: ELEVATOR SAFETY (cable snap -> speed governor -> safety wedges).
Pure drawing functions with explicit state, used by v2/beats.py. Mechanism only, schematic (not to scale).

Physics used for the numbers on screen: 153 px = 1 m, so a = 1500 px/s^2 = 9.8 m/s^2 (free fall).
"""
import math
from bp import *

PX_M = 153.0
G = 1500.0
CAB_W, CAB_H = 400, 300
CAB_X = 340
TOP = 520
BOTTOM = 1420
ROPES = (452, 512, 568, 628)
RAIL_L, RAIL_R = 300, 780
STEEL = (150, 170, 196)
STEEL_D = (62, 78, 104)


def _rail_marks(dr, x, off):
    for k in range(-1, 18):
        y = TOP + (k * 56 + off) % (BOTTOM - TOP + 56)
        if TOP < y < BOTTOM:
            dr.line([(x - 12, y), (x + 12, y)], FAINT, 2)


def _shaft(dr, scroll):
    for x0, x1 in ((120, 232), (848, 960)):
        shade_rect(dr, x0, TOP, x1, BOTTOM, (30, 42, 70), (12, 18, 34), outline=DIM, width=2, rim=0.1)
        hatch(dr, x0 + 4, TOP + 4, x1 - 4, BOTTOM - 4, FAINT, 26)
    for x in (RAIL_L, RAIL_R):
        shade_rect(dr, x - 9, TOP, x + 9, BOTTOM, (176, 196, 222), (84, 100, 128), outline=LINE, width=2, rim=0.0)
        _rail_marks(dr, x, scroll)
    shade_rect(dr, 380, TOP, 700, TOP + 66, (66, 82, 114), (34, 44, 68), outline=LINE, width=3, r=8)
    dr.text(540, TOP + 33, "MACHINE ROOM", 30, DIM, weight="SemiBold")
    shade_rect(dr, 120, BOTTOM, 960, BOTTOM + 36, (110, 128, 156), (52, 64, 90), outline=LINE, width=3)


def _cab(dr, y, gear_glow=0.0, gear_col=GOOD, shake=0.0):
    x = CAB_X + shake
    soft_shadow(dr, x, y, x + CAB_W, y + CAB_H, spread=30, alpha=0.6, dx=0, dy=26)
    shade_rect(dr, x - 6, y - 16, x + CAB_W + 6, y, (170, 188, 214), (96, 112, 140), outline=LINE, width=3, r=4)
    shade_rect(dr, x, y, x + CAB_W, y + CAB_H, (74, 92, 126), (36, 46, 72), outline=LINE, width=4, r=14)
    shade_rect(dr, x + 20, y + 62, x + CAB_W / 2 - 4, y + CAB_H - 20, (88, 106, 140), (50, 62, 90), outline=DIM, width=2, r=6, rim=0.2)
    shade_rect(dr, x + CAB_W / 2 + 4, y + 62, x + CAB_W - 20, y + CAB_H - 20, (88, 106, 140), (50, 62, 90), outline=DIM, width=2, r=6, rim=0.2)
    shade_rect(dr, x + 22, y + 22, x + CAB_W - 22, y + 54, (22, 30, 50), (14, 20, 36), outline=DIM, width=2, r=6, rim=0.0)
    dr.text(x + CAB_W / 2 - 14, y + 38, "1", 28, ACC, weight="Black")
    dr.poly([(x + CAB_W / 2 + 6, y + 31), (x + CAB_W / 2 + 22, y + 31), (x + CAB_W / 2 + 14, y + 45)], fill=ACC)
    # a person inside: this is who the video is about
    px, py = x + 112, y + CAB_H - 36
    dr.ellipse(px, py - 142, 22, fill=mix(BGC, LINE, 0.85))
    dr.rect(px - 24, py - 112, px + 24, py - 30, fill=mix(BGC, LINE, 0.55), r=14)
    dr.rect(px - 18, py - 40, px - 2, py, fill=mix(BGC, LINE, 0.55), r=5)
    dr.rect(px + 2, py - 40, px + 18, py, fill=mix(BGC, LINE, 0.55), r=5)
    for sx, rx in ((x, RAIL_L), (x + CAB_W, RAIL_R)):
        bx = sx - 22 if sx == x else sx
        col = mix(DIM, gear_col, gear_glow)
        if gear_glow > 0:
            dr.rect(bx - 4, y + CAB_H - 74, bx + 26, y + CAB_H + 4, outline=mix(BGC, gear_col, 0.35 * gear_glow), width=9, r=8)
        shade_rect(dr, bx, y + CAB_H - 70, bx + 22, y + CAB_H, mix((50, 60, 84), col, 0.6 * gear_glow + 0.2), mix((26, 32, 50), col, 0.35 * gear_glow), outline=col, width=3, r=5, rim=0.2)
        dr.line([(rx + (8 if rx == RAIL_L else -8), y - 14), (bx + (22 if rx == RAIL_L else 0), y + CAB_H - 70)], mix(BGC, DIM, 0.8), 2)


def _frayed(dr, x, y, k):
    """broken rope end that curls away; k 0..1."""
    pts = [(x, y)]
    for i in range(1, 6):
        pts.append((x + (7 if i % 2 else -7) * (1 + k), y + i * 9))
    dr.line(pts, BAD, 4)


def shaft(dr, t, snap_t, drop_max=300.0, label_ok=None):
    """Hook beat. Cab hangs, all ropes snap at snap_t, cab drops, safety gear catches it."""
    fell = max(0.0, t - snap_t)
    d = min(0.5 * G * fell * fell, drop_max)
    t_hit = math.sqrt(2 * drop_max / G)
    caught = fell >= t_hit
    v = 0.0 if caught or fell <= 0 else G * fell
    y0 = 640
    sway = 0.0
    if t < snap_t:
        sway = 4.5 * math.sin(t * 38) * seg(t, 0, 0.12 + 1e-6) if t < 0.12 else 4.5 * math.sin(t * 38)
        sway *= 0.4 + 0.6 * seg(t, 0.0, snap_t)
    bounce = 0.0
    if caught:
        bounce = 9 * math.exp(-(fell - t_hit) * 7) * math.sin((fell - t_hit) * 38)
    cy = y0 + d + bounce + (sway * 0.25 if t < snap_t else 0)
    scroll = d * 0.0
    _shaft(dr, scroll)
    # ropes + beam
    dr.rect(404, TOP + 66, 676, TOP + 84, fill=mix(BGC, STEEL, 0.5), outline=LINE, width=2, r=4)
    for i, rx in enumerate(ROPES):
        top = TOP + 84
        if t < snap_t:
            xx = rx + (sway * 0.5 if i % 2 else -sway * 0.5)
            dr.line([(rx, top), (xx, cy - 14)], mix(LINE, STEEL, 0.5), 4)
            dr.line([(rx - 1, top), (xx - 1, cy - 14)], (206, 220, 240), 1)
            tension = 1 - seg(t, snap_t - 0.35, snap_t)
            if tension < 1:  # strands start to give
                dr.line([(rx, top + 140), (rx + 6, top + 150)], mix(LINE, BAD, 1 - tension), 3)
        else:
            cut = top + 150 + 20 * i
            dr.line([(rx, top), (rx, cut)], mix(LINE, STEEL, 0.5), 4)
            _frayed(dr, rx, cut, seg(fell, 0, 0.3))
            if i % 2 == 0:  # lower stubs whip down with the cab
                dr.line([(rx, cy - 14), (rx - 8, cy - 14 - 40 * (1 - seg(fell, 0, 0.5)))], mix(LINE, BAD, 0.6), 4)
    glow = seg(fell, t_hit - 0.05, t_hit + 0.05) * (1 if caught else 0)
    _cab(dr, cy, glow, GOOD)
    # speed streaks while falling
    if 0 < fell and not caught:
        for j in range(7):
            sx = CAB_X + 30 + j * 55
            L = 30 + 80 * (fell / t_hit)
            dr.line([(sx, cy - 30 - L), (sx, cy - 30)], mix(BGC, WATER, 0.5), 3)
    # speed readout
    ms = v / PX_M
    col = BAD if ms > 0.5 else (GOOD if caught else LINE)
    if caught:
        dr.text(540, 1326, "STOPPED", 44, mix(BGC, GOOD, seg(fell, t_hit + 0.05, t_hit + 0.4)), weight="Black")
    else:
        dr.text(540, 1326, "SPEED", 32, DIM, weight="SemiBold")
    dr.text(540, 1388, f"{ms:0.1f} m/s" if not caught else "0.0 m/s", 64, col, weight="Black")
    return {"fell": fell, "caught": caught, "t_hit": t_hit}


def governor(dr, t, e, trip_speed=0.8):
    """Speed governor: a wheel at the top spins with the car's speed; flyweights swing out; at trip speed a jaw locks the rope.
    e = time the car starts to run away. Returns state dict."""
    def sp_at(x):                         # relative speed: idles at 0.3, runs away after e, 1.0 = trip limit
        return 0.3 * ease(seg(x, 0, 0.5)) + 0.95 * ease(seg(x, e, e + 1.9))
    sp = sp_at(t)
    sp_n = sp / 1.25
    ph, n = 0.0, 80
    for i in range(n):
        ph += sp_at(t * (i + 0.5) / n) * 9.0 * (t / n)
    jam = seg(t, e + 1.45, e + 1.7) if sp >= 1.0 else 0.0
    cx, cy, R = 540, 880, 205
    # frame
    soft_shadow(dr, 200, 600, 880, 1180, spread=34, alpha=0.5, dx=0, dy=22)
    shade_rect(dr, 200, 600, 880, 1180, (30, 42, 70), (16, 24, 44), outline=DIM, width=2, r=18, rim=0.2)
    dr.text(540, 646, "SPEED GOVERNOR", 32, LINE, weight="SemiBold")
    # rope loop (left goes to the car) with moving ticks
    rope_v = 0 if jam > 0.9 else sp_n
    off = (ph * 18) % 40
    dr.line([(cx - R, cy), (cx - R, 1260)], STEEL, 5)
    dr.line([(cx + R, cy), (cx + R, 1260)], STEEL, 5)
    for i in range(-1, 12):
        y = cy + 30 + (i * 40 + (0 if jam > 0.9 else off)) % 400
        if y < 1250:
            dr.line([(cx - R - 12, y), (cx - R + 12, y)], mix(BGC, LINE, 0.6), 3)
            dr.line([(cx + R - 12, y), (cx + R + 12, y)], mix(BGC, LINE, 0.6), 3)
    dr.text(cx - R, 1292, "TO CAR", 30, DIM, weight="SemiBold")
    dr.text(cx + R, 1292, "BACK UP", 30, DIM, weight="SemiBold")
    # wheel
    dr.ellipse(cx, cy + 14, R + 20, fill=(6, 10, 20))
    dr.ellipse(cx, cy, R + 18, fill=(92, 110, 140), outline=LINE, width=4)
    dr.arc(cx, cy, R + 8, 200, 290, (210, 224, 244), 5)
    dr.ellipse(cx, cy, R - 24, fill=(14, 22, 40), outline=DIM, width=3)
    for a0 in range(0, 360, 30):
        a = math.radians(a0) + ph
        dr.line([(cx + (R - 24) * math.cos(a), cy + (R - 24) * math.sin(a)), (cx + (R + 18) * math.cos(a), cy + (R + 18) * math.sin(a))], mix(BGC, DIM, 0.8), 3)
    # flyweights
    spread = ease(clamp01(sp / 1.0))
    for a0 in (0, 180, 90, 270):
        a = ph + math.radians(a0)
        r_w = 52 + 100 * spread
        hot = spread > 0.9
        ax, ay = cx + 28 * math.cos(a), cy + 28 * math.sin(a)
        wx, wy = cx + r_w * math.cos(a), cy + r_w * math.sin(a)
        dr.line([(ax, ay), (wx, wy)], LINE, 8)
        wc = BAD if hot else ACC
        dr.ellipse(wx, wy, 34, fill=mix((20, 26, 44), wc, 0.7), outline=wc, width=4)
        dr.ellipse(wx - 9, wy - 10, 11, fill=mix(wc, (255, 255, 255), 0.55))
    dr.ellipse(cx, cy, 30, fill=mix(BGC, LINE, 0.4), outline=LINE, width=3)
    # trip ring: at full swing the weights hit a catch
    gcircle(dr, cx, cy, 160, mix(BGC, BAD, 0.8 * spread if spread > 0.9 else 0.0), 3, glow=0.6 if spread > 0.9 else 0.0)
    dr.text(cx - 70, 1146, "FLYWEIGHTS", 32, mix(ACC, BAD, spread), weight="SemiBold")
    # jaws that clamp the rope on the right side
    gap = 54 * (1 - ease(jam)) + 4
    jy = 1090
    for sgn in (-1, 1):
        x0 = cx + R + sgn * gap
        xa, xb = (x0 - 54, x0) if sgn < 0 else (x0, x0 + 54)
        dr.rect(xa, jy - 50, xb, jy + 50, fill=mix(BGC, BAD, 0.5 if jam > 0 else 0.15), outline=BAD if jam > 0.5 else DIM, width=3, r=6)
    if jam > 0.5:
        gline(dr, [(cx + R, jy - 56), (cx + R, jy + 56)], BAD, 3, glow=1)
        dr.text(cx + R + 20, 1146, "LOCKED", 36, BAD, weight="Black")
    # speed bar with trip mark
    bx0, bx1, by = 220, 860, 1380
    dr.text(bx0, by - 34, "CAR SPEED", 30, LINE, anchor="lm", weight="SemiBold")
    dr.rect(bx0, by, bx1, by + 22, fill=(30, 44, 72), r=11)
    fw = (bx1 - bx0) * clamp01(sp / 1.25)
    if fw > 4:
        dr.rect(bx0, by, bx0 + fw, by + 22, fill=BAD if sp >= 1.0 else ACC, r=11)
    tx = bx0 + (bx1 - bx0) * (1.0 / 1.25)
    dr.line([(tx, by - 14), (tx, by + 36)], LINE, 4)
    dr.text(tx, by + 58, "TRIP LIMIT", 30, LINE, weight="SemiBold")
    return {"sp": sp, "jam": jam}


def _xh(y, gy):
    return 500 - (y - gy) * 52 / 330.0


def safety_gear(dr, t, e, v0=620.0, engage_dur=0.7):
    """Cross-section: rail in the middle, housing fixed to the car, wedges pulled up an incline until they squeeze the rail."""
    u_max = 22 / (52 / 330.0)  # ~140 px of travel to touch the rail
    u = u_max * ease(seg(t, e, e + engage_dur))
    touch = seg(t, e + engage_dur - 0.12, e + engage_dur)
    # car speed: runs at v0 until the wedges bite, then friction stops it
    t_bite = e + engage_dur
    t_stop = t_bite + 1.0

    def vel(s):
        return v0 * (1 - ease(seg(s, t_bite, t_stop)))
    off, n = 0.0, 50
    for i in range(n):
        off += vel(t * (i + 0.5) / n) * (t / n)
    vnow = vel(t)
    gy = 700 + 60 * touch * (1 - seg(t, t_stop, t_stop + 0.3))
    # rail (scrolls upward relative to the car because the car is falling)
    RB = 1330
    shade_rect(dr, 516, TOP, 564, RB, (186, 204, 228), (88, 104, 134), outline=LINE, width=3, rim=0.0)
    for k in range(-2, 22):
        y = TOP + ((k * 48 - off) % (BOTTOM - TOP + 96)) - 48
        if TOP < y < RB:
            dr.line([(526, y), (554, y)], DIM, 3)
    dr.text(540, TOP - 24, "GUIDE RAIL", 32, LINE, weight="SemiBold")
    sparks_pts = []
    for sgn in (-1, 1):
        def X(x):
            return x if sgn < 0 else 1080 - x
        # housing (fixed to the car)
        top_y, bot_y = gy - 10, gy + 340
        poly = [(X(250), top_y), (X(_xh(top_y, gy)), top_y), (X(_xh(bot_y, gy)), bot_y), (X(250), bot_y)]
        dr.poly(poly, fill=mix(BGC, LINE, 0.07), outline=LINE, width=3)
        # car frame
        fx0, fx1 = min(X(120), X(250)), max(X(120), X(250))
        soft_shadow(dr, fx0, top_y - 30, fx1, bot_y + 30, spread=28, alpha=0.55, dx=0, dy=20)
        shade_rect(dr, fx0, top_y - 30, fx1, bot_y + 30, (74, 92, 126), (34, 44, 70), outline=LINE, width=3, r=10)
        # wedge: rigid, slides up the incline
        yt = gy + 60 - u
        yb = yt + 260
        x_in = 496 + u * 52 / 330.0
        w = [(X(_xh(yt, gy)), yt), (X(min(x_in, 518)), yt), (X(min(x_in, 518)), yb), (X(_xh(yb, gy)), yb)]
        hot = mix(ACC, BAD, touch)
        dr.poly(w, fill=mix((40, 48, 72), hot, 0.55), outline=hot, width=4)
        dr.line([(X(min(x_in, 518) - 5), yt + 8), (X(min(x_in, 518) - 5), yb - 8)], mix(hot, (255, 255, 255), 0.5), 2)
        # lifting rod pulled by the locked governor rope
        rx = X(436)
        dr.line([(rx, yb), (rx, yb + 90)], mix(LINE, GOOD, 0.8), 6)
        if 0 < seg(t, e, e + 0.5):
            ay = yb + 100
            dr.poly([(rx, ay - 36), (rx - 14, ay - 8), (rx + 14, ay - 8)], fill=GOOD)
        if touch > 0.2 and vnow > 8:
            sparks_pts.append((X(518 if sgn < 0 else 562), gy + 60 + 130))
    # sparks
    if sparks_pts and vnow > 8:
        for (sx, sy) in sparks_pts:
            for j in range(9):
                ph_ = (t * 9 + j * 0.37) % 1.0
                ang = math.radians(-110 + j * 28) + (0 if sx < 540 else math.pi * 0)
                L1 = 18 + 42 * ph_
                dx, dy = math.cos(ang) * L1, math.sin(ang) * L1 * -0.6 + 40 * ph_
                dr.line([(sx + (-1 if sx < 540 else 1) * 10 * ph_, sy + 40 * ph_), (sx + dx * (-1 if sx < 540 else 1), sy + dy)],
                        mix(ACC, (255, 255, 255), 0.4), 3)
    dr.text(185, gy + 400, "CAR", 34, LINE, weight="SemiBold")
    dr.text(420, gy + 440, "WEDGE", 34, mix(ACC, BAD, touch), weight="SemiBold")
    if touch > 0.5:
        dr.text(668, gy + 440, "FRICTION", 34, BAD, weight="Black")
    ms = vnow / PX_M
    stopped = vnow < 8 and t > t_stop
    col = GOOD if stopped else (BAD if ms > 1.0 else ACC)
    dr.text(540, 1376, "STOPPED" if stopped else "SPEED", 34 if not stopped else 44, GOOD if stopped else DIM, weight="Black" if stopped else "SemiBold")
    dr.text(540, 1432, f"{ms:0.1f} m/s", 56, col, weight="Black")
    return {"v": vnow, "touch": touch, "stop": t_stop - t}
