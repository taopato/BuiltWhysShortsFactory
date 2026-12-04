"""Storyboard engine: storyboard JSON + timeline JSON -> a scene module (frame/post/audio), no model-written code.

Every chapter has exactly ONE beat (a parametric animation from this file). Visual rules are enforced here, so
every video gets them for free:
  - no fade-in: frame 0 is fully lit and the hook beat moves within 0.6 s
  - 0.35 s crossfade between chapters, slow camera push inside every beat (never static)
  - the subject fills the drawing zone (beats pick their own camera), labels >= 32 px
  - impacts (cracks, tears) get a red flash + camera shake + sound automatically
Add a new beat = add a function to BEATS + an entry in CATALOG (see catalog.md generation at the bottom).
"""
import json, math, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from bp import *  # noqa
from families.pressure_shape import *  # noqa
import families.locks as LK  # noqa
import families.measuring as ME  # noqa
import families.elevator as EL  # noqa
import families.engine as EN  # noqa
import families.gears as GR  # noqa
import families.stapler as ST  # noqa
import families.seatbelt as BELTF  # noqa

LBL = 34  # minimum label size


class Ctx:
    def __init__(self, story, ci):
        self.ci = ci
        self.t0 = story.t_of(ci)
        self.t1 = story.t_of(ci + 1)
        idx = [i for i, l in enumerate(story.lines) if self.t0 - 0.01 <= l[0] < self.t1 - 0.01]
        self.line_starts = [story.lines[i][0] - self.t0 for i in idx]
        self.hook = ci == 0

    def ev(self, beat, key="event_line", default=1, offset=0.3):
        """local time of the event tied to a line of this chapter."""
        if self.hook:
            return 0.5 if key == "event_line" else 0.5 + 0.8
        k = beat.get(key, default)
        k = max(0, min(int(k), len(self.line_starts) - 1)) if self.line_starts else 0
        return (self.line_starts[k] if self.line_starts else 0) + offset

    @property
    def dur(self):
        return self.t1 - self.t0


# ------------------------------------------------------------------ beats
# Each beat: fn(dr, lt, beat, ctx) -> dict(cam=(z, cx, cy), impacts=[local times], ticks=[(t0,t1)])

def b_airplane(dr, lt, b, c):
    clouds(dr, c.t0 + lt, 220)
    infl = 0.0
    if b.get("inflate"):
        cyc = 0.5 - 0.5 * math.cos(lt * 2 * math.pi / 1.6)
        infl = ease(seg(lt, 0.2, 1.2)) * (cyc if b.get("cycles_counter") else 1)
    crack = seg(lt, c.ev(b), c.ev(b) + 1.6) if b.get("crack") else 0
    airplane(dr, 520, 880, 0.86, c.t0 + lt, windows=b.get("windows", "round"), inflate=infl, glow=0.35 * infl,
             crack=crack, win_hl=9 if b.get("highlight") else -1)
    if b.get("label"):
        dr.text(520, 700, b["label"], LBL, ACC, weight="SemiBold")
    if b.get("cycles_counter"):
        counter(dr, 320, 1150, b.get("counter_label", "FLIGHTS"), int(lt / 1.6) + 1, 1)
    st = b.get("stat")
    if st:
        a = seg(lt, c.ev(b, "stat_line", 1), c.ev(b, "stat_line", 1) + 0.4)
        square_meter(dr, 700, 1150, a, st.get("label", ""), st.get("value", ""))
    z = 1.22 + 0.06 * seg(lt, 0, c.dur)
    return {"cam": (z, lerp(470, 600, seg(lt, 0, c.dur)), 900), "impacts": [c.ev(b) + 0.4] if b.get("crack") else []}


def b_window(dr, lt, b, c):
    clouds(dr, c.t0 + lt, 120)
    sq = b.get("shape", "round") == "square"
    w, h = 200, 270
    r = 8 if sq else 150
    if b.get("flow"):
        window_closeup(dr, 540, 880, w, h, r, c.t0 + lt, glow=0.5, flow=ease(seg(lt, 0.2, 1.0)), ok=not sq)
    else:
        window_closeup(dr, 540, 880, w, h, r, c.t0 + lt)
    imp = []
    if b.get("crack"):
        e = c.ev(b)
        cr = seg(lt, e, e + 0.9)
        if cr > 0:
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                x, y = 540 + sx * w, 880 + sy * h
                pts = [(x, y)]
                for j in range(int(2 + 10 * cr)):
                    x += sx * (16 + 6 * ((j * 7) % 3))
                    y += sy * (12 + 8 * ((j * 5) % 3))
                    pts.append((x, y))
                gline(dr, pts, BAD, 5, glow=1)
        imp.append(e + 0.1)
    return {"cam": (1.0 + 0.08 * seg(lt, 0, c.dur), 540, 900), "impacts": imp}


