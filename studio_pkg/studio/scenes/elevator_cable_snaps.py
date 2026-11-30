import sys, json
from bp import *

DUR = 52.0
TOPIC = "ELEVATOR"

story = Story(TOPIC, DUR,
              chapters=[(0.0, "", "CABLE SNAPS?", {"SNAPS"}),
                        (7.4, "PART 1 · ROPES", "NOT JUST ONE", {"ONE"}),
                        (15.8, "PLOT TWIST", "ALL OF THEM?", {"ALL"}),
                        (19.4, "PART 2 · GOVERNOR", "THE WHEEL UP TOP", {"WHEEL"}),
                        (27.9, "PART 3 · THE LIMIT", "LIMIT: 115%", {"115%"}),
                        (36.9, "PART 4 · SAFETY GEAR", "LOCKED TO RAILS", {"RAILS"})],
              lines=[(0.3, 3.4, "What happens if an elevator's cable snaps?"),
                     (3.6, 7.2, "In movies, it drops. In real life, not even close."),
                     (7.4, 12.2, "First, it doesn't hang from one cable. It hangs from several steel ropes."),
                     (12.3, 15.6, "Lose one, and the others still carry the load."),
                     (15.8, 19.0, "But what if every rope snapped at once?"),
                     (19.4, 24.6, "A small wheel at the top is tied to the car by its own thin rope."),
                     (24.7, 27.6, "It spins exactly as fast as the car moves."),
                     (27.9, 33.2, "Inside, two weights are held in by springs. Spin too fast, and they fling outward."),
                     (33.3, 36.6, "At about fifteen percent over speed, they lock the wheel."),
                     (36.9, 42.6, "The locked rope yanks a lever under the car. Steel wedges jam into the guide rails."),
                     (42.7, 45.4, "The car stops. No power needed."),
                     (45.8, 50.0, "Ropes carry the car. Rails stop the fall.")],
              closer=(45.8, "ROPES CARRY IT.\nRAILS CATCH IT.", {"CARRY", "CATCH"}))

ROPE_X = [508, 524, 540, 556, 572]
SNAP1 = 12.6
SNAPALL = 16.2
LOCK = 33.3
GRAB = 38.5
GX, GY, GR = 230, 640, 52
TX, TY = 230, 1420


def car_y(t):
    if t < 16.4:
        return 860
    if t < 19.4:
        return 860 + 40 * seg(t, 16.4, 19.4) ** 2
    if t < GRAB:
        return 900 + 150 * seg(t, 19.4, GRAB)
    return 1050 + 10 * ease_out(seg(t, GRAB, GRAB + 0.6))


def speed_pct(t):
    if t < 27.9:
        return 100.0
    if t < LOCK:
        return lerp(100, 119, seg(t, 27.9, LOCK))
    if t < GRAB:
        return 119.0
    return lerp(119, 0, ease_out(seg(t, GRAB, GRAB + 0.7)))


def gov_angle(t):
    tt = min(t, LOCK)
    return (car_y(tt) - 860) / 10.0


def hl(t, a, b):
    return fade_in_out(t, a, b, 0.3)


