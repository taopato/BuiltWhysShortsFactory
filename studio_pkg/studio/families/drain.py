"""Schematic sink and drain trap. Blue is liquid; amber is sewer-side air."""
import math

from bp import ACC, BGC, DIM, LINE, lerp, mix, seg

LEFT, RIGHT, LEVEL = 300, 615, 913
RADIUS = (RIGHT - LEFT) / 2
ARC = [(LEFT + RADIUS + RADIUS * math.cos(math.pi - math.pi * i / 40),
        1000 + RADIUS * math.sin(math.pi - math.pi * i / 40)) for i in range(41)]
DRAIN = [(LEFT, 728), *ARC, (RIGHT, 890), (924, 890)]
POOL = [(LEFT, LEVEL), *ARC, (RIGHT, LEVEL)]
WATER = (38, 142, 221)


def along(path, t):
    lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
    target = max(0, min(t, 1)) * sum(lengths)
    for a, b, length in zip(path, path[1:], lengths):
        if target <= length:
            f = target / length
            return lerp(a[0], b[0], f), lerp(a[1], b[1], f)
        target -= length
    return path[-1]


def draw_drain(dr, mode, t):
    # Countertop and sink as a recognizable silhouette before the reveal.
    dr.line([(109, 603), (886, 603)], (93, 131, 160), 17)
    dr.poly([(150, 609), (464, 609), (429, 677), (396, 714), (211, 714), (183, 681)],
            fill=(45, 74, 96), outline=LINE, width=5)
    dr.line([(393, 600), (393, 538), (376, 511), (347, 500), (300, 512), (282, 543)], LINE, 22)
    dr.line([(393, 598), (393, 541), (376, 516), (349, 507), (301, 517), (284, 543)], (129, 178, 202), 11)
    dr.rect(257, 706, 343, 732, fill=(123, 169, 196), r=8)
    dr.line([(x + 8, y + 13) for x, y in DRAIN], (8, 15, 25), 119)
    dr.line(DRAIN, (114, 161, 189), 111)
    dr.line(DRAIN, (46, 76, 106), 98)
    dr.line(DRAIN, (15, 34, 56), 78)
    dr.line(POOL, WATER, 76)
    for x in (LEFT, RIGHT):
        wiggle = math.sin(t * 4 + x) * 2
        dr.line([(x - 35, LEVEL + wiggle), (x + 36, LEVEL + wiggle)], (120, 224, 252), 5)
    flowing = mode == "flow" or mode == "hook" and t < 2.6
    if flowing:
        for i in range(16):
            f = (t * .66 + i / 16) % 1
            x, y = along(DRAIN, f)
            dr.ellipse(x, y, 9, 13, fill=(120, 222, 255))
        if mode == "hook":
            for i in range(6):
                y = 554 + (t * 260 + i * 21) % 139
                dr.ellipse(282, y, 5, 9, fill=(116, 222, 255))
    elif mode in ("seal", "answer"):
        for i in range(9):
            delay = (t * .69 + i / 9) % 1
            x, y = along([(909, 890), (RIGHT, 890), (RIGHT, LEVEL - 11)], delay)
            dr.ellipse(x, y, 7, fill=mix(DIM, ACC, .6 + .3 * math.sin(delay * 2.7)))
        dr.text(817, 809, "PIPE AIR", 32, ACC)
        dr.text(460, 1263, "WATER SEAL", 44, (115, 219, 255))
        dr.line([(460, 1213), (460, 1182)], (115, 219, 255), 4)
    else:
        dr.text(454, 1262, "WATER STAYS HERE", 41, (115, 219, 255))
        for i in range(8):
            x, y = along(POOL, .15 + i * .1)
            dr.ellipse(x, y + math.sin(t * 4 + i) * 9, 7, fill=(103, 202, 248))