def _hole(shape, cx=540, cy=900, a=150, b=190):
    if shape == "none":
        return None
    return Hole(cx, cy, a, b, r=6 if shape == "square" else 85)


def b_panel(dr, lt, b, c):
    shape = b.get("shape", "square")
    e_cut = c.ev(b, "cut_line", 0, 0.2)
    hole = _hole(shape)
    cut = seg(lt, e_cut, e_cut + 0.8) if hole else 0
    crowd = ease(seg(lt, e_cut + 0.7, e_cut + 1.5))
    imp, ticks = [], []
    crack = tear = 0
    n = None
    if b.get("crack"):
        e = c.ev(b, "event_line", 1, 0.3)
        end = c.dur - 0.7 if b.get("tear") else c.dur
        crack = seg(lt, e, end)
        if b.get("tear"):
            tear = seg(lt, end, end + 0.5)
            imp.append(end)
        if b.get("cycles"):
            n = 1 + (int(b["cycles"]) - 1) * ease(seg(lt, e, end))
            ticks.append((e, end))
    panel(dr, (110, 600, 970, 1200), c.t0 + lt, hole=hole if lt > e_cut else None, cut=cut, crowd=crowd,
          hot=BAD if shape == "square" else GOOD, good=shape != "square", crack=crack, tear=tear)
    dr.text(540, 556, b.get("caption", "SKIN UNDER TENSION"), LBL - 4, DIM, weight="SemiBold")
    if b.get("hot_label") and hole and crowd > 0.3:
        qx, qy = hole.corners()[2]
        a = seg(lt, e_cut + 1.2, e_cut + 1.6)
        dr.text(qx + 40, qy - 70, b["hot_label"], LBL, mix(BGC, BAD if shape == "square" else GOOD, a))
    if n is not None:
        counter(dr, 540, 1300, b.get("counter_label", "PRESSURE CYCLES"), n, 1, col=BAD if tear > 0 else ACC)
    z = 1.0 + 0.1 * seg(lt, 0, c.dur)
    return {"cam": (z, 540, 920), "impacts": imp, "ticks": ticks}


def b_compare(dr, lt, b, c):
    L, R = b.get("left", {}), b.get("right", {})
    for side, d, x0, x1 in (("L", L, 80, 515), ("R", R, 565, 1000)):
        cx = (x0 + x1) / 2
        shape = d.get("shape", "square")
        hole = None if shape == "none" else Hole(cx, 900, 100, 135, r=5 if shape == "square" else 60)
        good = d.get("good", shape != "square")
        panel(dr, (x0, 660, x1, 1140), c.t0 + lt, hole=hole, crowd=ease(seg(lt, 0.3, 1.2)), hot=GOOD if good else BAD,
              good=good, lines=11, pull=False)
        dr.text(cx, 610, d.get("label", ""), LBL + 2, GOOD if good else BAD)
        if d.get("note"):
            dr.text(cx, 1190, d["note"], LBL - 6, mix(BGC, GOOD if good else BAD, 0.9), weight="SemiBold")
    return {"cam": (1.0 + 0.05 * seg(lt, 0, c.dur), 540, 920)}