def scene(t):
    img = grid()
    dr = D(img)
    cy = car_y(t)
    shake = 0
    if GRAB < t < GRAB + 0.6:
        shake = 5 * math.sin(t * 90) * (1 - seg(t, GRAB, GRAB + 0.6))
    # shaft walls + rails
    dr.line([(300, 520), (300, 1480)], FAINT, 3)
    dr.line([(780, 520), (780, 1480)], FAINT, 3)
    hatch(dr, 270, 520, 300, 1480, FAINT, 18)
    hatch(dr, 780, 520, 810, 1480, FAINT, 18)
    rg = hl(t, 36.9, 45.4)
    for rx in (362, 718):
        gline(dr, [(rx, 540), (rx, 1470)], mix(DIM, ACC, rg * 0.6), 6, glow=rg * 0.4)
    if t < 36.5 or t > 46:
        dr.text(362, 1500, "GUIDE RAIL", 22, DIM)
    # pit buffer
    dr.rect(500, 1440, 580, 1470, outline=DIM, width=2)
    # machine + traction sheave
    dr.rect(440, 520, 640, 560, outline=DIM, width=2)
    gcircle(dr, 540, 600, 55, LINE, 3)
    dr.ellipse(540, 600, 8, fill=LINE)
    # ropes
    rg = hl(t, 7.4, 15.6)
    for i, x in enumerate(ROPE_X):
        snapped = (i == 1 and t >= SNAP1) or t >= SNAPALL
        if not snapped:
            col = mix(LINE, ACC, rg)
            gline(dr, [(x, 600), (x, cy + shake * 0)], col, 3, glow=rg * 0.6)
        else:
            ts = SNAP1 if (i == 1 and t < SNAPALL) or (i == 1) else SNAPALL
            k = ease_out(seg(t, ts, ts + 0.5))
            flash = 1 - seg(t, ts, ts + 0.8)
            col = mix(mix(DIM, LINE, 0.5), BAD, flash)
            top_end = lerp(cy - 60, 700, k)
            dr.line([(x, 600), (x + 6 * k, top_end)], col, 3)
            # slack piece on car
            pts = [(x, cy)]
            for j in range(1, 6):
                pts.append((x + (8 if j % 2 else -8) * k, cy - j * 14 * (1 - 0.7 * k)))
            dr.line(pts, col, 3)
    if t > 7.6:
        a = hl(t, 7.6, 15.6)
        dr.text(660, 730, "5 STEEL ROPES", 26, mix(BGC, ACC, a), anchor="lm", weight="SemiBold")
    # car
    car_l, car_r = 400, 680
    grect(dr, car_l, cy, car_r, cy + 300, LINE, 3, fill=None)
    dr.rect(car_l + 30, cy + 40, car_r - 30, cy + 260, outline=DIM, width=2)
    dr.line([(540, cy + 40), (540, cy + 260)], DIM, 2)
    dr.rect(car_l + 20, cy - 20, car_r - 20, cy, outline=LINE, width=2)  # crosshead
    # governor loop
    g2 = hl(t, 19.4, 36.6)
    gc = mix(LINE, ACC, g2)
    ang = gov_angle(t)
    gline(dr, [(GX - GR, GY), (TX - 32, TY)], mix(DIM, ACC, g2 * 0.8), 2, glow=g2 * 0.4)
    gline(dr, [(GX + GR, GY), (TX + 32, TY)], mix(DIM, ACC, g2 * 0.8), 2, glow=g2 * 0.4)
    gcircle(dr, TX, TY, 32, DIM, 2)
    gcircle(dr, GX, GY, GR, gc, 3, glow=g2 * 0.6)
    # spokes rotate
    for k in range(3):
        a = ang + k * 2 * math.pi / 3
        dr.line([(GX, GY), (GX + (GR - 6) * math.cos(a), GY + (GR - 6) * math.sin(a))], gc, 2)
    # flyweights
    w3 = hl(t, 27.9, 36.6)
    open_ = clamp01((speed_pct(t) - 100) / 15) if t < GRAB else 1.0
    for side in (0, 1):
        base = ang + side * math.pi
        px, py = GX + 10 * math.cos(base), GY + 10 * math.sin(base)
        arm = base + 0.25 + open_ * 0.6
        ex, ey = px + 34 * math.cos(arm), py + 34 * math.sin(arm)
        col = mix(gc, ACC, w3)
        gline(dr, [(px, py), (ex, ey)], col, 4, glow=w3)
        dr.ellipse(ex, ey, 8, fill=col)
    # pawl / lock
    if t >= LOCK:
        k = ease_out(seg(t, LOCK, LOCK + 0.25))
        pc = mix(ACC, BAD, 1 - seg(t, LOCK, LOCK + 1.0))
        gline(dr, [(GX + GR + 26, GY - 40), (GX + GR + 26 - 22 * k, GY - 40 + 22 * k)], pc, 5, glow=1)
    dr.text(GX, GY - GR - 26, "GOVERNOR", 22, mix(DIM, ACC, g2), weight="SemiBold")
    # safety lever: from governor rope (x=GX+GR) to car left side
    rope_x = GX + GR
    attach_y = cy + 250
    lever_lift = 0
    if t > LOCK:
        lever_lift = clamp01((car_y(t) - car_y(LOCK)) / 40) * 1.0
    l4 = hl(t, 36.9, 45.4)
    lc = mix(LINE, ACC, l4)
    ly_rope = attach_y - 20 * lever_lift
    gline(dr, [(rope_x, ly_rope), (car_l, attach_y + 10)], lc, 3, glow=l4 * 0.7)
    dr.ellipse(rope_x, ly_rope, 6, fill=lc)
    # wedges at both rails
    wl = 22 * lever_lift
    for rx, sgn in ((362, 1), (718, -1)):
        x0 = rx + 6 * sgn
        y0 = cy + 300 - 10 - wl
        pts = [(x0, y0 - 40), (x0 + 26 * sgn, y0 - 10), (x0 + 26 * sgn, y0 + 20), (x0, y0 + 20)]
        dr.poly(pts, fill=mix(BGC, lc, 0.25 + 0.5 * l4), outline=lc, width=2)
    # sparks
    if GRAB < t < GRAB + 1.2:
        rng = np.random.default_rng(int(t * 30))
        for _ in range(18):
            for rx, sgn in ((362, 1), (718, -1)):
                sx, sy = rx, cy + 300 + rng.random() * 30
                ex, ey = sx - sgn * rng.random() * 50, sy + rng.random() * 70
                dr.line([(sx, sy), (ex, ey)], mix(BGC, ACC, 1 - seg(t, GRAB, GRAB + 1.2)), 2)
    if t > 37.2:
        a = hl(t, 37.2, 45.4)
        dr.text(470, cy + 345, "SAFETY WEDGES", 24, mix(BGC, ACC, a), weight="SemiBold")
    return img


