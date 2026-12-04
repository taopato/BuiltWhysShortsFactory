"""Owner drawings: new visual families pasted from the Control Center ("Çizim ekle").

The owner asks ChatGPT/Claude for ONE Python file (the contract is in automation/drawings.py PROMPT) and pastes it.
Files live in <studio>/drawings/<id>/:
    meta.json     written by the Control Center: family, version, owner_state (new|approved|off), approved_version
    v<N>.py       the pasted code, version N
    result.json   written here (worker): {version, state: rendering|preview_ready|fix_needed, message, log}
    preview_v<N>.mp4

Safety: pasted code is never imported by a process that holds API keys. Its metadata (FAMILY, MODES, ...) is read
with ast.literal_eval; the drawing itself only runs inside sandbox.run_beats (user nobody, clean env, timeout),
and the same static check runs again there before import.
"""
import ast, json, os, re, shutil, sys, time
from pathlib import Path

V2 = os.path.dirname(os.path.abspath(__file__))
STUDIO_CODE = os.path.dirname(V2)
STUDIO = Path(os.environ.get("BW_STUDIO_DIR", "/data/storage/studio"))
STARTED = time.time()  # only the worker renders: a "rendering" mark older than this process was cut off by a restart

ALLOWED_MODULES = {"math", "random", "colorsys"}
BP_NAMES = {"lerp", "mix", "seg", "ease", "ease_out", "clamp01", "shade_rect", "soft_shadow", "gline", "gcircle",
            "grect", "hatch", "dim_label", "NAVY", "LINE", "DIM", "FAINT", "ACC", "BAD", "GOOD", "WATER", "BGC", "W", "H"}
BANNED_NAMES = {"exec", "eval", "compile", "open", "__import__", "globals", "locals", "vars", "getattr", "setattr",
                "delattr", "input", "breakpoint", "exit", "quit", "memoryview", "help", "type", "object", "super",
                "dir", "id", "print"}
TAKEN = {"pressure_shape", "locks", "measuring", "elevator", "plumbing", "engine", "gears", "stapler", "seatbelt",
         "drain_trap", "tape_hook", "airplane", "window", "panel", "compare", "vessel", "crack_stop", "lock_intro",
         "lock_pins", "lock_turn", "elev_shaft", "elev_governor", "elev_brake", "stat", "year", "none"}
TOP_LEVEL = (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.ClassDef, ast.Expr)


