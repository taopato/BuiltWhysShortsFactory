"""Template family: ENGINE (single-cylinder four-stroke, cut away). Schematic, not to scale.

Cycle angle phi in [0, 720): 0-180 intake (piston down, intake valve open), 180-360 compression (up, valves shut),
360-540 power (spark at 360, flame pushes piston down), 540-720 exhaust (up, exhaust valve open).
Crank angle theta = phi mod 360; piston pin height from the real slider-crank formula.
"""
import math
from bp import *

CX, CY = 540, 1190          # crankshaft centre
R, L = 92, 262              # crank radius, connecting-rod length
BORE_L, BORE_R = 404, 676   # cylinder bore
HEAD_Y = 662                # underside of the cylinder head (top of the combustion chamber)
PISTON_H = 118
STEEL_T, STEEL_B = (176, 194, 220), (84, 100, 130)
FUEL = (92, 170, 255)
SQUEEZED = (150, 205, 255)
FLAME = (255, 150, 50)
SMOKE = (128, 136, 150)
STROKES = [("INTAKE", FUEL), ("COMPRESSION", SQUEEZED), ("POWER", FLAME), ("EXHAUST", SMOKE)]


def pin_y(theta):
    s = R * math.sin(theta)
    return CY - (R * math.cos(theta) + math.sqrt(L * L - s * s))