CAM = [(0, 1.22, 540, 1010), (3.0, 1.15, 540, 1010), (7.4, 1.15, 540, 1010), (8.4, 1.5, 540, 800),
       (15.4, 1.55, 540, 810), (16.0, 1.15, 540, 1010), (19.2, 1.17, 540, 1010), (20.2, 2.0, 270, 760),
       (27.7, 2.05, 270, 760), (28.5, 2.6, 250, 700), (36.4, 2.65, 250, 700), (37.4, 2.2, 400, 1330),
       (45.2, 2.25, 400, 1330), (46.2, 1.15, 540, 1010), (52, 1.2, 540, 1010)]


def frame(t):
    img = scene(t)
    z, cx, cy = cam_path(t, CAM)
    if GRAB < t < GRAB + 0.6:
        e = 1 - seg(t, GRAB, GRAB + 0.6)
        cx += 8 * e * math.sin(t * 97) / z
        cy += 8 * e * math.cos(t * 83) / z
    return cam_crop(img, z, cx, cy)


def extra(d, t, A):
    a = fade_in_out(t, 28.1, 45.4, 0.3)
    gauge(d, A, t, 280, 1300, "CAR SPEED / RATED", speed_pct(t), 140, thresh=115, a=a)


def post(img, t):
    if t > 45.8:
        img = Image.blend(img, Image.new("RGB", img.size, (6, 10, 20)), 0.7 * seg(t, 45.8, 46.4))
    if SNAPALL < t < SNAPALL + 0.5:
        img = Image.blend(img, Image.new("RGB", img.size, (140, 20, 20)), 0.25 * (1 - seg(t, SNAPALL, SNAPALL + 0.5)))
    k = min(clamp01(t / 0.3), clamp01((DUR - t) / 0.4))
    if k < 1:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, k)
    return story.overlay(img, t, extra)


def audio(path):
    au = Audio(DUR, seed=9)
    au.pad(0, DUR, freqs=(73.4, 110, 146.8, 185), gain=0.05)
    au.whoosh(0.2, 1.0, 0.2)
    for tc in [7.4, 15.8, 19.4, 27.9, 36.9]:
        au.whoosh(tc - 0.2, 0.5, 0.18)
        au.click(tc, 2400, 0.25)
    au.crack(SNAP1, 0.6)
    au.thunk(SNAP1 + 0.05, 0.5)
    au.crack(SNAPALL, 0.9)
    au.crack(SNAPALL + 0.08, 0.7)
    au.thunk(SNAPALL + 0.1, 0.9)
    au.bed(16.3, GRAB, gain=0.12, smooth=6, gain_curve=lambda tt: 0.3 + 0.7 * seg(tt, 16.3, GRAB))
    # governor ticks
    tt = 19.6
    while tt < LOCK:
        au.click(tt, 1500, 0.18)
        rate = 3 + 9 * seg(tt, 19.6, LOCK)
        tt += 1 / rate
    au.thunk(LOCK, 0.8)
    au.click(LOCK, 1200, 0.7)
    # screech
    n = int(1.0 * SR)
    tt_ = np.arange(n) / SR
    s = (au.lowpass_noise(n, 0.6) * 0.5 + np.sin(2 * np.pi * (2600 - 900 * tt_) * tt_)) * np.exp(-tt_ * 3)
    au.add(GRAB, s.astype(np.float32), 0.35)
    au.thunk(GRAB + 0.55, 1.0)
    au.chime(45.9, 523, 0.25, 2.0)
    au.chime(45.9, 784, 0.18, 2.0)
    au.write(path)