def check_source(src):
    """Static check of a pasted drawing. Returns (meta, problems); problems are short English sentences that are
    pasted back to the AI as they are. Keep in sync with automation/drawings.py (a test compares both)."""
    problems = []
    if len(src) > 60_000:
        return None, ["The file is too long (max 60 000 characters)."]
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        return None, [f"Python syntax error on line {e.lineno}: {e.msg}."]
    for node in tree.body:
        if not isinstance(node, TOP_LEVEL):
            problems.append(f"Line {node.lineno}: only imports, constants, functions and classes may be at top level.")
        elif isinstance(node, ast.Expr) and not (isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
            problems.append(f"Line {node.lineno}: do not run code at top level; put it inside draw().")
    for node in ast.walk(tree):
        line = getattr(node, "lineno", "?")
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_MODULES:
                    problems.append(f"Line {line}: 'import {a.name}' is not allowed. Only math, random, colorsys and bp.")
        elif isinstance(node, ast.ImportFrom):
            if node.level or (node.module != "bp" and node.module not in ALLOWED_MODULES):
                problems.append(f"Line {line}: 'from {node.module} import' is not allowed. Only math, random, colorsys and bp.")
            elif node.module == "bp":
                for a in node.names:
                    if a.name not in BP_NAMES:
                        problems.append(f"Line {line}: 'from bp import {a.name}' is not allowed. Allowed names: "
                                        + ", ".join(sorted(BP_NAMES)) + ".")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            problems.append(f"Line {line}: attributes starting with '_' ({node.attr}) are not allowed.")
        elif isinstance(node, ast.Name) and (node.id.startswith("__") or node.id in BANNED_NAMES):
            problems.append(f"Line {line}: '{node.id}' is not allowed.")
        elif isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith, ast.Global, ast.Nonlocal)):
            problems.append(f"Line {line}: async code and global/nonlocal are not allowed.")
    meta = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                and node.targets[0].id in ("FAMILY", "TITLE_TR", "KEYWORDS", "MODES", "DRAWS"):
            try:
                meta[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                problems.append(f"Line {node.lineno}: {node.targets[0].id} must be a plain value (text, list or dict).")
    fam = meta.get("FAMILY")
    if not (isinstance(fam, str) and re.fullmatch(r"[a-z][a-z0-9_]{2,23}", fam)):
        problems.append("FAMILY must be a short lowercase name like \"airbag\" (letters, digits, _).")
    elif fam in TAKEN:
        problems.append(f"FAMILY \"{fam}\" is already used by a built-in drawing; pick another name.")
    if not (isinstance(meta.get("TITLE_TR"), str) and 0 < len(meta["TITLE_TR"]) <= 40):
        problems.append("TITLE_TR must be a Turkish name of up to 40 characters, e.g. \"Hava yastığı\".")
    kws = meta.get("KEYWORDS")
    if not (isinstance(kws, (list, tuple)) and 1 <= len(kws) <= 20 and all(isinstance(k, str) and 2 < len(k) <= 40 for k in kws)):
        problems.append("KEYWORDS must be a list of 1-20 short English words or phrases found in topic titles.")
    modes = meta.get("MODES")
    if not (isinstance(modes, dict) and 2 <= len(modes) <= 30):
        problems.append("MODES must be a dict with 2-30 entries: {\"hook\": \"...\", \"other_mode\": \"...\"}.")
    else:
        if "hook" not in modes:
            problems.append("MODES must contain \"hook\": the dramatic first 2 seconds.")
        for k, v in modes.items():
            if not (isinstance(k, str) and re.fullmatch(r"[a-z][a-z0-9_]{1,15}", k) and isinstance(v, str) and 0 < len(v) <= 200):
                problems.append(f"MODES entry {k!r} must be a lowercase name with a description of up to 200 characters.")
    if not (isinstance(meta.get("DRAWS"), str) and 10 <= len(meta["DRAWS"]) <= 400):
        problems.append("DRAWS must be one English sentence (10-400 chars) saying exactly what the drawing shows.")
    draw = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "draw"), None)
    if draw is None:
        problems.append("The file must define draw(dr, mode, t, event).")
    elif len(draw.args.args) != 4:
        problems.append("draw must take exactly 4 arguments: draw(dr, mode, t, event).")
    return meta, list(dict.fromkeys(problems))


# ------------------------------------------------------------------ registry (shared files with the Control Center)

def root(studio=None):
    return Path(studio or STUDIO) / "drawings"


def _read(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p, data):
    p = Path(p)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def all_meta(studio=None):
    out = []
    r = root(studio)
    if r.is_dir():
        for d in sorted(r.iterdir()):
            m = _read(d / "meta.json")
            if isinstance(m, dict) and m.get("id") == d.name:
                out.append(m)
    return out


def catalog_line(fam, meta):
    modes = " | ".join(f"\"{k}\" ({v})" for k, v in meta["MODES"].items())
    return (f"- {fam}: {fam.upper()} family (owner drawing: {meta['DRAWS']}) {{mode: {modes}, event_line: int "
            "(line of this chapter where the key moment happens)}. One drawing may hold several mechanisms: use ONLY "
            "the modes that show THIS topic's mechanism, a DIFFERENT mode in each chapter in story order (hook -> "
            "inside -> how -> trick -> safe); repeat a mode only when this topic has no other mode left. "
            "Open with \"hook\" if it is this topic's mechanism, otherwise open with this topic's own mode: in the "
            "first chapter its key moment fires at 0.5 s.\n")


def pending(studio=None):
    """True when a pasted version still needs its preview (the worker wakes early for it)."""
    for m in all_meta(studio):
        if m.get("owner_state") == "deleted":
            continue
        r = _read(root(studio) / m["id"] / "result.json", {}) or {}
        if int(r.get("version") or -1) != int(m.get("version") or 0) or (
                r.get("state") == "rendering" and float(r.get("at") or 0) < STARTED):
            return True
    return False