def _vessel(dr, cx, cy, shape, lt, scale=1.0):
    infl = 0.5 - 0.5 * math.cos(lt * 2 * math.pi / 1.8)
    w, h = 150 * scale, 210 * scale
    ac = mix(BGC, ACC, 0.4 + 0.6 * infl)
    if shape == "box":
        bul = 22 * infl * scale
        pts = []
        for k in range(21):  # top edge bulging up
            f = k / 20
            pts.append((cx - w + 2 * w * f, cy - h - bul * math.sin(math.pi * f)))
        for k in range(21):
            f = k / 20
            pts.append((cx + w + bul * math.sin(math.pi * f), cy - h + 2 * h * f))
        for k in range(21):
            f = k / 20
            pts.append((cx + w - 2 * w * f, cy + h + bul * math.sin(math.pi * f)))
        for k in range(21):
            f = k / 20
            pts.append((cx - w - bul * math.sin(math.pi * f), cy + h - 2 * h * f))
        dr.poly(pts, fill=mix(BGC, LINE, 0.06), outline=LINE, width=4)
        for sx in (-1, 1):
            for sy in (-1, 1):
                dr.ellipse(cx + sx * w, cy + sy * h, 26 * scale + 8 * infl, fill=mix(BGC, BAD, 0.5 + 0.3 * infl))
        good = False
    elif shape == "cylinder":
        dr.rect(cx - w, cy - h, cx + w, cy + h, fill=mix(BGC, LINE, 0.06), outline=LINE, width=4, r=w)
        good = True
    else:
        rr = min(w, h) * 1.1
        dr.ellipse(cx, cy, rr, fill=mix(BGC, LINE, 0.06), outline=LINE, width=4)
        good = True
    for k in range(12):
        a = k * math.pi / 6
        r0, r1 = 40 * scale, (90 + 30 * infl) * scale
        dr.line([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)), (cx + r1 * math.cos(a), cy + r1 * math.sin(a))], ac, 3)
    return good


def b_vessel(dr, lt, b, c):
    shapes = b.get("shapes", ["box"])
    if len(shapes) == 1:
        _vessel(dr, 540, 900, shapes[0], c.t0 + lt, 1.4)
        if b.get("label"):
            dr.text(540, 548, b["label"], LBL, ACC, weight="SemiBold")
    else:
        for (cx, sh, lab) in ((290, shapes[0], (b.get("labels") or ["", ""])[0]),
                              (790, shapes[1], (b.get("labels") or ["", ""])[1])):
            good = _vessel(dr, cx, 900, sh, c.t0 + lt, 0.95)
            dr.text(cx, 620, lab, LBL, GOOD if good else BAD)
    return {"cam": (1.0 + 0.06 * seg(lt, 0, c.dur), 540, 920)}


def b_crack_stop(dr, lt, b, c):
    e_drill = c.ev(b, "event_line", 1, 0.3)
    grow = seg(lt, 0.2, e_drill) * 0.6 + (0 if lt < e_drill else 0)
    panel(dr, (110, 620, 970, 1180), c.t0 + lt, hole=None, crowd=0, lines=13)
    tipx = 110 + 80 + 420 * min(grow / 0.6, 1)
    pts, x, y = [(110, 900)], 110, 900
    rng = np.random.default_rng(5)
    while x < tipx:
        x += 18
        y += (rng.random() - 0.5) * 22
        pts.append((min(x, tipx), y))
    gline(dr, pts, BAD, 5, glow=0.8)
    imp = []
    if lt >= e_drill:
        k = ease_out(seg(lt, e_drill, e_drill + 0.4))
        dr.ellipse(tipx + 10, pts[-1][1], 26 * k, fill=BGC, outline=ACC, width=5)
        dr.ellipse(tipx + 10, pts[-1][1], 26 * k + 14, outline=mix(BGC, GOOD, 0.6 * k), width=6)
        if k > 0.9:
            dr.text(tipx + 10, pts[-1][1] - 90, b.get("label", "CRACK STOPPED"), LBL, GOOD)
        imp.append(e_drill)
    return {"cam": (1.05 + 0.08 * seg(lt, 0, c.dur), 520, 900), "impacts": []}


def b_stat(dr, lt, b, c):
    val = str(b.get("value", ""))
    digits = "".join(ch for ch in val if ch.isdigit())
    k = ease_out(seg(lt, 0.2, 1.4))
    shown = val
    if digits and val.replace(",", "").replace(".", "").isdigit():
        n = int(int(digits) * k)
        shown = f"{n:,}"
    gcircle(dr, 540, 900, 260 + 10 * math.sin(lt * 2), mix(BGC, ACC, 0.5), 3, glow=0.6)
    for i in range(24):
        a = lt * 0.4 + i * math.pi / 12
        dr.line([(540 + 300 * math.cos(a), 900 + 300 * math.sin(a)), (540 + 320 * math.cos(a), 900 + 320 * math.sin(a))],
                DIM, 3)
    dr.text(540, 880, shown, 130, ACC, weight="Black")
    dr.text(540, 1010, b.get("label", ""), LBL + 2, LINE, weight="SemiBold")
    return {"cam": (1.0 + 0.05 * seg(lt, 0, c.dur), 540, 920), "ticks": [(0.2, 1.4)] if digits else []}


