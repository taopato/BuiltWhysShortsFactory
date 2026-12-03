"""Template family: STAPLER (side cut-away + front close-up of the anvil fold). Schematic, not to scale.

Side view: the head (magazine + top arm) hinges at the back pivot. Press = the head swings down onto the paper,
then the driver blade pushes the front staple through it; release = head swings up, the feed spring slides the strip.
Front view: the anvil's two curved grooves fold the staple legs inward (permanent) or outward (pinning).
"""
import math
from bp import *

PIVOT = (222, 1104)
OPEN_DEG = 8.0
PITCH = 14
STEEL_A, STEEL_B = (186, 202, 226), (92, 108, 138)
PAPER = (236, 238, 242)


def _rot(x, y, a):
    px, py = PIVOT
    c, s = math.cos(a), math.sin(a)
    return (px + (x - px) * c + (y - py) * s, py - (x - px) * s + (y - py) * c)


def _poly(dr, pts, a, **kw):
    dr.poly([_rot(x, y, a) for x, y in pts], **kw)


def side(dr, open_k, drive, feed, t, labels=True, crush=0.0):
    """open_k 1 = head raised, 0 = on the paper; drive 0..1 = blade travel; feed 0..1 = strip slides one staple."""
    a = math.radians(OPEN_DEG * open_k)
    # base, anvil, paper (fixed)
    soft_shadow(dr, 160, 1180, 910, 1232, spread=22, alpha=0.5, dx=0, dy=16)
    shade_rect(dr, 160, 1180, 910, 1232, (120, 132, 156), (62, 72, 96), outline=LINE, width=3, r=14)
    shade_rect(dr, 806, 1166, 874, 1182, (230, 200, 120), (170, 130, 60), outline=ACC, width=2, r=3)
    for k in range(3):
        dr.line([(816 + k * 20, 1170), (826 + k * 20, 1178)], (110, 80, 30), 3)
    dr.rect(600, 1148, 1010, 1166, fill=PAPER, outline=(170, 176, 190), width=2)
    dr.line([(600, 1157), (1010, 1157)], (190, 196, 206), 2)
    # head: magazine channel
    dy = 60 * drive
    mag = [(236, 1078), (886, 1078), (886, 1146), (236, 1146)]
    _poly(dr, mag, a, fill=(52, 62, 86), outline=LINE, width=3)
    # staple strip (moves forward by one pitch while feeding)
    shift = PITCH * feed
    for i in range(30):
        x = 834 - PITCH - i * PITCH + shift
        if x < 300:
            break
        _poly(dr, [(x - 4, 1086), (x + 4, 1086), (x + 4, 1140), (x - 4, 1140)], a, fill=(200, 208, 222), outline=(120, 130, 150), width=1)
    # front staple (driven)
    if drive > 0 or feed < 0.5:
        sy = 1086 + dy
        legs_end = min(1140 + dy, 1166)
        _poly(dr, [(830, sy), (838, sy), (838, legs_end), (830, legs_end)], a, fill=(236, 240, 250), outline=ACC, width=2)
        if 1140 + dy > 1166:  # legs reached the anvil: the curl shows under the paper
            curl = min(1.0, (1140 + dy - 1166) / 14)
            gline(dr, [(834, 1166), (834 - 10 * curl, 1174), (834 - 26 * curl, 1172)], ACC, 4, glow=0.6)
    # pusher + feed spring
    end_x = 834 - PITCH * 30 + shift
    px = max(250, end_x)
    _poly(dr, [(px - 30, 1088), (px, 1088), (px, 1138), (px - 30, 1138)], a, fill=(120, 140, 175), outline=LINE, width=2)
    pts = [_rot(244 + (px - 30 - 244) * k / 16, 1113 + (10 if k % 2 else -10), a) for k in range(17)]
    dr.line(pts, mix(LINE, ACC, 0.4), 3)
    # top arm + driver blade
    arm = [(206, 1010), (896, 1010), (912, 1036), (896, 1066), (206, 1066)]
    soft_shadow(dr, 206, 1010, 900, 1066, spread=12, alpha=0.35, dx=0, dy=10)
    _poly(dr, arm, a, fill=(170, 52, 52), outline=(255, 140, 140), width=3)
    _poly(dr, [(230, 1018), (880, 1018), (880, 1026), (230, 1026)], a, fill=(220, 100, 100))
    _poly(dr, [(826, 1066), (842, 1066), (842, 1084 + dy), (826, 1084 + dy)], a, fill=STEEL_A, outline=LINE, width=2)
    # pivot
    dr.ellipse(PIVOT[0], PIVOT[1], 22, fill=(90, 104, 132), outline=LINE, width=3)
    dr.ellipse(PIVOT[0], PIVOT[1], 7, fill=BGC)
    if labels:
        fx, fy = _rot(860, 1000, a)
        dr.text(fx - 120, fy - 30, "PRESS HERE", 30, mix(DIM, BAD, 0.6), weight="SemiBold")
        dr.text(840, 1268, "ANVIL", 30, ACC, weight="SemiBold")
        dr.text(222, 1268, "HINGE", 30, DIM, weight="SemiBold")
        dr.text(520, 1268, "FEED SPRING", 30, mix(DIM, ACC, 0.5), weight="SemiBold")
    if crush > 0:
        dr.ellipse(834, 1158, 30 + 40 * crush, outline=mix(BGC, ACC, 1 - crush), width=4)


