import sys, json
from bp import *

DUR = 58.0
story = Story("TIRES", DUR,
              chapters=[(0.0, "", "WHY GROOVES?", {"GROOVES"}),
                        (8.5, "PART 1 · CONTACT", "A POSTCARD OF RUBBER", {"POSTCARD"}),
                        (16.7, "PART 2 · THE WEDGE", "WATER PILES UP", {"WATER"}),
                        (26.1, "PLOT TWIST", "IT CAN'T ESCAPE", {"CAN'T"}),
                        (34.7, "PART 3 · GROOVES", "ESCAPE CHANNELS", {"ESCAPE"}),
                        (43.5, "PART 4 · DEPTH", "8 MM TO 1.6", {"1.6"})],
              lines=[(0.3, 4.2, "Why do tires have grooves? Without them, your car would surf."),
                     (4.3, 8.3, "Race cars use smooth tires. On dry roads, they grip better."),
                     (8.5, 13.2, "Each tire touches the road with a patch about the size of a postcard."),
                     (13.3, 16.4, "That's all that keeps you on the road."),
                     (16.7, 22.8, "On a wet road, water piles up in front of the tire, and it needs time to escape."),
                     (22.9, 25.8, "The faster you go, the less time it gets."),
                     (26.1, 31.4, "With nowhere to go, the water lifts the tire onto a thin film."),
                     (31.5, 34.4, "Steering and brakes barely work. That's aquaplaning."),
                     (34.7, 40.0, "Grooves are escape routes. They push the water out to the sides and back."),
                     (40.1, 43.2, "So the rubber can still touch the road."),
                     (43.5, 49.6, "New tires have about eight millimeters of tread. In much of Europe, the legal minimum is 1.6."),
                     (49.7, 52.2, "Less depth, less room for water."),
                     (52.5, 56.0, "Tread isn't decoration. It's a drain.")],
              closer=(52.5, "TREAD ISN'T DECOR.\nIT'S A DRAIN.", {"DRAIN"}))

rng = np.random.default_rng(4)
PART = [(rng.random(), rng.random(), rng.random()) for _ in range(500)]


def speed(t):
    return lerp(40, 100, ease(seg(t, 18.0, 25.5)))


DT = [0.0]
for i in range(1, int(DUR * 60) + 2):
    tt = i / 60
    v = 50 if tt < 16.7 else speed(tt)
    DT.append(DT[-1] + v * 6 / 60)


def dist(t):
    return DT[min(len(DT) - 1, int(t * 60))]


# ---------- side-view tire ----------

def side_tire(dr, cx, cy, R, ang, grooves=1.0, col=LINE, glow=0.0):
    gcircle(dr, cx, cy, R, col, 3, glow=glow)
    gcircle(dr, cx, cy, R * 0.74, DIM, 2)
    gcircle(dr, cx, cy, R * 0.52, col, 2)
    for k in range(6):
        a = ang + k * math.pi / 3
        dr.line([(cx + R * 0.12 * math.cos(a), cy + R * 0.12 * math.sin(a)),
                 (cx + R * 0.5 * math.cos(a), cy + R * 0.5 * math.sin(a))], DIM, 2)
    dr.ellipse(cx, cy, R * 0.1, outline=col, width=2)
    if grooves > 0.02:
        gc = mix(BGC, col, grooves)
        for k in range(36):
            a = ang + k * 2 * math.pi / 36
            dr.line([(cx + R * math.cos(a), cy + R * math.sin(a)),
                     (cx + (R - 22) * math.cos(a), cy + (R - 22) * math.sin(a))], gc, 3)


def road(dr, y, d, wet=1.0):
    dr.line([(-40, y), (1120, y)], LINE, 3)
    hatch(dr, -40, y + 4, 1120, y + 60, FAINT, 22)
    if wet > 0.02:
        wc = mix(BGC, WATER, wet)
        dr.rect(-40, y - 14, 1120, y, fill=mix(BGC, WATER, 0.25 * wet))
        for k in range(-1, 15):
            x = k * 80 - d % 80
            dr.line([(x, y - 7), (x + 34, y - 7)], wc, 2)


def spray(dr, x, y, t, n, power, col=WATER):
    for i in range(n):
        a, b, c = PART[i]
        life = 0.6
        age = ((t + a * life) % life) / life
        tt = age * life
        px = x - (300 + 400 * b) * power * tt
        py = y - (300 + 300 * c) * power * tt + 1000 * tt * tt
        if py > y + 4:
            continue
        dr.ellipse(px, py, 3 + 2 * c, fill=mix(BGC, col, 1 - age * 0.7))


