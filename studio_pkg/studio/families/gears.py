"""Template family: GEARS (spur-gear ratios, direction, a two-speed gearbox). Schematic, not to scale.

Meshing is geometric, not faked: pitch radius = MOD * teeth / 2, centre distance = r1 + r2, the driven gear turns
-N1/N2 times the driver's angle and starts half a tooth out of phase so the teeth interleave.
"""
import math
from bp import *

MOD = 14.0                       # tooth size (module) in canvas px
METAL_A = (150, 168, 198)
METAL_B = (96, 112, 142)
DRIVE = ACC
LOAD = (90, 200, 255)


def pitch_r(n):
    return MOD * n / 2.0


def gear_poly(cx, cy, n, angle):
    """Outline points of a spur gear with n teeth; tooth 0 points along `angle`."""
    rp = pitch_r(n)
    r_tip, r_root = rp + MOD, rp - 1.25 * MOD
    p = 2 * math.pi / n
    pts = []
    for k in range(n):
        a0 = angle + k * p
        for r, da in ((r_root, -0.32), (r_tip, -0.17), (r_tip, 0.17), (r_root, 0.32)):
            pts.append((cx + r * math.cos(a0 + da * p), cy + r * math.sin(a0 + da * p)))
    return pts


def gear(dr, cx, cy, n, angle, tint=METAL_A, glow=0.0, label="", label_col=LINE, marker=True, label_above=False):
    rp = pitch_r(n)
    dr.ellipse(cx + 8, cy + 18, rp + MOD + 6, fill=(5, 8, 16))  # cast shadow
    if glow > 0:
        dr.ellipse(cx, cy, rp + MOD + 10, outline=mix(BGC, tint, 0.45 * glow), width=10)
    dr.poly(gear_poly(cx, cy, n, angle), fill=mix(METAL_B, tint, 0.35), outline=mix(LINE, tint, 0.5), width=3)
    dr.ellipse(cx, cy, rp - 1.25 * MOD - 6, fill=mix((40, 50, 74), tint, 0.25), outline=mix(DIM, tint, 0.4), width=2)
    for k in range(5 if n >= 20 else 0):  # lightening holes turn with the gear
        a = angle + k * 2 * math.pi / 5 + 0.3
        rr = (rp - 1.25 * MOD) * 0.55
        dr.ellipse(cx + rr * math.cos(a), cy + rr * math.sin(a), (rp - 1.25 * MOD) * 0.18, fill=BGC, outline=DIM, width=2)
    dr.arc(cx, cy, rp - 1.25 * MOD - 14, 200, 280, mix(tint, (255, 255, 255), 0.55), 4)  # highlight
    dr.ellipse(cx, cy, 22, fill=(70, 84, 110), outline=LINE, width=3)
    dr.ellipse(cx, cy, 8, fill=BGC)
    if marker:  # one bright tooth so viewers can count turns
        a = angle
        dr.ellipse(cx + (rp + MOD * 0.4) * math.cos(a), cy + (rp + MOD * 0.4) * math.sin(a), 9, fill=BAD)
    if label:
        ly = cy - rp - MOD - 40 if label_above else cy + rp + MOD + 46
        dr.text(cx, ly, label, 34, label_col, weight="SemiBold")


def mesh_angle(theta1, n1, n2, direction=0.0):
    """Angle of a driven gear placed at `direction` (radians) from the driver, for driver angle theta1.
    When a driver tooth points at the driven gear, the driven gear shows a gap back towards the driver."""
    return direction + math.pi + math.pi / n2 - (theta1 - direction) * n1 / n2


def turn_arrow(dr, cx, cy, r, ccw, col, t):
    a0 = -2.4 if ccw else -0.7
    sweep = 1.4
    pts = [(cx + r * math.cos(a0 + sweep * i / 12 * (-1 if ccw else 1)), cy + r * math.sin(a0 + sweep * i / 12 * (-1 if ccw else 1)))
           for i in range(13)]
    gline(dr, pts, col, 5, glow=0.4)
    (x1, y1), (x0, y0) = pts[-1], pts[-2]
    ang = math.atan2(y1 - y0, x1 - x0)
    dr.poly([(x1 + 14 * math.cos(ang), y1 + 14 * math.sin(ang)),
             (x1 + 10 * math.cos(ang + 2.4), y1 + 10 * math.sin(ang + 2.4)),
             (x1 + 10 * math.cos(ang - 2.4), y1 + 10 * math.sin(ang - 2.4))], fill=col)


def counter(dr, x, y, title, value, col):
    dr.rect(x - 150, y - 44, x + 150, y + 44, fill=mix(BGC, col, 0.12), outline=mix(DIM, col, 0.7), width=2, r=14)
    dr.text(x, y - 18, title, 24, mix(DIM, col, 0.6), weight="SemiBold")
    dr.text(x, y + 16, value, 40, col, weight="Black")


