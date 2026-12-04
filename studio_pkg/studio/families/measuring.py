"""Graphic blocks for a tape measure with a floating end hook."""
from bp import ACC, BGC, DIM, GOOD, LINE, ease, lerp, mix, seg

ZERO = 354
THICKNESS = 46  # illustrative—not physical scale


def hook_faces(pushed):
    left = ZERO - THICKNESS * (1 - pushed)
    return left, left + THICKNESS


def draw_tape(dr, pushed, mode, t):
    left, right = hook_faces(pushed)
    y = 815
    wood = (109, 69, 41)
    if mode == "pull":
        dr.rect(ZERO, 901, 965, 1150, fill=wood, outline=(212, 155, 96), width=5, r=8)
        dr.text(686, 1050, "BOARD EDGE", 39, LINE)
    elif mode == "push":
        dr.rect(115, 670, ZERO, 1130, fill=wood, outline=(212, 155, 96), width=5, r=8)
        dr.text(219, 1048, "WALL", 39, LINE)
    dr.rect(ZERO, y, 890, y + 115, fill=(239, 182, 54), outline=ACC, width=5, r=9)
    for i in range(28):
        x = ZERO + 17 * i
        dr.line([(x, y + 114), (x, y + 114 - (39 if i % 5 == 0 else 20))], BGC, 4)
    for i in range(1, 6):
        dr.text(ZERO + 85 * i, y + 63, str(i), 30, BGC)
    dr.rect(836, 718, 1005, 967, fill=(44, 49, 62), outline=ACC, width=9, r=41)
    dr.rect(894, 744, 950, 800, fill=ACC, r=12)
    dr.poly([(left, y - 29), (right + 159, y - 29), (right + 159, y + 19),
             (right, y + 19), (right, y + 165), (left, y + 165)],
            fill=(173, 195, 213), outline=(230, 243, 254), width=5)
    for offset in (44, 107):
        dr.rect(right + offset - 16, y - 12, right + offset + 21, y + 5,
                fill=(75, 96, 114), r=6)
    if mode in ("pull", "push", "zero"):
        dr.line([(ZERO, 752), (ZERO, 1010)], mix(DIM, GOOD, .8), 4)
        dr.text(ZERO + 5, 711, "0", 45, GOOD)
    else:
        dr.text(292, 694, "SLIDING HOOK", 42, LINE)
        dr.line([(293, 902), (293, 748)], LINE, 3)
    if mode == "zero":
        dr.text(540, 1080, "TRAVEL = HOOK THICKNESS", 37, GOOD)
    if mode == "hook":
        x = lerp(295, 399, ease(seg(t, .08, 1.2)))
        dr.line([(x - 38, 1040), (x + 38, 1040)], ACC, 6)
        dr.poly([(x+38, 1040), (x+23, 1027), (x+23, 1053)], fill=ACC)