def scene_intro(dr, t):
    d = dist(t)
    k = ease(seg(t, 4.3, 5.1))
    cy, R = 900, 230
    roady = cy + R
    road(dr, roady, d, wet=1 - k)
    side_tire(dr, 540, cy, R, d / R, grooves=1 - k)
    if k < 0.9:
        spray(dr, 540 - R * 0.4, roady - 8, t, 120, 1.0 * (1 - k))
    a = fade_in_out(t, 4.8, 8.6, 0.3)
    if a > 0:
        dr.text(540, roady + 110, "RACING SLICK  ·  DRY ROAD", 30, mix(BGC, ACC, a))
        dim_label(dr, 540 - R, 540 + R, cy - R - 50, "NO GROOVES", mix(BGC, DIM, a))


def footprint(dr, cx, y0, y1, w, d, grooves=True, col=LINE):
    """top-down tire strip."""
    dr.rect(cx - w / 2, y0, cx + w / 2, y1, outline=col, width=3, r=18)
    if grooves:
        for gx in (-w * 0.27, 0, w * 0.27):
            dr.line([(cx + gx - 7, y0 + 6), (cx + gx - 7, y1 - 6)], DIM, 2)
            dr.line([(cx + gx + 7, y0 + 6), (cx + gx + 7, y1 - 6)], DIM, 2)
        off = d % 60
        y = y0 + off
        while y < y1 - 10:
            for side in (-1, 1):
                dr.line([(cx + side * w * 0.36, y), (cx + side * w * 0.48, y + 16)], DIM, 2)
            y += 60


def scene_contact(dr, t):
    d = dist(t)
    cx = 540
    footprint(dr, cx, 470, 1370, 300, d)
    a = ease(seg(t, 9.2, 10.0))
    py0, py1 = 830, 1030
    gl = fade_in_out(t, 9.2, 16.6, 0.3)
    grect(dr, cx - 140, py0, cx + 140, py1, mix(BGC, ACC, a), 4, glow=gl, r=10)
    dr.rect(cx - 136, py0 + 4, cx + 136, py1 - 4, fill=mix(BGC, ACC, 0.12 * a))
    if t > 10.2:
        b = ease(seg(t, 10.2, 10.8))
        dim_label(dr, cx - 140, cx - 140 + 280 * b, py1 + 50, "~ POSTCARD", mix(BGC, ACC, b))
        dr.text(cx + 250, (py0 + py1) / 2 - 18, "CONTACT", 26, mix(BGC, ACC, b), weight="SemiBold")
        dr.text(cx + 250, (py0 + py1) / 2 + 18, "PATCH", 26, mix(BGC, ACC, b), weight="SemiBold")
    # postcard ghost
    if t > 11.0:
        c = fade_in_out(t, 11.0, 13.3, 0.3)
        y = lerp(560, py0, ease(seg(t, 11.0, 12.0)))
        dr.rect(cx - 140, y, cx + 140, y + 200, outline=mix(BGC, LINE, c), width=2, r=6)
        for k in range(4):
            dr.line([(cx - 110, y + 60 + k * 30), (cx + 10, y + 60 + k * 30)], mix(BGC, DIM, c), 2)
        dr.rect(cx + 70, y + 20, cx + 120, y + 80, outline=mix(BGC, DIM, c), width=2)
    dr.text(cx, 1410, "TOP VIEW", 24, DIM)


def scene_wedge(dr, t):
    d = dist(t)
    R = 300
    lift = 34 * ease(seg(t, 26.3, 27.4)) if t > 26 else 0
    cy = 960 - lift
    roady = 960 + R
    road(dr, roady, d, wet=1)
    sp = seg(speed(t), 40, 100)
    wh = 14 + 70 * sp
    k2 = fade_in_out(t, 16.7, 34.6, 0.3)
    wcol = mix(BGC, WATER, 0.9)
    dr.poly([(540 + 30, roady - 14), (540 + R * 0.75, roady - 14), (540 + R * 0.6, roady - 14 - wh * 0.6),
             (540 + R * 0.38, roady - 14 - wh)], fill=mix(BGC, WATER, 0.35), outline=wcol, width=2)
    # arrows: water trying to escape
    for i in range(4):
        f = ((t * 0.9) + i / 4) % 1.0
        x = lerp(540 + R * 0.9, 540 + R * 0.35, f)
        y = roady - 20 - wh * 0.4 * f
        ac = mix(BGC, WATER, 1 - abs(f - 0.5) * 1.4)
        dr.poly([(x - 16, y), (x + 4, y - 9), (x + 4, y + 9)], fill=ac)
    if lift > 14:
        dr.rect(540 - R * 0.45, cy + R - 2, 540 + R * 0.45, roady - 14, fill=mix(BGC, WATER, 0.45), outline=wcol, width=2)
        a = seg(t, 27.0, 27.4)
        dr.text(540, roady + 95, "WATER FILM UNDER THE TIRE", 28, mix(BGC, BAD, a), weight="SemiBold")
    rot = d / R if t < 27 else (dist(27) / R + (d - dist(27)) / R * 0.35)
    side_tire(dr, 540, cy, R, rot, grooves=0, col=mix(LINE, BAD, seg(t, 26.3, 27.0) * fade_in_out(t, 26, 34.6, 0.3)))
    spray(dr, 540 - R * 0.4, roady - 10, t, int(20 + 40 * sp), 0.5 + 0.5 * sp)
    if t < 25.9:
        dr.text(540, 520, "SMOOTH TIRE · WET ROAD", 26, DIM)