def b_year(dr, lt, b, c):
    year = str(b.get("year", ""))
    dr.line([(80, 1000), (1000, 1000)], DIM, 3)
    for i in range(9):
        x = 120 + i * 105
        dr.line([(x, 985), (x, 1015)], DIM, 3)
    k = ease_out(seg(lt, 0.1, 0.9))
    x = lerp(120, 540, k)
    dr.ellipse(x, 1000, 18, fill=ACC)
    dr.text(540, 860, year, 150, ACC, weight="Black")
    dr.text(540, 1090, b.get("label", ""), LBL + 2, LINE, weight="SemiBold")
    return {"cam": (1.0 + 0.06 * seg(lt, 0, c.dur), 540, 940)}




# ------------------------------------------------------------------ family: locks (mechanism only)

def b_lock_intro(dr, lt, b, c):
    """Hook: a big, clearly recognisable key with its 5 heights marked, then it slides into the cut-open lock."""
    if lt < 1.9:
        xt = 985 + 490 * ease(seg(lt, 1.45, 1.9))
        LK.key_shape(dr, xt, LK.RIGHT, dy=-105 + 30 * ease(seg(lt, 0, 1.15)),
                     glow=0.35, markers=seg(lt, 0.35, 1.4) * 1.2, hero=True)
        dr.text(540, 635, b.get("label", "YOUR KEY"), 48, ACC)
        return {"cam": (1.0, 540, 900), "whoosh": [1.45]}
    xt = lerp(-150, LK.FULL, ease(seg(lt, 1.9, 3.2)))
    e = max(3.4, c.ev(b, "event_line", 1, 0.2) if not c.hook else 3.4)
    al = [seg(lt, e + i * 0.12, e + i * 0.12 + 0.15) for i in range(5)]
    LK.cutaway(dr, xt, LK.RIGHT, align=al, line_ok=seg(lt, e + 0.7, e + 0.9))
    a = fade_in_out(lt, 1.9, 2.9, 0.2)
    if a > 0:
        dr.text(540, 500, "LOOK INSIDE", 40, mix(BGC, ACC, a))
    return {"cam": (1.3 + 0.03 * seg(lt, 1.9, c.dur), 540, 820), "clicks": [2.3 + 0.18 * i for i in range(6)],
            "chimes": [e]}


def b_lock_pins(dr, lt, b, c):
    key = b.get("key", "none")
    hl = 1.0 if b.get("highlight") else 0.0
    res = {"cam": (1.3 + 0.05 * seg(lt, 0, c.dur), 540, 820)}
    if key == "none":
        xt = lerp(LK.FULL, -260, ease(seg(lt, 0, 0.6)))
        LK.cutaway(dr, xt, LK.RIGHT, spring_hl=hl * seg(lt, 0.4, 0.9))
        if hl:
            a = seg(lt, 0.6, 1.0)
            dr.text(300, 505, "SPRINGS", 34, mix(BGC, ACC, a))
            dr.text(660, 505, "SPLIT LINE", 34, mix(BGC, ACC, a))
        return res
    cuts = LK.WRONG if key == "wrong" else LK.RIGHT
    e0 = c.ev(b, "event_line", 0, 0.1)
    e1 = c.ev(b, "result_line", 1, 0.3)
    xt = lerp(-260, LK.FULL, ease(seg(lt, e0, e0 + 1.8)))
    res["clicks"] = [e0 + 0.5 + 0.2 * i for i in range(6)]
    if key == "wrong":
        jam = seg(lt, e1 - 0.2, e1)
        jig = 6 * math.sin((lt - e1) * 20) * (1 - seg(lt, e1, e1 + 1.2)) if e1 < lt < e1 + 1.2 else 0
        LK.cutaway(dr, xt, cuts, jig=jig, jam=jam)
        if jam > 0:
            dr.text(540, 1120, "CAN'T TURN", 46, mix(BGC, BAD, jam))
        res["impacts"] = [e1]
    else:
        al = [seg(lt, e1 + i * 0.12, e1 + i * 0.12 + 0.15) for i in range(5)]
        ok = seg(lt, e1 + 0.7, e1 + 0.9)
        LK.cutaway(dr, xt, cuts, align=al, line_ok=ok)
        if ok > 0:
            dr.text(540, 1120, "ALL ON ONE LINE", 46, mix(BGC, GOOD, ok))
        res["chimes"] = [e1]
    return res