def ratio_scene(dr, t, n1=12, n2=36, speed=2.2, highlight=0.0, hook=False):
    """Small driver (left) turns a big driven gear (right)."""
    r1, r2 = pitch_r(n1), pitch_r(n2)
    cy = 930
    x1 = 540 - (r1 + r2) / 2 - 40
    x2 = x1 + r1 + r2
    th1 = t * speed
    th2 = mesh_angle(th1, n1, n2)
    gear(dr, x2, cy, n2, th2, LOAD, glow=highlight, label=f"{n2} TEETH", label_col=LOAD)
    gear(dr, x1, cy, n1, th1, DRIVE, glow=highlight, label=f"{n1} TEETH", label_col=DRIVE, label_above=True)
    turn_arrow(dr, x1, cy, r1 + 46, False, DRIVE, t)
    turn_arrow(dr, x2, cy, r2 + 40, True, LOAD, t)
    turns1, turns2 = th1 / (2 * math.pi), th1 / (2 * math.pi) * n1 / n2
    counter(dr, 300, 1330, "SMALL GEAR TURNS", f"{turns1:0.1f}", DRIVE)
    counter(dr, 780, 1330, "BIG GEAR TURNS", f"{turns2:0.1f}", LOAD)
    if highlight > 0:
        dr.text(540, 600, f"{n2 // n1}× SLOWER  ·  {n2 // n1}× STRONGER", 40, mix(BGC, ACC, highlight), weight="Black")


def train_scene(dr, t, speed=1.6, highlight=0.0):
    """Three equal gears in a row: every gear turns the opposite way to its neighbour."""
    n = 16
    r = pitch_r(n)
    cy = 950
    xs = [540 - 2 * r, 540, 540 + 2 * r]
    a0 = t * speed
    a1 = mesh_angle(a0, n, n)
    a2 = mesh_angle(a1, n, n)
    cols = [DRIVE, LOAD, DRIVE]
    for i, (x, a) in enumerate(zip(xs, (a0, a1, a2))):
        gear(dr, x, cy, n, a, cols[i], glow=highlight if i == 1 else 0.0)
        turn_arrow(dr, x, cy, r + 44, i % 2 == 1, cols[i], t)
    labels = ["CLOCKWISE", "ANTICLOCKWISE", "CLOCKWISE"]
    for i, x in enumerate(xs):
        dr.text(x, cy + r + 96, labels[i], 26, mix(DIM, cols[i], 0.8), weight="SemiBold")


def gearbox_scene(dr, t, select, speed=2.0):
    """Two always-meshed gear pairs; a sliding collar locks ONE of them to the output shaft.
    select: 0 = 1st (small drives big: slow, strong), 1 = 2nd (big drives small: fast), values in between = sliding."""
    th_in = t * speed
    pairs = [(330, 14, 21), (750, 21, 14)]  # (x, input teeth, output teeth): same tooth sum -> same centre distance
    y_in = 790
    y_out = y_in + pitch_r(14) + pitch_r(21)
    # shafts
    shade_rect(dr, 150, y_in - 12, 930, y_in + 12, (170, 186, 214), (90, 104, 132), outline=LINE, width=2, r=6)
    shade_rect(dr, 150, y_out - 12, 930, y_out + 12, (170, 186, 214), (90, 104, 132), outline=LINE, width=2, r=6)
    locked = 0 if select < 0.5 else 1
    out_speed = 0.0
    for i, (x, ni, no) in enumerate(pairs):
        th_o = mesh_angle(th_in, ni, no, math.pi / 2)  # output gear sits straight below its input gear
        engaged = (1 - select) if i == 0 else select
        gear(dr, x, y_in, ni, th_in, DRIVE, marker=False)
        gear(dr, x, y_out, no, th_o, mix(METAL_A, LOAD, engaged), glow=engaged, marker=False)
        if i == locked:
            out_speed = ni / no
    dr.text(46, y_in - 30, "ENGINE", 26, DRIVE, anchor="lm", weight="Black")
    dr.text(46, y_out - 30, "WHEELS", 26, LOAD, anchor="lm", weight="Black")
    # sliding collar (dog clutch) between the two output gears
    cx = lerp(330 + 175, 750 - 175, select)
    shade_rect(dr, cx - 50, y_out - 40, cx + 50, y_out + 40, (255, 214, 120), (190, 140, 50), outline=ACC, width=3, r=10)
    dr.text(cx, y_out + 76, "COLLAR", 26, ACC, weight="SemiBold")
    gear_name = "1st GEAR" if select < 0.5 else "2nd GEAR"
    counter(dr, 540, 1350, gear_name + " · WHEEL SPEED", f"{out_speed:0.2f}× ENGINE", LOAD if select >= 0.5 else DRIVE)
    return out_speed