def last_approval(studio=None):
    """Unix time of the newest drawing approval (a new drawing gives the topics waiting for it a fresh chance)."""
    return max([float(m.get("approved_at") or 0) for m in all_meta(studio)] or [0.0])


def active(studio=None):
    """Approved owner drawings: [{family, title_tr, keywords, modes, draws, path, catalog}]. Never imports code."""
    out, seen = [], set()
    for m in all_meta(studio):
        if m.get("owner_state") != "approved" or not m.get("approved_version"):
            continue
        p = root(studio) / m["id"] / f"v{m['approved_version']}.py"
        try:
            meta, problems = check_source(p.read_text(encoding="utf-8"))
        except OSError:
            continue
        if problems or meta["FAMILY"] in seen:
            continue
        seen.add(meta["FAMILY"])
        out.append({"id": m["id"], "family": meta["FAMILY"], "title_tr": meta["TITLE_TR"],
                    "keywords": [k.lower() for k in meta["KEYWORDS"]], "modes": dict(meta["MODES"]),
                    "draws": meta["DRAWS"], "path": str(p), "catalog": catalog_line(meta["FAMILY"], meta)})
    return out


def own_opening(sb):
    """An owner drawing holds several topics but only one shared "hook" scene (e.g. the saw for every safety video).
    A video must open on ITS OWN mechanism, so every "hook" chapter takes the topic's main mode. The model is told
    this in the catalog line, but it does not always listen; this makes it certain. Returns True if sb changed."""
    beats = [c.get("beat") for c in sb.get("chapters", []) if isinstance(c.get("beat"), dict)]
    own = [b.get("mode") for b in beats if b.get("mode") and b.get("mode") != "hook"]
    if not own:
        return False
    main = max(dict.fromkeys(own), key=own.count)  # most used; ties go to the earliest
    changed = False
    for b in beats:
        if b.get("mode") == "hook":
            b["mode"] = main
            changed = True
    return changed


def files_for(family, studio=None):
    """Code files the beats engine needs for this storyboard family ([] for built-in families)."""
    return [(a["family"], a["path"]) for a in active(studio) if a["family"] == family]


# ------------------------------------------------------------------ beats-engine side (runs inside the sandbox)

def load_into(beats, seg, directory):
    """Import every checked drawing in `directory` and register it as a beat. Called by beats.py in the sandbox."""
    import importlib.util
    for n in sorted(os.listdir(directory)):
        if not n.endswith(".py"):
            continue
        src = open(os.path.join(directory, n), encoding="utf-8").read()
        meta, problems = check_source(src)
        if problems:
            raise SystemExit("drawing rejected: " + "; ".join(problems))
        spec = importlib.util.spec_from_file_location(f"owner_drawing_{meta['FAMILY']}", os.path.join(directory, n))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        beats[meta["FAMILY"]] = _beat(mod, seg)


SHOTS = ("wide", "close", "slow", "pan")
SLOW = 0.55  # "slow" shot: the drawing's clock runs at 55% around the key moment


def vary_shots(sb):
    """An owner drawing has ONE scene per topic, so a video used to show the same picture, framed the same way, in
    3-5 chapters. Every repeat of a scene now gets the next shot (wide -> close-up on the moving part -> slow motion
    -> panning detail), so no two chapters look alike. Returns True if sb changed."""
    seen, changed = {}, False
    for ch in sb.get("chapters", []):
        b = ch.get("beat")
        if not isinstance(b, dict) or not b.get("mode"):
            continue
        k = (b.get("type"), b["mode"])
        shot = SHOTS[seen.get(k, 0) % len(SHOTS)]
        seen[k] = seen.get(k, 0) + 1
        if b.get("shot") != shot:
            b["shot"], changed = shot, True
    cl = (sb.get("closer") or {}).get("beat")
    if isinstance(cl, dict) and cl.get("mode") and cl.get("shot") != "wide":
        cl["shot"], changed = "wide", True
    return changed


_FOCUS = {}