def b_lock_turn(dr, lt, b, c):
    k = ease(seg(lt, 0.5, 2.3))
    LK.front(dr, k, fade_in_out(lt, 0.3, 2.7, 0.3))
    return {"cam": (1.15 + 0.05 * seg(lt, 0, c.dur), 540, 900), "whoosh": [0.5], "thunks": [2.3]}

def b_tape_hook(dr, lt, b, c):
    mode = b["mode"]
    if mode in ("hook", "zero"):
        p = .5 - .5 * math.cos(lt * (3.7 if mode == "hook" else 1.9))
    elif mode == "pull":
        p = 1 - ease(seg(lt, 0, 1.15))
    else:
        p = ease(seg(lt, 0, 1.15))
    ME.draw_tape(dr, p, mode, lt)
    return {"cam": (1.0 + .07 * seg(lt, 0, c.dur), 550, 880),
            "clicks": [.8] if mode in ("push", "pull") else [.4, 1.2]}


# ------------------------------------------------------------------ family: elevator (safety brake)

def b_elev_shaft(dr, lt, b, c):
    e = c.ev(b)
    st = EL.shaft(dr, lt, e)
    imp = [e, e + st["t_hit"]]
    zin = 1.0 + 0.12 * (1 - ease(seg(lt, 0, 1.6)))        # starts tight on the car, pulls out as it falls
    cyy = lerp(930, 990, ease(seg(lt, 0, 1.6)))
    return {"cam": (zin + 0.04 * seg(lt, 1.6, c.dur), 540, cyy), "impacts": imp, "whoosh": [e],
            "beds": [(e + 0.05, e + st["t_hit"], 0.5)]}


def b_elev_governor(dr, lt, b, c):
    e = c.ev(b)
    EL.governor(dr, lt, e)
    z = 1.0 + 0.10 * ease(seg(lt, e + 0.6, e + 1.6)) - 0.05 * ease(seg(lt, e + 2.2, e + 3.2))
    return {"cam": (z, 540, lerp(990, 960, ease(seg(lt, e + 0.6, e + 1.6))), ), "clicks": [e + 1.45], "ticks": [(e, e + 1.4)],
            "thunks": [e + 1.5]}


def b_elev_brake(dr, lt, b, c):
    e = c.ev(b)
    EL.safety_gear(dr, lt, e)
    z = 1.0 + 0.11 * ease(seg(lt, e + 0.2, e + 0.9)) - 0.06 * ease(seg(lt, e + 2.0, e + 3.2))
    return {"cam": (z, 540, lerp(990, 1010, ease(seg(lt, e + 0.2, e + 0.9)))), "thunks": [e + 0.7],
            "ticks": [(e + 0.7, e + 1.6)], "beds": [(e + 0.7, e + 1.7, 0.45)]}


def b_drain_trap(dr, lt, b, c):
    from families.drain import draw_drain
    mode = b["mode"]
    draw_drain(dr, mode, lt)
    return {"cam": (1.0 + .10 * ease(seg(lt, 0, c.dur)), 520, 925),
            "clicks": [.3, .76, 1.23] if mode in ("hook", "flow") else [.8]}


# ------------------------------------------------------------------ family: engine (four-stroke)

ENGINE_STROKE = {"intake": 0, "compression": 1, "power": 2, "exhaust": 3}


def _spark(phi):
    p = phi % 720
    return max(0.0, 1 - abs(p - 368) / 30) if 330 < p < 420 else 0.0