def grip_val(t):
    return lerp(100, 8, ease(seg(t, 26.4, 28.0)))


def scene_channels(dr, t):
    d = dist(t)
    for cx, grooved in ((290, False), (790, True)):
        w = 280
        footprint(dr, cx, 520, 1330, w, d, grooves=grooved)
        py0, py1 = 830, 1030
        col = GOOD if grooved else BAD
        # water ahead (top)
        dr.rect(cx - w / 2 - 30, 520, cx + w / 2 + 30, py0 - 4, fill=mix(BGC, WATER, 0.18))
        for i in range(30):
            a, b, c = PART[i + (0 if grooved else 100)]
            yy = 530 + ((b * 280 + d * 0.5) % 290)
            dr.ellipse(cx - w / 2 - 20 + a * (w + 40), yy, 3, fill=mix(BGC, WATER, 0.7))
        if not grooved:
            dr.rect(cx - w / 2 + 6, py0, cx + w / 2 - 6, py1, fill=mix(BGC, WATER, 0.55))
            grect(dr, cx - w / 2 + 6, py0, cx + w / 2 - 6, py1, col, 3, glow=0.6, r=8)
            dr.text(cx, py1 + 50, "FLOATING", 30, BAD)
        else:
            grect(dr, cx - w / 2 + 6, py0, cx + w / 2 - 6, py1, col, 3, glow=0.6, r=8)
            for gx in (-w * 0.27, 0, w * 0.27):
                dr.rect(cx + gx - 7, py0, cx + gx + 7, py1, fill=mix(BGC, WATER, 0.8))
            # particles flowing back through grooves and out sides
            for i in range(60):
                a, b, c = PART[i + 200]
                f = ((t * 0.9) + a) % 1.0
                lane = int(b * 5)
                if lane < 3:
                    gx = (-w * 0.27, 0, w * 0.27)[lane]
                    x, y = cx + gx, lerp(py0 - 60, py1 + 160, f)
                else:
                    side = -1 if lane == 3 else 1
                    x = cx + side * lerp(w * 0.2, w * 0.75, f)
                    y = lerp(py0 + 20, py0 + 120, c) + f * 40
                dr.ellipse(x, y, 4, fill=mix(BGC, WATER, 1 - f * 0.6))
            dr.text(cx, py1 + 50, "GRIPPING", 30, GOOD)
        dr.text(cx, 470, "SMOOTH" if not grooved else "GROOVED", 32, LINE)
    a = fade_in_out(t, 35.5, 43.2, 0.3)
    if a > 0:
        for side in (-1, 1):
            x = 790 + side * 175
            dr.poly([(x + side * 26, 900), (x, 884), (x, 916)], fill=mix(BGC, ACC, a))


def depth_val(t):
    return lerp(8.0, 1.6, ease(seg(t, 46.0, 49.4)))


def scene_depth(dr, t):
    dv = depth_val(t)
    base = 1150
    h = dv * 26
    x0 = 160
    # carcass
    dr.rect(120, base, 960, base + 60, outline=LINE, width=3)
    hatch(dr, 124, base + 4, 956, base + 56, FAINT, 16)
    road_y = base - h - 40 * 0  # blocks sit on base, road above? (upside-down cut: blocks on top)
    # blocks
    for k in range(6):
        bx = x0 + k * 130
        dr.rect(bx, base - h, bx + 90, base, outline=LINE, width=3)
        hatch(dr, bx + 3, base - h + 3, bx + 87, base - 3, FAINT, 14)
        if k < 5:
            gx0, gx1 = bx + 92, bx + 128
            dr.rect(gx0, base - h * 0.9, gx1, base - 2, fill=mix(BGC, WATER, 0.6))
    # road surface touching block tops + water film when shallow
    film = clamp01((3.0 - dv) / 1.4)
    if film > 0:
        dr.rect(120, base - h - 10 * film, 960, base - h, fill=mix(BGC, WATER, 0.5 * film))
    dr.line([(100, base - h - 10 * film), (980, base - h - 10 * film)], DIM, 2)
    dr.text(540, base - h - 40, "ROAD SURFACE", 24, DIM)
    # dimension
    gl = mix(ACC, BAD, clamp01((2.4 - dv) / 0.8))
    dr.line([(1000, base - h), (1000, base)], gl, 3)
    dr.line([(985, base - h), (1015, base - h)], gl, 3)
    dr.line([(985, base), (1015, base)], gl, 3)
    dr.text(540, base + 110, "TREAD CROSS-SECTION", 24, DIM)