def _focus(mod, dr, mode, ev):
    """Where the drawing moves around its key moment, in 1080x1920 units: (cx, cy, zoom). Found by diffing three
    frames drawn off-screen, so it works for any owner drawing without knowing its layout."""
    out = (540, 960, 1.45)
    if dr.img.size[0] < 200:  # beats.py probes event times on an 8x8 image: nothing to measure there
        return out
    key = (id(mod), mode, round(ev, 2))
    if key in _FOCUS:
        return _FOCUS[key]
    try:
        from PIL import Image, ImageChops
        size = dr.img.size
        ss = size[0] / 1080.0
        frames = []
        for t in (max(0.0, ev - 0.4), ev + 0.5, ev + 1.4):
            img = Image.new("RGB", size)
            mod.draw(dr.__class__(img), mode, t, ev)
            frames.append(img.convert("L"))
        box = None
        for a, b in zip(frames, frames[1:]):
            bb = ImageChops.difference(a, b).point(lambda v: 255 if v > 40 else 0).getbbox()
            if bb:
                box = bb if box is None else (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]),
                                              max(box[3], bb[3]))
        if box:
            x0, y0, x1, y1 = (v / ss for v in box)
            bw, bh = max(x1 - x0, 60), max(y1 - y0, 60)
            z = max(1.3, min(1.9, 0.75 * min(1080 / bw, 1920 / bh)))
            out = ((x0 + x1) / 2, (y0 + y1) / 2, z)
    except Exception:  # a drawing that cannot be measured keeps the centre close-up
        pass
    _FOCUS[key] = out
    return out


ZONE = (430, 1470)  # logical y of the drawing zone: below the chapter title, above the subtitles (bp.Story.overlay)
_MASKS = {}


def _zone_mask(w, h, feather):
    key = (w, h, feather)
    if key not in _MASKS:
        from PIL import Image
        col = Image.new("L", (1, h), 255)
        for y in range(feather):
            v = int(255 * y / feather)
            col.putpixel((0, y), v)
            col.putpixel((0, h - 1 - y), v)
        _MASKS[key] = col.resize((w, h))
    return _MASKS[key]