def b_engine(dr, lt, b, c):
    mode = b.get("mode", "cycle")
    e = c.ev(b)
    imp, hl = [], 0.0
    if mode == "hook":  # spark in the first half second, then the engine keeps running
        phi = 330 + 60 * lt if lt < 0.5 else 360 + (lt - 0.5) * 260
        imp = [0.5]
    elif mode in ENGINE_STROKE:
        start = ENGINE_STROKE[mode] * 180
        if lt < e:  # settle at the start of the stroke being explained
            phi = start + 8 * seg(lt, 0, e)
        else:  # show THIS stroke again and again while it is being explained (never drift into the next one)
            k = ((lt - e) % 3.0) / 2.7
            phi = start + 8 + 168 * ease(min(1.0, k))
        if mode == "power":
            imp = [e + 0.05]
    elif mode == "crank":
        phi, hl = lt * 170, ease(seg(lt, e, e + 0.8))
    else:  # cycle
        phi = 20 + lt * 240
    EN.draw(dr, phi, spark=_spark(phi), crank_hl=hl)
    return {"cam": (1.0 + 0.05 * seg(lt, 0, c.dur), 540, 990), "impacts": imp,
            "whoosh": [e] if mode in ("intake", "exhaust") else []}


# ------------------------------------------------------------------ family: gears

def b_gears(dr, lt, b, c):
    mode = b.get("mode", "ratio")
    e = c.ev(b)
    res = {"cam": (1.0 + 0.05 * seg(lt, 0, c.dur), 540, 980)}
    if mode == "hook":  # the small gear races, the big one crawls; the trade is spelled out at 0.5 s
        GR.ratio_scene(dr, lt, speed=6.0, highlight=ease(seg(lt, 0.5, 0.9)))
        res["impacts"] = [0.5]
    elif mode == "ratio":
        GR.ratio_scene(dr, lt, highlight=ease(seg(lt, e, e + 0.6)))
        res["chimes"] = [e]
    elif mode == "train":
        GR.train_scene(dr, lt, highlight=ease(seg(lt, e, e + 0.6)))
    elif mode in ("first", "second"):
        GR.gearbox_scene(dr, lt, 0.0 if mode == "first" else 1.0)
    else:  # shift: the collar slides from 1st to 2nd at event_line
        GR.gearbox_scene(dr, lt, ease(seg(lt, e, e + 1.0)))
        res["thunks"] = [e + 1.0]
    return res


# ------------------------------------------------------------------ family: stapler

def _press_cycle(u):
    """One press: head down, blade drives, hold, release, feed. Returns open_k, drive, feed, crush."""
    if u < 0.5:
        return 1 - ease(u / 0.5), 0.0, 0.0, 0.0
    if u < 0.8:
        return 0.0, ease((u - 0.5) / 0.3), 0.0, 0.0
    if u < 1.2:
        return 0.0, 1.0, 0.0, seg(u, 0.8, 1.2)
    if u < 1.6:
        k = ease((u - 1.2) / 0.4)
        return k, 1 - k, 0.0, 0.0
    if u < 2.0:
        return 1.0, 0.0, ease((u - 1.6) / 0.4), 0.0
    return 1.0, 0.0, 1.0, 0.0


def b_stapler(dr, lt, b, c):
    mode = b.get("mode", "press")
    e = c.ev(b)
    res = {"cam": (1.0 + 0.05 * seg(lt, 0, c.dur), 540, 1000)}
    if mode in ("fold_in", "fold_out"):
        k = ease(seg(((lt - e) % 4.5) if lt >= e else 0, 0, 2.6))
        ST.front(dr, k, outward=mode == "fold_out", t=lt)
        res["clicks"] = [e + 1.4]
        return res
    if mode == "hook":
        u = (lt % 2.4) * (2.0 / 2.4) + 0.2 if lt >= 0 else 0  # first strike lands at ~0.5 s
        res["impacts"] = [0.5]
    elif mode == "feed":
        u = 1.2 + ((lt - e) % 1.6) if lt >= e else 0.0
    else:
        u = ((lt - e) % 3.0) if lt >= e else 0.0
        res["thunks"] = [e + 0.8]
    res["cam"] = (1.2 + 0.04 * seg(lt, 0, c.dur), 585, 1130)  # side view: fill the frame with the stapler
    open_k, drive, feed, crush = _press_cycle(u)
    if lt < e and mode != "hook":
        open_k = 1.0 - 0.06 * math.sin(lt * 3)  # idle: the hand rests on the arm
    ST.side(dr, open_k, drive, feed, lt, crush=crush)
    return res


