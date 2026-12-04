"""Beat catalog (prompt text) + storyboard validation. Keep in sync with beats.BEATS."""
CATALOG = """BEATS (family: pressure_shape + generic). One beat per chapter. Params not listed are not allowed.
- airplane: side view of an airliner in clouds. {windows: "round"|"square", highlight: bool (one window glows),
    inflate: bool (cabin pressure arrows), cycles_counter: bool (inflate/deflate with FLIGHTS counter),
    crack: bool (red crack on the roof at event_line), event_line: int, label: str<=28 chars,
    stat: {value: str<=14, label: str<=18} shown at stat_line: int}
- window: big airliner window close-up with clouds. {shape: "square"|"round", crack: bool (corners crack at event_line),
    event_line: int, flow: bool (force rings flow smoothly around it)}
- panel: skin panel under tension with flowing force lines. {shape: "square"|"round"|"none" (hole cut at cut_line),
    cut_line: int, hot_label: str<=14 (label at the corner), crack: bool (fatigue crack grows from corner at event_line),
    event_line: int, cycles: int (counter climbs to this while the crack grows; use only a sourced number),
    counter_label: str<=26, tear: bool (panel rips at chapter end), caption: str<=30}
- compare: two panels side by side. {left: {shape, label<=12, note<=24, good: bool}, right: {...}}
- vessel: pressurised container(s) breathing. {shapes: ["box"|"cylinder"|"sphere"] (1 or 2), labels: [str<=12, str<=12], label: str<=28}
    box corners glow red and bulge; cylinder/sphere stay even.
- crack_stop: a crack grows across a panel; at event_line a hole is drilled at its tip and it stops. {event_line: int, label: str<=16}
- lock_intro: HOOK ONLY. A big key with its 5 cut heights numbered, then it slides into a cut-open pin tumbler lock
    and all 5 pins line up. {label: str<=14 (e.g. "YOUR KEY")}
- lock_pins: cut-open pin tumbler lock. {key: "none"|"wrong"|"right", highlight: bool (springs + split line labelled,
    key "none" only), event_line: int (key goes in), result_line: int (wrong: pins jam, CAN'T TURN; right: ALL ON ONE LINE)}
- lock_turn: front view, the cylinder turns and the cam pulls the bolt out of the door frame. {}
    Locks family: explain the mechanism only, never picking/bumping/bypassing.
- drain_trap: plumbing family. Sink, cutaway U-bend, water flow and retained water seal.
    {mode: "hook"|"flow"|"hold"|"seal"|"answer"}; use hook, flow, hold, seal in that order.
- elev_shaft: HOOK ONLY (elevator family). Cut-away elevator shaft; at event_line every rope snaps, the car drops about 2 m and
    the safety gear catches it (speed readout, red flash). {event_line: int}
- elev_governor: speed governor wheel with flyweights that swing out as the car speeds up; past the trip limit a jaw locks
    its rope. {event_line: int (car starts running away)}
- elev_brake: cross-section of rail, housing and wedges; the locked rope pulls the wedges up the incline until they squeeze the
    guide rail, sparks fly, friction stops the car. {event_line: int (wedges start to rise)}
- engine: ENGINE family. Cut-away single-cylinder four-stroke engine: piston, rod, crank, intake/exhaust valves,
    spark plug, coloured gas. {mode: "hook" (HOOK ONLY: spark + blast in the first second) | "cycle" (all four strokes
    looping) | "intake" | "compression" | "power" | "exhaust" (that stroke slowly, starting at event_line) |
    "crank" (up-down motion turned into rotation, crank highlighted), event_line: int}
- gears: GEARS family. Spur gears with real tooth counts. {mode: "hook" (HOOK ONLY: a small gear races a big one, the
    speed-for-force trade appears at 0.5 s) | "ratio" (12-tooth gear turns a 36-tooth gear, turn counters, trade spelled
    out at event_line) | "train" (three gears, alternating directions) | "first" | "second" (two-speed gearbox, a
    sliding collar locks one pair to the wheel shaft) | "shift" (collar slides from 1st to 2nd at event_line),
    event_line: int}
- stapler: STAPLER family. {mode: "hook" (HOOK ONLY: the stapler slams, staple punched at 0.5 s) | "press" (side
    cut-away: head lowers, blade drives the front staple through paper, at event_line) | "feed" (release: the spring
    slides the next staple forward) | "fold_in" (front close-up: anvil grooves fold the legs inward, locked) |
    "fold_out" (anvil turned: legs fold outward, "pinning", easy to pull), event_line: int}
- seatbelt: SEATBELT family. {mode: "hook" (HOOK ONLY: night drive, sudden stop at 0.5 s, belt locks, a red
    "no belt" ghost flies on) | "crash" (same, stop at event_line) | "safe" (calm drive, closer) | "slow" (retractor
    cut-away: gentle pull, spool turns freely) | "yank" (fast pull: flyweight swings out, pawl locks the ratchet) |
    "brake" (car decelerates: steel ball rolls and trips the pawl) | "pretension" (a small charge fires and winds the
    belt tight), event_line: int}
- stat: one big number or short value with a label. {value: str<=8, label: str<=26}  (counts up if numeric)
- year: a year on a timeline. {year: "1954", label: str<=26}
"""


