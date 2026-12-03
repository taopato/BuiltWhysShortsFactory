"""Template family: SEATBELT (crash scene + retractor cut-away + pretensioner). Stylised, not to scale.

Facts drawn (see storyboard claims): a retractor has two locks -- a vehicle-sensitive one (a ball/pendulum that moves
when the car decelerates hard) and a webbing-sensitive one (a flyweight that swings out when the belt is pulled fast);
either one pushes a pawl into a ratchet wheel on the spool. Many cars add a pyrotechnic pretensioner that fires in a
crash and winds the belt tight.
"""
import math
from bp import *

ROAD_Y = 1250
BELT = (255, 200, 70)
LOCK = (90, 230, 150)
NIGHT = (8, 12, 26)
CAR_A, CAR_B = (70, 110, 170), (30, 52, 96)
SPOOL_C = (540, 950)
TEETH = 18


# ---------------------------------------------------------------- crash scene
def _rot(pts, cx, cy, a):
    c, s = math.cos(a), math.sin(a)
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pts]


def crash(dr, t, e, ghost=True, slowmo=True, safe_only=False):
    """Car cruises at night; at time e it stops dead. The belted passenger is held; a ghost without a belt flies on."""
    v0 = 1100.0
    k = seg(t, e, e + 0.35)
    # road offset = integral of speed (constant, then eased to 0)
    off = v0 * min(t, e) + (v0 * 0.35 * (k - k * k / 2) if t > e else 0)
    # sky + distant city glow
    dr.rect(0, 560, 1080, ROAD_Y, fill=NIGHT)
    for i in range(14):
        x = (i * 97 - off * 0.08) % 1180 - 50
        h = 40 + (i * 37) % 90
        dr.rect(x, ROAD_Y - 60 - h, x + 60, ROAD_Y - 60, fill=(16, 24, 46))
        for w in range(3):
            dr.rect(x + 10 + w * 16, ROAD_Y - 50 - h + 12, x + 18 + w * 16, ROAD_Y - 50 - h + 20, fill=(70, 70, 40))
    # road
    shade_rect(dr, 0, ROAD_Y, 1080, 1420, (36, 40, 52), (16, 18, 26), rim=0.0)
    for i in range(10):
        x = (i * 170 - off) % 1360 - 140
        dr.rect(x, ROAD_Y + 70, x + 90, ROAD_Y + 80, fill=(200, 200, 170))
    moving = 1 - k
    if moving > 0.05:  # speed streaks
        for i in range(9):
            y = 640 + i * 52
            x = (i * 233 - off * 1.4) % 1300 - 100
            dr.line([(x, y), (x + 160 * moving, y)], mix(NIGHT, LINE, 0.25 * moving), 3)
    # car body pitches forward on the stop, then settles
    pitch = 0.05 * math.sin(math.pi * seg(t, e, e + 0.6)) * (1 - 0.6 * seg(t, e + 0.3, e + 1.2))
    cx, cy = 540, 1100
    body = [(170, 1160), (180, 1080), (300, 1060), (410, 965), (650, 955), (780, 1040), (900, 1060), (915, 1160)]
    glass = [(425, 985), (640, 976), (745, 1042), (415, 1046)]
    # headlight beam
    beam = _rot([(905, 1085), (1100, 1010), (1100, 1200)], cx, cy, pitch)
    dr.poly(beam, fill=mix(NIGHT, (255, 240, 190), 0.18))
    if t > e:  # skid marks + tyre smoke behind both wheels
        sk = ease(seg(t, e, e + 0.35))
        for wx in (330, 760):
            dr.line([(wx - 160 * sk, 1232), (wx, 1232)], (8, 8, 10), 10)
        sm = seg(t, e, e + 1.6)
        for i in range(6):
            r = 18 + 70 * sm * (0.5 + 0.12 * i)
            dr.ellipse(300 - 40 * i * sm, 1200 - 30 * i * sm, r, fill=mix(NIGHT, (120, 124, 136), 0.35 * (1 - sm)))
    soft_shadow(dr, 180, 1150, 910, 1180, spread=26, alpha=0.6, dx=0, dy=20)
    dr.poly(_rot(body, cx, cy, pitch), fill=CAR_B, outline=(140, 180, 230), width=4)
    dr.line(_rot([(300, 1062), (410, 968), (650, 958), (780, 1042)], cx, cy, pitch), (170, 205, 245), 3)
    dr.poly(_rot(glass, cx, cy, pitch), fill=(24, 40, 70), outline=(110, 150, 200), width=3)
    for wx in (330, 760):  # wheel arches
        ax, ay = _rot([(wx, 1166)], cx, cy, pitch)[0]
        dr.ellipse(ax, ay, 80, fill=(10, 14, 24))
    dr.line(_rot([(560, 1050), (560, 1150)], cx, cy, pitch), (110, 150, 200), 2)        # door seam
    dr.poly(_rot([(760, 1040), (790, 1030), (796, 1052), (764, 1056)], cx, cy, pitch), fill=CAR_A)  # mirror
    tl = _rot([(178, 1090)], cx, cy, pitch)[0]                                            # tail light
    brake = seg(t, e - 0.05, e + 0.05)
    dr.ellipse(tl[0], tl[1], 14 + 30 * brake, fill=mix((90, 20, 24), (255, 60, 60), 0.4 + 0.6 * brake))
    hl = _rot([(906, 1086)], cx, cy, pitch)[0]
    dr.ellipse(hl[0], hl[1], 16, fill=(255, 245, 210))
    # passenger inside the window: lurches forward, belt pulls back
    lurch = 46 * math.sin(math.pi * seg(t, e, e + 0.45)) * (1 if t < e + 0.45 else 0)
    hx, hy = _rot([(540 + lurch, 1000 + lurch * 0.2)], cx, cy, pitch)[0]
    sx, sy = _rot([(548 + lurch * 0.6, 1034)], cx, cy, pitch)[0]
    hip = _rot([(520, 1110)], cx, cy, pitch)[0]
    if ghost and not safe_only and t > e:  # what happens WITHOUT the belt (fades out)
        g = seg(t, e, e + 0.5)
        fade = 1 - seg(t, e + 0.7, e + 1.4)
        gx = hx + 150 * ease(g)
        dr.ellipse(gx, hy - 10 * g, 24, fill=mix(NIGHT, BAD, 0.45 * fade))
        dr.line([(gx, hy + 20), (hip[0] + 110 * ease(g), hip[1] - 20)], mix(NIGHT, BAD, 0.45 * fade), 26)
        if g > 0.6:
            dr.text(gx + 70, hy - 40, "NO BELT", 34, mix(NIGHT, BAD, fade), weight="Black")
    seat = _rot([(470, 995), (505, 990), (500, 1120), (462, 1124)], cx, cy, pitch)
    dr.poly(seat, fill=(40, 46, 60), outline=(90, 100, 120), width=2)                     # seat back
    dr.line([(sx, sy), hip], (150, 160, 180), 30)            # torso
    hand = _rot([(640 + lurch * 0.8, 1060)], cx, cy, pitch)[0]
    dr.line([(sx + 6, sy + 10), hand], (140, 150, 170), 16)                               # arm to the wheel
    dr.ellipse(hx, hy, 26, fill=(205, 212, 226), outline=LINE, width=2)  # head
    locked = t > e + 0.08
    bc = LOCK if locked else BELT
    gline(dr, [(sx + 18, sy - 18), (hip[0] - 16, hip[1] + 6)], bc, 9, glow=0.9 if locked else 0.4)
    # wheels (spin with the road)
    for wx in (330, 760):
        wcx, wcy = _rot([(wx, 1168)], cx, cy, pitch)[0]
        dr.ellipse(wcx, wcy, 64, fill=(18, 20, 26), outline=(90, 96, 110), width=4)
        dr.ellipse(wcx, wcy, 38, fill=(70, 78, 96), outline=(160, 170, 190), width=3)
        a0 = off / 64
        for s in range(5):
            a = a0 + s * 2 * math.pi / 5
            dr.line([(wcx, wcy), (wcx + 34 * math.cos(a), wcy + 34 * math.sin(a))], (180, 188, 205), 4)
    if t > e and not safe_only:
        a = seg(t, e + 0.08, e + 0.4)
        dr.text(hx - 40, hy - 92, "LOCKED", 44, mix(NIGHT, LOCK, a), weight="Black")
    if slowmo and e < t < e + 2.5:
        dr.text(1000, 610, "SLOW MOTION", 26, mix(NIGHT, LINE, 0.8), anchor="rm", weight="SemiBold")
    return {"pitch": pitch}