# ------------------------------------------------------------------ family: seatbelt

def b_seatbelt(dr, lt, b, c):
    mode = b.get("mode", "slow")
    e = c.ev(b)
    res = {"cam": (1.0 + 0.04 * seg(lt, 0, c.dur), 540, 990)}
    if mode in ("hook", "crash", "safe"):
        hit = 0.5 if mode == "hook" else e
        BELTF.crash(dr, lt, hit if mode != "safe" else 1e9, ghost=mode != "safe", safe_only=mode == "safe")
        push = ease(seg(lt, hit, hit + 0.9))  # after the stop the camera rushes into the cabin
        z = 1.05 + 0.33 * push if mode != "safe" else 1.08
        res["cam"] = (z, lerp(540, 575, push), lerp(1000, 1020, push))
        if mode != "safe":
            res["impacts"] = [hit]
        return res
    slow = 0.7 * lt
    if mode == "slow":
        BELTF.retractor(dr, lt, slow, payout=0.45 * seg(lt, 0, c.dur))
    elif mode == "yank":
        fast = 0.7 * min(lt, e) + 9.0 * max(0.0, min(lt, e + 0.35) - e)
        BELTF.retractor(dr, lt, fast, fly=ease(seg(lt, e, e + 0.3)), pawl=ease(seg(lt, e + 0.25, e + 0.4)),
                     payout=0.2 + 0.15 * seg(lt, e, e + 0.35))
        res["clicks"] = [e + 0.4]
    elif mode == "brake":
        ang = 0.7 * min(lt, e + 0.3)
        BELTF.retractor(dr, lt, ang, ball=ease(seg(lt, e, e + 0.3)), pawl=ease(seg(lt, e + 0.25, e + 0.45)), payout=0.3)
        res["clicks"] = [e + 0.45]
    else:  # pretension: the charge fires at event_line and winds the belt back
        k = seg(lt, e, e + 0.8)
        ang = 0.4 * min(lt, e) - 3.0 * ease(k)
        BELTF.retractor(dr, lt, ang, payout=0.4 * (1 - ease(k)), pretension=k if lt >= e else 0.0)
        res["impacts"] = [e + 0.05]
    return res


BEATS = {"lock_intro": b_lock_intro, "lock_pins": b_lock_pins, "lock_turn": b_lock_turn,
         "drain_trap": b_drain_trap,
         "tape_hook": b_tape_hook,
         "engine": b_engine, "gears": b_gears, "stapler": b_stapler, "seatbelt": b_seatbelt,
         "elev_shaft": b_elev_shaft, "elev_governor": b_elev_governor, "elev_brake": b_elev_brake,
         "airplane": b_airplane, "window": b_window, "panel": b_panel, "compare": b_compare, "vessel": b_vessel,
         "crack_stop": b_crack_stop, "stat": b_stat, "year": b_year}

if os.environ.get("BW_CUSTOM_DIR") and os.path.isdir(os.environ["BW_CUSTOM_DIR"]):
    # owner drawings: only ever set by sandbox.run_beats (user nobody, no API keys)
    sys.path.insert(0, os.path.join(HERE, "v2"))
    from custom_families import load_into
    load_into(BEATS, seg, os.environ["BW_CUSTOM_DIR"])



# ------------------------------------------------------------------ scene module API (used by run_scene.py)

CLEAN = os.environ.get("BW_CLEAN") == "1"
SB = json.load(open(os.environ["BW_STORYBOARD"]))
TL = json.load(open(os.environ["BW_TIMELINE"]))
story = Story.from_timeline(TL)
DUR = story.dur
N = len(story.chapters)
CTX = [Ctx(story, i) for i in range(N)]
BEATLIST = [ch["beat"] for ch in SB["chapters"]]
CLOSER_BEAT = SB.get("closer", {}).get("beat") or BEATLIST[-1]


def _chapter(t):
    i = story.chapter_at(t)
    return N if (story.closer and t >= story.closer[0]) else (i or 0)