def frame(t):
    img = grid()
    dr = D(img)
    scenes = [(0, 8.5, scene_intro), (8.5, 16.7, scene_contact), (16.7, 34.7, scene_wedge),
              (34.7, 43.5, scene_channels), (43.5, DUR, scene_depth)]
    cur = None
    for i, (a, b, fn) in enumerate(scenes):
        if a <= t < b:
            cur = i
    if cur is None:
        cur = len(scenes) - 1
    a, b, fn = scenes[cur]
    fn(dr, t)
    if cur > 0 and t < a + 0.45:
        prev = grid()
        scenes[cur - 1][2](D(prev), t)
        img = Image.blend(prev, img, ease(seg(t, a, a + 0.45)))
    # camera
    keys = [(0, 1.08, 540, 940), (8.4, 1.0, 540, 940), (8.6, 1.0, 540, 940), (16.5, 1.08, 540, 930),
            (16.7, 1.0, 540, 1000), (25.8, 1.12, 560, 1060), (26.3, 1.2, 540, 1190), (34.5, 1.24, 540, 1190),
            (34.7, 1.0, 540, 930), (43.3, 1.06, 540, 930), (43.5, 1.0, 540, 1000), (58, 1.08, 540, 1000)]
    z, cx, cy = cam_path(t, keys)
    if 26.3 < t < 27.0:
        e = 1 - seg(t, 26.3, 27.0)
        cx += 9 * e * math.sin(t * 91)
        cy += 7 * e * math.cos(t * 77)
    return cam_crop(img, z, cx, cy)


def extra(d, t, A):
    a = fade_in_out(t, 17.2, 26.0, 0.3)
    gauge(d, A, t, 280, 1300, "SPEED  KM/H", speed(t), 120, unit="", a=a)
    a = fade_in_out(t, 26.2, 34.6, 0.3)
    gauge(d, A, t, 280, 1300, "GRIP", grip_val(t), 100, thresh=30, a=a, bad_above=False)
    a = fade_in_out(t, 44.0, 52.3, 0.3)
    gauge(d, A, t, 280, 1300, "TREAD DEPTH", depth_val(t), 9, thresh=1.6, unit="mm", a=a, bad_above=False)


def post(img, t):
    if 26.3 < t < 27.2:
        img = Image.blend(img, Image.new("RGB", img.size, (140, 20, 20)), 0.22 * (1 - seg(t, 26.3, 27.2)))
    if t > 52.5:
        img = Image.blend(img, Image.new("RGB", img.size, (6, 10, 20)), 0.7 * seg(t, 52.5, 53.1))
    k = min(clamp01(t / 0.3), clamp01((DUR - t) / 0.4))
    if k < 1:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, k)
    return story.overlay(img, t, extra)


def audio(path):
    au = Audio(DUR, seed=21)
    au.pad(0, DUR, freqs=(82.4, 123.5, 164.8, 207.7), gain=0.05)
    au.bed(0, 4.6, gain=0.08, smooth=4)
    au.bed(16.7, 34.7, gain=0.08, smooth=4)
    au.bed(16.7, 34.7, gain=0.14, smooth=40, gain_curve=lambda tt: 0.3 + 0.7 * seg(speed(tt), 40, 100))
    au.bed(34.7, 43.5, gain=0.06, smooth=4)
    for tc in [8.5, 16.7, 26.1, 34.7, 43.5]:
        au.whoosh(tc - 0.25, 0.5, 0.2)
        au.click(tc, 2400, 0.25)
    au.thunk(26.3, 1.0)
    au.buzz(26.35, 0.2)
    au.chime(35.2, 784, 0.2, 0.8)
    for k in range(12):
        au.click(46.0 + k * 0.28, 1800 - k * 60, 0.2)
    au.buzz(49.4, 0.15)
    au.chime(52.6, 523, 0.25, 2.0)
    au.chime(52.6, 784, 0.18, 2.0)
    au.write(path)