def _leg(x0, top, depth, side_sign, fold, outward):
    """One staple leg: straight down through the paper, then following the anvil groove."""
    pts = [(x0, top)]
    straight = min(depth, 210)
    pts.append((x0, top + straight))
    if depth > 210 and fold > 0:
        r = 70
        direction = -side_sign if not outward else side_sign  # inward = towards the centre
        cx = x0 + direction * r
        cy = top + 210
        sweep = math.pi * 0.95 * fold
        for i in range(1, 13):
            ang = sweep * i / 12
            pts.append((cx - direction * r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def front(dr, k, outward=False, t=0.0):
    """k 0..1: legs pierce the paper (0..0.55), then fold along the anvil grooves (0.55..1)."""
    left, right, top = 380, 700, 690
    depth = 260 * min(1.0, k / 0.55)
    fold = seg(k, 0.55, 1.0)
    # paper stack
    shade_rect(dr, 150, 820, 930, 900, (244, 246, 250), (204, 210, 222), outline=(160, 168, 184), width=2, rim=0.0)
    for i in range(1, 5):
        dr.line([(150, 820 + i * 16), (930, 820 + i * 16)], (176, 184, 200), 2)
    dr.text(860, 800, "PAPER", 28, (200, 206, 220), anchor="rm", weight="SemiBold")
    # anvil with grooves
    shade_rect(dr, 230, 900, 850, 1010, (230, 200, 120), (160, 120, 50), outline=ACC, width=3, rim=0.2)
    for x0, s in ((left, -1), (right, 1)):
        d = (s if outward else -s)
        dr.arc(x0 + d * 70, 900, 70, 0, 180, (110, 80, 30), 10)
    dr.text(540, 1060, "ANVIL · " + ("PINNING SIDE" if outward else "STAPLING SIDE"), 32, ACC, weight="Black")
    # crown above the paper
    crown_y = top + 0
    gline(dr, [(left, crown_y), (right, crown_y)], (236, 240, 250), 14, glow=0.3)
    for x0, s in ((left, -1), (right, 1)):
        gline(dr, _leg(x0, crown_y, depth, s, fold, outward), (236, 240, 250), 14, glow=0.3 + 0.5 * fold)
    if fold > 0.9:
        txt = "LEGS FOLD OUT: EASY TO PULL" if outward else "LEGS FOLD IN: LOCKED"
        dr.text(540, 1140, txt, 38, GOOD if not outward else WATER, weight="Black")
    return {"fold": fold}