SCHEMA = {
    "drain_trap": {"mode": ("hook", "flow", "hold", "seal", "answer")},
    "tape_hook": {"mode": ("hook", "pull", "push", "zero")},
    "airplane": {"windows": ("round", "square"), "highlight": bool, "inflate": bool, "cycles_counter": bool,
                 "crack": bool, "event_line": int, "label": 28, "stat": dict, "stat_line": int, "counter_label": 26},
    "window": {"shape": ("square", "round"), "crack": bool, "event_line": int, "flow": bool},
    "panel": {"shape": ("square", "round", "none"), "cut_line": int, "hot_label": 14, "crack": bool, "event_line": int,
              "cycles": int, "counter_label": 26, "tear": bool, "caption": 30},
    "compare": {"left": dict, "right": dict},
    "vessel": {"shapes": list, "labels": list, "label": 28},
    "crack_stop": {"event_line": int, "label": 16},
    "lock_intro": {"label": 14},
    "lock_pins": {"key": ("none", "wrong", "right"), "highlight": bool, "event_line": int, "result_line": int},
    "lock_turn": {},
    "elev_shaft": {"event_line": int},
    "elev_governor": {"event_line": int},
    "elev_brake": {"event_line": int},
    "engine": {"mode": ("hook", "cycle", "intake", "compression", "power", "exhaust", "crank"), "event_line": int},
    "gears": {"mode": ("hook", "ratio", "train", "first", "second", "shift"), "event_line": int},
    "stapler": {"mode": ("hook", "press", "feed", "fold_in", "fold_out"), "event_line": int},
    "seatbelt": {"mode": ("hook", "crash", "safe", "slow", "yank", "brake", "pretension"), "event_line": int},
    "stat": {"value": 8, "label": 26},
    "year": {"year": 6, "label": 26},
}

try:  # owner drawings pasted in the Control Center (metadata only: the code is never imported here)
    from custom_families import active as _active_custom
    CUSTOM = {c["family"]: c for c in _active_custom()}
except Exception:  # noqa: BLE001 - a broken drawing must never stop the built-in families
    CUSTOM = {}
for _f, _c in CUSTOM.items():
    CATALOG += _c["catalog"]
    SCHEMA[_f] = {"mode": tuple(_c["modes"]), "event_line": int}