def _inset(dr, draw, z, fx, fy):
    """Draw the scene off-screen and paste a z-times close-up around (fx, fy) into the drawing zone only, so a
    close-up never runs under the title or the subtitles. Returns the drawing's own result dict."""
    from PIL import Image
    img = dr.img
    ss = img.size[0] / 1080.0
    tmp = img.copy()
    res = draw(dr.__class__(tmp))
    if img.size[0] < 200:  # event-time probe (8x8 image): only the result matters
        return res
    y0, y1 = ZONE
    zh = y1 - y0
    cw, ch = 1080 / z, zh / z
    cx = min(max(fx, cw / 2), 1080 - cw / 2)
    cy = min(max(fy, y0 + ch / 2), y1 - ch / 2)
    box = tuple(int(v * ss) for v in (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
    size = (img.size[0], int(zh * ss))
    img.paste(tmp.crop(box).resize(size, Image.BILINEAR), (0, int(y0 * ss)), _zone_mask(*size, int(36 * ss)))
    return res


def _beat(mod, seg):
    def fn(dr, lt, b, c):
        mode = b.get("mode", "hook")
        ev = c.ev(b)
        shot = b.get("shot", "wide")
        td = ev + (lt - ev) * SLOW if shot == "slow" else lt
        k = seg(lt, 0, c.dur)
        if shot in ("close", "slow", "pan"):
            fx, fy, z = _focus(mod, dr, mode, ev)
            if shot == "close":  # close-up on the moving part, slowly pushing in
                zz = z * (1.0 + 0.06 * k)
            elif shot == "slow":  # start wide, close in on the moment as it happens in slow motion
                kz = seg(lt, max(0.0, ev - 0.6), ev + 0.8)
                zz, fx, fy = 1.0 + (z - 1.0) * kz, 540 + (fx - 540) * kz, 950 + (fy - 950) * kz
            else:  # pan across the moving part at a medium zoom
                zz = max(1.3, z * 0.85)
                fx, fy = fx - 140 + 280 * k, fy + 50 - 100 * k
            res = _inset(dr, lambda d2: mod.draw(d2, mode, td, ev), zz, fx, fy) or {}
            cam = (1.0 + 0.02 * k, 540, 960)
        else:
            res = mod.draw(dr, mode, td, ev) or {}
            cam = res.get("cam") if isinstance(res, dict) else None
            if not (isinstance(cam, (tuple, list)) and len(cam) == 3):
                cam = (1.0 + 0.05 * k, 540, 960)  # slow push: never a static frame
        if not isinstance(res, dict):
            res = {}
        if shot == "slow":  # event times the drawing reports are on its own clock: put them back on the video's
            for key in ("impacts", "whoosh", "clicks"):
                if isinstance(res.get(key), list):
                    res[key] = [ev + (x - ev) / SLOW for x in res[key] if isinstance(x, (int, float))]
        res["cam"] = cam
        return res
    return fn


# ------------------------------------------------------------------ preview (worker side)

def preview_storyboard(meta):
    fam = meta["FAMILY"]
    modes = ["hook"] + [m for m in meta["MODES"] if m != "hook"]
    chapters = []
    for i, mode in enumerate(modes[:16]):
        chapters.append({"chip": "" if i == 0 else f"MODE {i + 1}/{len(modes)}", "title": mode.upper()[:22],
                         "accent": [mode.upper()[:22]],
                         "lines": [f"Preview: {mode.replace('_', ' ')}.", " ".join(meta["MODES"][mode].split()[:10])],
                         "beat": {"type": fam, "mode": mode, "event_line": 0}})
    return {"topic_label": fam.upper()[:18], "family": fam, "chapters": chapters,
            "closer": {"title": meta["TITLE_TR"].upper()[:22], "accent": [], "line": "End of the drawing preview.",
                       "beat": dict(chapters[-1]["beat"])}}


def render_preview(did, studio=None, timeout=900):
    """Render a short silent preview of the current version (one chapter per mode) in the sandbox."""
    d = root(studio) / did
    m = _read(d / "meta.json", {}) or {}
    v = int(m.get("version") or 0)
    res = {"version": v, "at": time.time()}
    try:
        src = (d / f"v{v}.py").read_text(encoding="utf-8")
    except OSError:
        _write(d / "result.json", {**res, "state": "fix_needed", "message": "code file missing"})
        return False
    meta, problems = check_source(src)
    if problems:
        _write(d / "result.json", {**res, "state": "fix_needed", "message": " ".join(problems[:8])})
        return False
    _write(d / "result.json", {**res, "state": "rendering", "message": ""})
    sys.path.insert(0, STUDIO_CODE)
    import timeline, sandbox
    sb = preview_storyboard(meta)
    nlines = sum(len(c["lines"]) for c in sb["chapters"]) + 1
    tl = timeline.build(sb, [2.0] * (nlines - 1) + [1.5])
    job = d / f"work_v{v}"
    shutil.rmtree(job, ignore_errors=True)
    job.mkdir()
    (job / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
    (job / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    code = job / "code.py"
    code.write_text(src, encoding="utf-8")
    ok, log = sandbox.run_beats(str(job), str(job / "storyboard.json"), str(job / "timeline.json"),
                                [(meta["FAMILY"], str(code))], timeout=timeout)
    if ok and (job / "video_sfx.mp4").is_file():
        shutil.move(str(job / "video_sfx.mp4"), str(d / f"preview_v{v}.mp4"))
        _write(d / "result.json", {**res, "state": "preview_ready", "message": "", "seconds": tl["duration"]})
    else:
        tail = "\n".join(l for l in (log or "").splitlines() if l.strip())[-1500:]
        _write(d / "result.json", {**res, "state": "fix_needed", "message": "The drawing crashed while rendering.",
                                   "log": tail})
    shutil.rmtree(job, ignore_errors=True)
    return ok


def process_pending(studio=None, on_start=None):
    """Worker hook: render previews for new pasted versions (free, no API). Returns how many were rendered."""
    n = 0
    for m in all_meta(studio):
        if m.get("owner_state") == "deleted":
            continue
        r = _read(root(studio) / m["id"] / "result.json", {}) or {}
        if int(r.get("version") or -1) != int(m.get("version") or 0) or (
                r.get("state") == "rendering" and float(r.get("at") or 0) < STARTED):
            if on_start:
                on_start(m.get("family") or m["id"])
            render_preview(m["id"], studio)
            n += 1
    return n