# ---------------------------------------------------------------- retractor
def _ratchet(cx, cy, r, ang):
    pts = []
    p = 2 * math.pi / TEETH
    for i in range(TEETH):
        a = ang + i * p
        pts += [(cx + (r - 26) * math.cos(a), cy + (r - 26) * math.sin(a)),
                (cx + r * math.cos(a + p * 0.82), cy + r * math.sin(a + p * 0.82))]
    return pts


def retractor(dr, t, spool_ang, pawl=0.0, ball=0.0, fly=0.0, payout=0.0, pretension=0.0, labels=True):
    """Cut-away retractor. pawl 0..1 engaged; ball 0..1 rolled forward; fly 0..1 flyweight swung out;
    payout 0..1 = belt pulled out (thinner roll); pretension 0..1 = charge fired, belt wound back."""
    cx, cy = SPOOL_C
    # housing
    soft_shadow(dr, 250, 640, 830, 1290, spread=30, alpha=0.5, dx=0, dy=24)
    shade_rect(dr, 250, 640, 830, 1290, (40, 50, 74), (20, 26, 42), outline=DIM, width=3, r=34, rim=0.15)
    # webbing out of the top
    roll_r = 150 - 50 * payout
    wx = cx - roll_r
    strap_top = 540
    shade_rect(dr, wx - 24, strap_top, wx + 24, cy, BELT, (180, 130, 40), outline=(255, 230, 150), width=2, rim=0.2)
    arrow_dir = -1 if pretension > 0 else 1
    if (payout > 0.01 and pretension == 0) or pretension > 0:
        ay = 600
        dr.poly([(wx - 60, ay + 20 * arrow_dir), (wx - 44, ay - 20 * arrow_dir), (wx - 76, ay - 20 * arrow_dir)],
                fill=BELT if pretension == 0 else LOCK)
    # ratchet wheel (turns with the spool)
    locked_col = mix((150, 166, 196), LOCK, pawl)
    dr.poly(_ratchet(cx, cy, 228, spool_ang), fill=mix((60, 72, 96), LOCK, 0.25 * pawl), outline=locked_col, width=3)
    # webbing roll
    dr.ellipse(cx, cy, roll_r, fill=(150, 110, 40), outline=(255, 214, 120), width=3)
    for i in range(1, 7):
        rr = roll_r * (1 - i / 7.5)
        dr.ellipse(cx, cy, rr, outline=(120, 86, 30), width=2)
    # flyweight on the hub (webbing-sensitive lock)
    fa = spool_ang + math.pi / 3
    fr = 40 + 50 * fly
    fxp, fyp = cx + fr * math.cos(fa), cy + fr * math.sin(fa)
    dr.line([(cx, cy), (fxp, fyp)], (200, 208, 226), 8)
    dr.ellipse(fxp, fyp, 20, fill=mix((110, 120, 140), BAD, fly), outline=LINE, width=2)
    dr.ellipse(cx, cy, 30, fill=(90, 104, 132), outline=LINE, width=3)
    # pawl (pivot lower right), tip swings into the teeth
    px, py = 760, 1170
    a_rest, a_lock = math.radians(-150), math.radians(-128)
    a = lerp(a_rest, a_lock, pawl)
    tipx, tipy = px + 150 * math.cos(a), py + 150 * math.sin(a)
    dr.line([(px, py), (tipx, tipy)], mix((170, 180, 200), LOCK, pawl), 22)
    dr.ellipse(px, py, 16, fill=(90, 104, 132), outline=LINE, width=3)
    if pawl > 0.9:
        gline(dr, [(tipx - 6, tipy - 6), (tipx + 6, tipy + 6)], LOCK, 6, glow=1)
    # ball sensor (vehicle-sensitive lock)
    bx0, by0 = 640, 1240
    dr.arc(bx0, by0 - 40, 46, 20, 160, DIM, 5)
    bxp = bx0 + 32 * ball
    byp = by0 - 22 - 18 * ball
    dr.ellipse(bxp, byp, 22, fill=mix((180, 186, 200), WATER, ball), outline=LINE, width=2)
    # pretensioner: gas charge + piston
    if pretension > 0:
        g = seg(pretension, 0, 0.3)
        dr.rect(290, 1180, 470, 1240, fill=(70, 76, 92), outline=LINE, width=2, r=10)
        dr.ellipse(310, 1210, 18 + 30 * g * (1 - seg(pretension, 0.3, 0.8)), fill=mix(BGC, (255, 160, 60), 1 - seg(pretension, 0.4, 1.0)))
        px2 = 330 + 120 * ease(seg(pretension, 0.1, 0.6))
        dr.rect(px2, 1190, px2 + 30, 1230, fill=(200, 206, 220), outline=LINE, width=2)
    if labels:
        dr.text(wx, strap_top - 22, "BELT", 30, BELT, weight="Black")
        dr.text(cx + 250, cy - 250, "RATCHET", 28, mix(DIM, LOCK, pawl), weight="SemiBold")
        dr.text(px + 30, py + 50, "PAWL", 28, mix(DIM, LOCK, pawl), weight="SemiBold")
        dr.text(bx0, by0 + 34, "BALL", 28, mix(DIM, WATER, ball), weight="SemiBold")
        if fly > 0.3:
            dr.text(cx - 230, cy + 250, "FLYWEIGHT", 28, mix(DIM, BAD, fly), weight="SemiBold")
        if pretension > 0:
            dr.text(380, 1280, "CHARGE", 26, (255, 170, 80), weight="SemiBold")
    status = "LOCKED" if pawl > 0.9 else ("WOUND TIGHT" if pretension > 0.6 else "FREE")
    col = LOCK if status != "FREE" else LINE
    dr.text(540, 1360, status, 48, col, weight="Black")