def validate(sb):
    """Return list of problems (empty = valid). Pure Python, no API."""
    p = []
    ch = sb.get("chapters", [])
    family = sb.get("family")
    pressure = {"airplane", "window", "panel", "compare", "vessel", "crack_stop"}
    locks = {"lock_intro", "lock_pins", "lock_turn"}
    elevator = {"elev_shaft", "elev_governor", "elev_brake"}
    allowed = {"pressure_shape": pressure, "locks": locks, "measuring": {"tape_hook"},
               "elevator": elevator, "plumbing": {"drain_trap"}, "engine": {"engine"}, "gears": {"gears"}, "stapler": {"stapler"}, "seatbelt": {"seatbelt"},
               **{f: {f} for f in CUSTOM}}.get(family, set())
    if not allowed:
        p.append("unsupported visual family")
    openings = {"locks": {"lock_intro"}, "pressure_shape": pressure, "measuring": {"tape_hook"},
                "elevator": {"elev_shaft"}, "plumbing": {"drain_trap"}, "engine": {"engine"}, "gears": {"gears"}, "stapler": {"stapler"}, "seatbelt": {"seatbelt"},
                **{f: {f} for f in CUSTOM}}
    if family in CUSTOM and ch and ch[0].get("beat", {}).get("type") != family:
        p.append(f"{family} episode must open with one of its own modes")
    if ch and ch[0].get("beat", {}).get("type") not in openings.get(family, set()):
        p.append("first chapter must show the topic's mechanism, not a generic card")
    if family == "measuring":
        modes = [c.get("beat", {}).get("mode") for c in ch]
        if modes != ["hook", "pull", "push", "zero"]:
            p.append("tape episode must show the movement, pull, push, and zero reference in order")
    if family == "plumbing":
        if [c.get("beat", {}).get("mode") for c in ch] != ["hook", "flow", "hold", "seal"]:
            p.append("drain episode must show the sink, flow, retained water, and seal in order")
    if family == "seatbelt" and ch and ch[0].get("beat", {}).get("mode") != "hook":
        p.append("seatbelt episode must open with the crash hook")
    if family == "stapler" and ch and ch[0].get("beat", {}).get("mode") != "hook":
        p.append("stapler episode must open with the hook beat")
    if family == "gears" and ch and ch[0].get("beat", {}).get("mode") != "hook":
        p.append("gears episode must open with the hook beat")
    if family == "engine" and ch and ch[0].get("beat", {}).get("mode") != "hook":
        p.append("engine episode must open with the hook (spark) beat")
    if not (4 <= len(ch) <= 7):
        p.append(f"need 4-7 chapters, got {len(ch)}")
    words = 0
    for i, c in enumerate(ch):
        for k in ("chip", "title", "accent", "lines", "beat"):
            if k not in c:
                p.append(f"chapter {i}: missing {k}")
        if len(c.get("title", "")) > 22:
            p.append(f"chapter {i}: title > 22 chars")
        for l in c.get("lines", []):
            n = len(l.split())
            words += n
            for s in l.replace("?", ".").replace("!", ".").split("."):
                if len(s.split()) > 16:
                    p.append(f"chapter {i}: sentence > 16 words: {s.strip()[:40]}")
        b = c.get("beat", {})
        t = b.get("type")
        if t not in SCHEMA:
            p.append(f"chapter {i}: unknown beat {t}")
            continue
        if t not in allowed | {"stat", "year"}:
            p.append(f"chapter {i}: {t} does not belong to {family}")
        if i and t == "lock_intro":
            p.append("lock_intro is reserved for the opening")
        for k, v in b.items():
            if k == "type":
                continue
            if k not in SCHEMA[t]:
                p.append(f"chapter {i}: beat {t} has unknown param {k}")
                continue
            rule = SCHEMA[t][k]
            if isinstance(rule, tuple) and v not in rule:
                p.append(f"chapter {i}: {t}.{k} must be one of {rule}")
            elif type(rule) is int and (not isinstance(v, str) or len(v) > rule):
                p.append(f"chapter {i}: {t}.{k} must be text up to {rule} chars")
            elif rule is bool and not isinstance(v, bool):
                p.append(f"chapter {i}: {t}.{k} must be true/false")
            elif rule is int and type(v) is not int:
                p.append(f"chapter {i}: {t}.{k} must be an integer")
            elif rule in (dict, list) and not isinstance(v, rule):
                p.append(f"chapter {i}: {t}.{k} must be a {rule.__name__}")
            if k in ("event_line", "cut_line", "stat_line", "result_line") and isinstance(v, int) and not (0 <= v < len(c.get("lines", []))):
                p.append(f"chapter {i}: {k}={v} is not a line index of this chapter")
    cl = sb.get("closer", {})
    if "beat" in cl and cl["beat"].get("type") not in allowed:
        p.append("closing visual does not belong to the selected family")
    for k in ("title", "accent", "line"):
        if k not in cl:
            p.append(f"closer: missing {k}")
    words += len(cl.get("line", "").split())
    if not (80 <= words <= 108):  # Control Center production contract caps narration at 110 words
        p.append(f"total narration {words} words (need 80-108)")
    if not sb.get("claims"):
        p.append("no claims/sources")
    elif len({c.get("source") for c in sb["claims"] if c.get("source")}) < 2:
        p.append("need at least 2 distinct fact sources")
    if not sb.get("metadata", {}).get("title"):
        p.append("metadata.title missing")
    return p