def stroke_of(phi):
    return int((phi % 720) // 180)


def valve_lift(phi):
    """(intake, exhaust) lift 0..1 with smooth ramps."""
    p = phi % 720
    intake = math.sin(math.pi * min(1, max(0, (p - 0) / 190))) if p < 190 else 0.0
    exhaust = math.sin(math.pi * min(1, max(0, (p - 530) / 190))) if p > 530 else 0.0
    return max(0.0, intake), max(0.0, exhaust)


def _gas(dr, top, bottom, stroke, phi, burn):
    if bottom - top < 4:
        return
    p = (phi % 180) / 180.0
    if stroke == 0:
        col, a = FUEL, 0.25 + 0.25 * p
    elif stroke == 1:
        col, a = SQUEEZED, 0.4 + 0.4 * p
    elif stroke == 2:
        col, a = mix(FLAME, SMOKE, p * 0.8), 0.85 - 0.45 * p
    else:
        col, a = SMOKE, 0.45 - 0.3 * p
    dr.rect(BORE_L + 4, top, BORE_R - 4, bottom, fill=mix(BGC, col, a))
    # particles: denser when squeezed
    n = 26 if stroke != 1 else 34
    h = bottom - top
    for i in range(n):
        x = BORE_L + 18 + ((i * 53) % (BORE_R - BORE_L - 36))
        y = top + 6 + ((i * 37 + int(phi * 0.7)) % max(8, int(h) - 10))
        dr.ellipse(x, y, 3.2, fill=mix(BGC, col, min(1.0, a + 0.35)))
    if burn > 0:
        gline(dr, [(BORE_L + 10, top + 4), (BORE_R - 10, top + 4)], FLAME, 4, glow=burn)


def _valve(dr, x, lift, col, label, show_label):
    drop = 30 * lift
    dr.line([(x, 548), (x, HEAD_Y - 6 + drop)], STEEL_T, 7)
    dr.poly([(x - 34, HEAD_Y + drop), (x + 34, HEAD_Y + drop), (x + 14, HEAD_Y - 14 + drop), (x - 14, HEAD_Y - 14 + drop)],
            fill=mix(BGC, col, 0.55 + 0.35 * lift), outline=mix(LINE, col, lift), width=3)
    for k in range(5):  # spring
        y = 560 + k * 12
        dr.line([(x - 16, y), (x + 16, y + 6)], mix(DIM, LINE, 0.6), 3)
    if show_label:
        dr.text(x, 524, label, 28, mix(DIM, col, 0.6 + 0.4 * lift), weight="SemiBold")


def draw(dr, phi, *, labels=True, spark=0.0, crank_hl=0.0, show_stroke=True, flow=True):
    theta = math.radians(phi % 360)
    stroke = stroke_of(phi)
    py = pin_y(theta)
    top = py - 44
    li, le = valve_lift(phi)
    # block + cylinder walls
    soft_shadow(dr, 360, 560, 720, 1120, spread=30, alpha=0.5, dx=0, dy=24)
    shade_rect(dr, 360, 560, BORE_L, 1080, (70, 86, 118), (34, 44, 70), outline=LINE, width=3, rim=0.15)
    shade_rect(dr, BORE_R, 560, 720, 1080, (70, 86, 118), (34, 44, 70), outline=LINE, width=3, rim=0.15)
    hatch(dr, 364, 664, BORE_L - 4, 1076, FAINT, 22)
    hatch(dr, BORE_R + 4, 664, 716, 1076, FAINT, 22)
    dr.rect(BORE_L, HEAD_Y, BORE_R, 1080, fill=mix(BGC, LINE, 0.03))
    # intake / exhaust ports + flow
    shade_rect(dr, 150, 590, 420, 640, (60, 92, 140), (36, 56, 92), outline=mix(LINE, FUEL, 0.5), width=3, r=10, rim=0.2)
    shade_rect(dr, 660, 590, 930, 640, (92, 96, 108), (52, 56, 66), outline=mix(LINE, SMOKE, 0.5), width=3, r=10, rim=0.2)
    if flow and li > 0.05:
        for i in range(7):
            x = 160 + ((i * 40 + phi * 2.2) % 260)
            dr.ellipse(x, 615, 5, fill=mix(BGC, FUEL, li))
    if flow and le > 0.05:
        for i in range(7):
            x = 670 + ((i * 40 + phi * 2.2) % 260)
            dr.ellipse(x, 615, 6, fill=mix(BGC, SMOKE, le))
    if labels:
        dr.text(250, 562, "AIR + FUEL", 28, mix(DIM, FUEL, 0.7), weight="SemiBold")
        dr.text(830, 562, "EXHAUST", 28, mix(DIM, SMOKE, 0.9), weight="SemiBold")
    # head
    shade_rect(dr, 360, 640, 720, HEAD_Y, (96, 112, 142), (60, 74, 102), outline=LINE, width=3)
    # combustion chamber gas
    burn = spark if stroke == 2 else 0.0
    _gas(dr, HEAD_Y + 2, top - 2, stroke, phi, burn)
    _valve(dr, 470, li, FUEL, "INTAKE", False)  # the port labels already name the two sides
    _valve(dr, 610, le, SMOKE, "EXHAUST", False)
    # spark plug
    dr.rect(530, 520, 550, HEAD_Y - 2, fill=mix(BGC, LINE, 0.5), outline=LINE, width=2)
    dr.rect(522, 508, 558, 530, fill=(230, 232, 238), outline=LINE, width=2, r=4)
    if spark > 0:
        for k in range(8):
            a = k * math.pi / 4 + phi * 0.05
            r1 = 10 + 50 * spark
            gline(dr, [(540, HEAD_Y + 8), (540 + r1 * math.cos(a), HEAD_Y + 8 + r1 * math.sin(a))],
                  mix(ACC, (255, 255, 255), 0.5), 4, glow=spark)
        dr.ellipse(540, HEAD_Y + 8, 14 + 26 * spark, fill=mix(BGC, (255, 230, 150), spark))
    # crankcase + crank
    dr.ellipse(CX, CY, 170, fill=mix(BGC, LINE, 0.04), outline=DIM, width=3)
    cpx, cpy = CX + R * math.sin(theta), CY - R * math.cos(theta)
    # counterweight opposite the pin
    cw = [(CX + 120 * math.sin(theta + math.pi + d), CY - 120 * math.cos(theta + math.pi + d)) for d in
          [x * 0.18 for x in range(-6, 7)]]
    dr.poly([(CX, CY)] + cw, fill=(72, 86, 112), outline=LINE, width=2)
    if crank_hl > 0:
        dr.arc(CX, CY, R, 0, 360, mix(BGC, ACC, crank_hl), 4)
    # piston
    soft_shadow(dr, BORE_L + 6, top, BORE_R - 6, top + PISTON_H, spread=14, alpha=0.45, dx=0, dy=8)
    shade_rect(dr, BORE_L + 6, top, BORE_R - 6, top + PISTON_H, STEEL_T, STEEL_B, outline=LINE, width=3, r=6)
    for k in range(3):
        dr.line([(BORE_L + 8, top + 16 + k * 12), (BORE_R - 8, top + 16 + k * 12)], (60, 72, 96), 3)
    # connecting rod
    rod_col = mix(STEEL_T, ACC, crank_hl)
    dr.line([(540, py), (cpx, cpy)], (40, 50, 72), 30)
    dr.line([(540, py), (cpx, cpy)], rod_col, 22)
    dr.ellipse(540, py, 16, fill=(60, 72, 96), outline=LINE, width=3)
    dr.ellipse(cpx, cpy, 20, fill=mix((60, 72, 96), ACC, crank_hl), outline=LINE, width=3)
    dr.ellipse(CX, CY, 26, fill=(90, 104, 132), outline=LINE, width=3)
    # stroke chip
    if show_stroke:
        name, col = STROKES[stroke]
        dr.rect(370, 1392, 710, 1446, fill=mix(BGC, col, 0.22), outline=col, width=3, r=27)
        dr.text(540, 1419, f"{stroke + 1} · {name}", 34, col, weight="Black")
        # direction arrow next to the piston
        down = stroke in (0, 2)
        ax = 752
        ay0, ay1 = (top + 10, top + 90) if down else (top + 90, top + 10)
        gline(dr, [(ax, ay0), (ax, ay1)], col, 6, glow=0.4)
        dr.poly([(ax, ay1 + (14 if down else -14)), (ax - 12, ay1 - (4 if down else -4)), (ax + 12, ay1 - (4 if down else -4))], fill=col)
    return {"stroke": stroke, "piston_top": top}