def _draw(ci, t):
    img = grid()
    dr = D(img)
    dust(dr, t)
    if ci >= N:  # closer: replay last beat (dimmed in post)
        c = CTX[N - 1]
        beat = CLOSER_BEAT
        res = BEATS[beat["type"]](dr, min(t - c.t0, c.dur + 5), beat, c)
    else:
        c = CTX[ci]
        res = BEATS[BEATLIST[ci]["type"]](dr, t - c.t0, BEATLIST[ci], c)
    z, cx, cy = res.get("cam", (1.0, 540, 920))
    return cam_crop(img, z, cx, cy).resize((W, H), Image.LANCZOS), res


def _impacts():
    out = []
    for ci in range(N):
        c = CTX[ci]
        img = None
        # evaluate the beat once at its end to collect declared event times
        res = BEATS[BEATLIST[ci]["type"]](D(Image.new("RGB", (8, 8))), c.dur - 0.01, BEATLIST[ci], c)
        out += [c.t0 + x for x in res.get("impacts", [])]
    return out


try:
    IMPACTS = _impacts()
except Exception:
    IMPACTS = []


def frame(t):
    ci = _chapter(t)
    img, _ = _draw(ci, t)
    t0 = story.t_of(ci) if ci < N else story.closer[0]
    if 0 < ci < N + 1 and t - t0 < 0.35 and ci != N:
        prev, _ = _draw(ci - 1, t)
        img = Image.blend(prev, img, ease(seg(t, t0, t0 + 0.35)))
    for ti in IMPACTS:
        if ti < t < ti + 0.6:
            e = 1 - seg(t, ti, ti + 0.6)
            w, h = img.size
            dx, dy = int(14 * e * math.sin(t * 90)), int(11 * e * math.cos(t * 77))
            img = img.transform(img.size, Image.AFFINE, (1, 0, dx, 0, 1, dy))
    return img


def extra(d, t, A):
    pass


def post(img, t):
    for ti in IMPACTS:
        if ti < t < ti + 0.5:
            img = Image.blend(img, Image.new("RGB", img.size, (150, 20, 20)), 0.24 * (1 - seg(t, ti, ti + 0.5)))
    if CLEAN:  # long-form source: picture only; longform.py draws its own titles and subtitles beside it
        return bloom_vignette(img)
    if story.closer and t > story.closer[0]:
        img = Image.blend(img, Image.new("RGB", img.size, (6, 10, 20)), 0.72 * seg(t, story.closer[0], story.closer[0] + 0.6))
    k = clamp01((DUR - t) / 0.4)  # fade OUT only; frame 0 is fully lit
    if k < 1:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, k)
    img = bloom_vignette(img)
    return story.overlay(img, t, extra)


def audio(path):
    au = Audio(DUR, seed=7)
    au.pad(0, DUR, freqs=(73.4, 110, 138.6, 164.8), gain=0.05)
    for i in range(1, N):
        tc = story.t_of(i)
        au.whoosh(tc - 0.25, 0.5, 0.2)
        au.click(tc, 2400, 0.25)
    for ti in IMPACTS:
        au.crack(ti, 0.8)
        au.thunk(ti + 0.05, 0.9)
    for ci in range(N):
        c = CTX[ci]
        res = BEATS[BEATLIST[ci]["type"]](D(Image.new("RGB", (8, 8))), c.dur - 0.01, BEATLIST[ci], c)
        for x in res.get("whoosh", []):
            au.whoosh(c.t0 + x, 0.5, 0.22)
        for x in res.get("clicks", []):
            au.click(c.t0 + x, 2600, 0.3)
        for a_, b_, g_ in res.get("beds", []):
            au.bed(c.t0 + a_, c.t0 + b_, g_, smooth=2)
        for x in res.get("thunks", []):
            au.thunk(c.t0 + x, 0.9)
        for x in res.get("chimes", []):
            for i, f in enumerate([660, 740, 830, 880, 990]):
                au.chime(c.t0 + x + i * 0.12, f, 0.18, 0.4)
        for a, b in res.get("ticks", []):
            tt = c.t0 + a
            while tt < c.t0 + b:
                au.click(tt, 1600, 0.12)
                tt += max(0.05, 0.3 * (1 - seg(tt, c.t0 + a, c.t0 + b)))
    if story.closer:
        au.chime(story.closer[0] + 0.1, 523, 0.25, 2.0)
        au.chime(story.closer[0] + 0.1, 784, 0.18, 2.0)
    au.write(path)

