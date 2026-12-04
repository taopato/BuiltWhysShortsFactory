"""Control Center side of "Çizim ekle": the owner gets a new visual family drawn by ChatGPT/Claude for free and
pastes it here. Flow (plain Turkish in the panel):
  1. pick a topic that waits for a drawing -> copy the prompt
  2. paste it into ChatGPT/Claude -> copy the answer (one Python file)
  3. paste it back -> checked here at once (static rules), then the studio worker renders a short preview
     in its sandbox (studio_pkg/studio/v2/custom_families.py)
  4. owner watches the preview: "Güzel, kullan" (topics that wait for it go into production) or "Düzelt"
     (a fix prompt with the error or the owner's note, to paste into the same AI chat)
Files: <studio>/drawings/<id>/{meta.json, v<N>.py, result.json, preview_v<N>.mp4}. This module writes meta.json and
code; the worker writes result.json and the preview. Pasted code is never executed in this process.
"""
from __future__ import annotations

import ast
import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

# ---- static rules: identical copy of studio_pkg/studio/v2/custom_families.py (test_drawings compares both) ----
# BEGIN CHECKER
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
# END CHECKER

STATE_TR = {
    "checking": ("⏳", "Kontrol ediliyor. Birkaç dakika içinde önizleme videosu burada çıkacak."),
    "rendering": ("🎬", "Önizleme videosu çiziliyor (birkaç dakika)."),
    "preview_ready": ("👀", "Önizleme hazır. İzle ve karar ver."),
    "fix_needed": ("🛠", "Düzeltilmesi gerekiyor. Aşağıdaki düzeltme istemini aynı sohbete yapıştır."),
    "active": ("✅", "Kullanılıyor. Bu çizimi bekleyen konuların videoları üretilecek."),
    "off": ("⏸", "Kapalı. Videolarda kullanılmıyor."),
}

EXAMPLE = '''"""Electrical fuse: a thin wire melts and cuts the current before the cable overheats."""
import math
from bp import ACC, BAD, DIM, LINE, WATER, ease, lerp, mix, seg, shade_rect, soft_shadow

FAMILY = "fuse"
TITLE_TR = "Sigorta"
KEYWORDS = ["fuse", "circuit breaker", "short circuit", "overload"]
DRAWS = "A glass cartridge fuse in a circuit: current dots flow, the thin wire glows and melts, the circuit opens."
MODES = {
    "hook": "HOOK ONLY: current surges, the wire flashes white and snaps at 0.5 s",
    "flow": "normal current: calm blue dots flow through the wire",
    "heat": "too much current: the wire glows from orange to white starting at event",
    "melt": "the wire melts in the middle at event, the dots stop: circuit open",
}


def wire(dr, x0, x1, y, glow, gap):
    col = mix(LINE, (255, 240, 200), glow)
    mid = (x0 + x1) / 2
    if gap <= 0:
        dr.line([(x0, y), (x1, y)], col, 6 + int(6 * glow))
    else:
        dr.line([(x0, y), (mid - 60 * gap, y)], col, 6)
        dr.line([(mid + 60 * gap, y), (x1, y)], col, 6)
        dr.ellipse(mid - 60 * gap, y, 10, fill=BAD)


def draw(dr, mode, t, event):
    y = 930
    soft_shadow(dr, 250, 840, 830, 1020)
    shade_rect(dr, 250, 840, 830, 1020, (40, 60, 90), (20, 30, 50), outline=LINE, width=4, r=40)
    dr.rect(200, 860, 270, 1000, fill=(150, 160, 175), r=10)
    dr.rect(810, 860, 880, 1000, fill=(150, 160, 175), r=10)
    k = ease(seg(t, event, event + 1.2))
    glow = {"hook": k, "flow": 0.0, "heat": k, "melt": 1.0 - 0.6 * k}.get(mode, 0.0)
    gap = {"hook": seg(t, event, event + 0.2), "melt": k}.get(mode, 0.0)
    wire(dr, 270, 810, y, glow, gap)
    if gap < 0.5:
        speed = 2.0 if mode in ("hook", "heat") else 0.6
        for i in range(10):
            f = (t * speed + i / 10) % 1
            dr.ellipse(lerp(120, 960, f), y, 9, fill=mix(WATER, ACC, glow))
    dr.text(540, 1120, "OPEN" if gap >= 0.5 else "THIN WIRE", 40, BAD if gap >= 0.5 else DIM)
    zoom, cx = {"hook": (1.4, 540), "flow": (1.0, 540), "heat": (1.25, 540), "melt": (1.5, 540)}.get(mode, (1.1, 540))
    return {"cam": (zoom + 0.06 * seg(t, 0, 9), cx, 930), "impacts": [event] if mode in ("hook", "melt") else []}
'''

PROMPT_HEAD = """You are a senior motion designer AND a mechanical engineer. You are writing ONE Python file: a new
animated drawing for BuiltWhys, an English YouTube Shorts channel. Videos are vertical 1080x1920, dark navy
"technical blueprint" style; the engine draws the background, titles and subtitles. Your file only draws the
mechanism, frame by frame. Take your time: plan fully before you write code. Quality matters more than length.

TOPIC(S) THIS DRAWING MUST SHOW:
{topics}

HOW YOUR FILE IS USED (read this, it decides the design):
A video is 35-45 s long and has 5-6 chapters of 5-9 s. EVERY chapter shows ONE of your modes, chosen by a script
writer who reads your MODES descriptions. If a topic has only one or two modes, the same picture is repeated in
every chapter and viewers swipe away. So EACH TOPIC NEEDS ITS OWN 4-5 MODES THAT LOOK CLEARLY DIFFERENT IN A
SCREENSHOT, telling the story in order:
  1. <prefix>_hook    the danger or mystery, already moving at t=0, the key moment at `event` (0.5 s): something
                      snaps, fires, bursts, slams, sparks. The most dramatic image of the whole video.
  2. <prefix>_inside  the cut-away reveal: the outer shell opens / becomes transparent and the hidden part appears.
  3. <prefix>_how     close-up of the hidden part doing its job, step by step (camera zoomed in on it).
  4. <prefix>_trick   the clever detail / the surprising "aha" (a second angle, a different moment, or a
                      comparison: without it -> danger in red, with it -> safe in green).
  5. <prefix>_safe    (optional) the outcome: danger avoided, everything settles, GOOD green.
Different means: a different moment of the mechanism, a different camera (zoom/centre), different parts
highlighted, a different colour state. Two modes that would look the same in a screenshot are a failure.
Also add "hook" = the first topic's hook (the engine requires that exact name; it may draw the same as
<prefix>_hook).

WHAT THE FILE MUST CONTAIN (exact names):
- FAMILY = "short_lowercase_name"          e.g. "airbag" (letters, digits, _; not: elevator, engine, seatbelt, gears ...)
- TITLE_TR = "Turkish name"                e.g. "Hava yastığı"
- KEYWORDS = ["words", "found in topic titles"]   1-20 English words/phrases, lowercase, taken from the topics
- DRAWS = "One sentence: exactly what the drawing shows."
- MODES = {{"hook": "...", "lid_hook": "...", "lid_inside": "...", ...}}   up to 30 entries; names lowercase,
  max 15 characters; each description (max 200 chars) says WHAT IS SEEN and WHAT HAPPENS AT `event`, so the
  script writer can match it to a sentence ("the spring compresses and the valve lifts at event; steam escapes").
- def draw(dr, mode, t, event): draws one frame.
    mode  = one of MODES;  t = seconds since this chapter started (0..~9);  event = second of the key moment
            (0.5 in hooks, 1-4 s elsewhere). Everything must MOVE continuously with t (never a still picture),
            the key change must happen exactly at `event`, and the motion must keep going until t = 9
            (follow-through, settling, flow): never freeze after the event.
    return {{"cam": (zoom 1.0-1.6, center_x, center_y), "impacts": [seconds of crashes/snaps, red flash + shake],
             "clicks": [seconds of small click sounds]}}   (all keys optional; vary cam per mode)

DRAWING API (coordinates are always 1080x1920 logical pixels; colours are (r, g, b) tuples):
- dr.line([(x, y), (x, y), ...], colour, width)
- dr.rect(x0, y0, x1, y1, fill=None, outline=None, width=0, r=corner_radius)
- dr.ellipse(cx, cy, rx, ry=None, fill=None, outline=None, width=0)
- dr.poly([(x, y), ...], fill=None, outline=None, width=0)
- dr.arc(cx, cy, r, start_deg, end_deg, colour, width)
- dr.text(x, y, "TEXT", size, colour)        centred at x, y; size >= 34; SHORT UPPERCASE labels only
- dr.dashed(x0, x1, y, colour, width=3)
- from bp import (only these): lerp(a, b, k), mix(colour1, colour2, k), seg(t, a, b) -> 0..1, ease(k), ease_out(k),
  clamp01(x), shade_rect(dr, x0, y0, x1, y1, top_colour, bottom_colour, outline=None, width=0, r=0),
  soft_shadow(dr, x0, y0, x1, y1), gline, gcircle, grect, hatch, dim_label,
  colours NAVY, LINE (light lines), DIM, FAINT, ACC (yellow accent), BAD (red), GOOD (green), WATER (blue), BGC, W, H
- you may also import math, random, colorsys. NOTHING ELSE: no os, no files, no numpy, no print, no getattr,
  no names starting with _ . A checker rejects the file otherwise.

LAYOUT: keep the drawing inside x 60..1020, y 420..1440 (titles are above, subtitles below). Make it big and clear:
cut-away views, thick outlines, depth with shade_rect/soft_shadow, glowing yellow (ACC) for the moving part,
red (BAD) for danger. A viewer must understand it with the sound off.

QUALITY BAR (these videos compete with millions of Shorts; a weak drawing is scrolled past in 1 second):
- Plan first, in this order: (1) for each topic, the ONE hidden part and what the viewer must SEE happen to it;
  (2) the real engineering: how it actually works (as described on the topic's English Wikipedia article),
  with correct part names, directions of motion and order of events: never invent a mechanism;
  (3) the 4-5 modes per topic as a story (see above); (4) shared drawing helpers; (5) only then the code.
- Recognisable shapes: draw the real object's silhouette in true proportions first (a cup looks like a cup, a car
  hood looks like a car front), then cut it open. Use 3-4 tones per part (shade_rect top/bottom colours,
  soft_shadow) so it looks solid, not flat. Three depth layers: faint background structure, the main object,
  the bright moving part.
- Motion design: anticipation before the event (a small tremble, pressure building, a gauge rising), a fast
  decisive change at `event` (ease_out), then follow-through (bounce, settle, flow continues). Secondary motion
  everywhere: liquids/gas/current as moving dots, springs compress, sparks, steam puffs, a slight idle vibration.
- Camera: every mode sets its own "cam": hook/trick zoom 1.3-1.6 onto the part that matters; inside/safe wider
  (1.0-1.15); a slow push (zoom grows ~0.05-0.1 over the mode) so no frame is static.
- Colour language, always the same: LINE/DIM for structure, ACC yellow glow = the saving part in action, BAD red =
  danger (flash at impacts), GOOD green = safe outcome, WATER blue = liquids/air/current.
- Labels: at most 2 on screen at a time, each 1-2 UPPERCASE words, size 34-48, next to the part with a short
  dim_label or line, never covering the moving part. Numbers only if certain (e.g. "68°C" only if standard).
- The key moment must be unmistakable with the sound off: red flash/impact for danger, yellow glow for the
  saving part, then green.
- Avoid: tiny details under 20 px, more than ~12 moving parts at once, text-heavy screens, people, hands, faces,
  animals, logos, brand names.

FEAR AND EXCITEMENT ARE MANDATORY (this is why people watch to the end):
- Every hook mode shows the danger about to hurt someone's world: pressure needle in the red, a crack racing,
  sparks jumping, flames licking, a car about to hit, a blade about to touch. Danger red, fast, close, loud
  (impacts). The viewer must feel "this is going to go wrong" in the first second.
- Build suspense inside modes: the threat grows (needle climbs, crack spreads, gap shrinks) before `event`.
- The trick mode shows the WITHOUT-IT disaster first (red: it bursts / burns / crushes) and then the WITH-IT rescue
  (yellow glow, then green). Relief only comes at the end.
- Never gore, blood, injured bodies or people: the fear comes from the machine and the near miss.

FINAL SELF-CHECK before you reply (fix anything that fails):
- Every hook is scary in the first second; the trick mode shows the disaster that is avoided.
- Every topic has 4-5 modes and no two modes look alike in a screenshot; "hook" exists.
- At t = 0 of every mode something is already moving; at t = 9 it is still moving.
- The key change happens exactly at `event`; the mechanism is physically right.
- Everything stays inside x 60..1020, y 420..1440; labels are short and readable.
- Only the allowed imports and names are used; draw() never raises for any mode, t in 0..12, event in 0.5..5.

Here is a complete, working example of the format (a different topic; do not copy its drawing):
```python
{example}```

Reply with the complete file in ONE ```python code block and nothing else."""

FIX_HEAD = """The drawing file you wrote for BuiltWhys needs a fix.
{problem}
Keep the same FAMILY name and the same rules as before (allowed imports: math, random, colorsys and the listed bp
names; draw(dr, mode, t, event); MODES with "hook"). Reply with the complete corrected file in ONE ```python code block."""


def _owner_topics():
    try:
        from automation import owner_topics
    except ImportError:
        import owner_topics  # type: ignore[no-redef]
    return owner_topics


def _root(studio_dir: Path) -> Path:
    return studio_dir / "drawings"


def _read(p: Path, default: Any = None) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p: Path, data: Any) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def extract_code(text: str) -> str:
    """The AI answer as pasted: take the python code block if there is one, else the whole text."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", text or "", re.S)
    code = max(blocks, key=len) if blocks else (text or "")
    return code.strip("\n\r ").replace("\r\n", "\n") + "\n"


def prompt(topics: list[str]) -> str:
    lines = "\n".join(f"- {t}" for t in topics) or "- (any dramatic mechanism)"
    return PROMPT_HEAD.format(topics=lines, example=EXAMPLE)


def all_meta(studio_dir: Path) -> list[dict[str, Any]]:
    out = []
    r = _root(studio_dir)
    if r.is_dir():
        for d in sorted(r.iterdir()):
            m = _read(d / "meta.json")
            if isinstance(m, dict) and m.get("id") == d.name and m.get("owner_state") != "deleted":
                out.append(m)
    return out


def state_of(studio_dir: Path, m: dict[str, Any]) -> str:
    if m.get("owner_state") == "off":
        return "off"
    if m.get("fix_version") and m.get("fix_version") == m.get("version"):
        return "fix_needed"  # the owner asked for changes; an older approved version keeps working meanwhile
    if m.get("owner_state") == "approved" and m.get("approved_version") == m.get("version"):
        return "active"
    r = _read(_root(studio_dir) / m["id"] / "result.json", {}) or {}
    if int(r.get("version") or -1) == int(m.get("version") or 0):
        return r.get("state", "checking")
    return "checking"


def active_families(studio_dir: Path) -> dict[str, dict[str, Any]]:
    """family -> {title_tr, keywords, topic_ids} for approved drawings (read from the approved code, not executed)."""
    out: dict[str, dict[str, Any]] = {}
    for m in all_meta(studio_dir):
        if m.get("owner_state") != "approved" or not m.get("approved_version"):
            continue
        try:
            meta, problems = check_source((_root(studio_dir) / m["id"] / f"v{m['approved_version']}.py")
                                          .read_text(encoding="utf-8"))
        except OSError:
            continue
        if not problems and meta["FAMILY"] not in out:
            out[meta["FAMILY"]] = {"id": m["id"], "title_tr": meta["TITLE_TR"], "keywords": [k.lower() for k in meta["KEYWORDS"]],
                                   "topic_ids": list(m.get("topic_ids") or []), "draws": str(meta.get("DRAWS", ""))[:300]}
    return out


def add(studio_dir: Path, text: str, topic_ids: list[str] | None = None, drawing_id: str = "") -> dict[str, Any]:
    """Store a pasted answer. A static problem is reported at once (with a fix prompt); otherwise the worker
    renders the preview. drawing_id = paste a corrected version of an existing drawing."""
    code = extract_code(text)
    if len(code.strip()) < 40:
        return {"ok": False, "message": "Yapıştırılan metin çok kısa. Yapay zekânın cevabının tamamını kopyala."}
    meta, problems = check_source(code)
    if drawing_id:
        d = _root(studio_dir) / drawing_id
        m = _read(d / "meta.json")
        if not isinstance(m, dict):
            raise KeyError(drawing_id)
    else:
        drawing_id = uuid.uuid4().hex[:8]
        d = _root(studio_dir) / drawing_id
        m = {"id": drawing_id, "created": time.time(), "version": 0, "owner_state": "new", "approved_version": 0,
             "topic_ids": list(topic_ids or [])}
    m["version"] = int(m.get("version") or 0) + 1
    m["family"] = (meta or {}).get("FAMILY") if isinstance((meta or {}).get("FAMILY"), str) else m.get("family", "")
    m["title_tr"] = (meta or {}).get("TITLE_TR") if isinstance((meta or {}).get("TITLE_TR"), str) else m.get("title_tr", "")
    m["updated"] = time.time()
    m["owner_note"] = ""
    if topic_ids:
        m["topic_ids"] = sorted(set(m.get("topic_ids") or []) | set(topic_ids))
    m["fix_version"] = 0
    if m.get("owner_state") == "off" and not m.get("approved_version"):
        m["owner_state"] = "new"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"v{m['version']}.py").write_text(code, encoding="utf-8")
    other = active_families(studio_dir).get(m["family"] or "")
    if not problems and other and other["id"] != drawing_id:
        problems = [f"FAMILY \"{m['family']}\" is already used by another approved drawing; pick another name."]
    if problems:
        _write(d / "result.json", {"version": m["version"], "state": "fix_needed", "message": " ".join(problems[:8]),
                                   "at": time.time()})
    _write(d / "meta.json", m)
    return {"ok": True, "id": drawing_id, "problems": problems,
            "message": ("Kodda düzeltilecek yerler var. Aşağıdaki düzeltme istemini kopyalayıp aynı sohbete yapıştır."
                        if problems else "Alındı ✓ Birkaç dakika içinde önizleme videosu burada çıkacak.")}


def fix_prompt(studio_dir: Path, m: dict[str, Any]) -> str:
    r = _read(_root(studio_dir) / m["id"] / "result.json", {}) or {}
    parts = []
    if m.get("owner_note") and m.get("fix_version") == m.get("version"):
        parts.append("The owner watched the preview and asks: " + m["owner_note"])
    if not m.get("fix_version") and r.get("state") == "fix_needed" and int(r.get("version") or -1) == int(m.get("version") or 0):
        parts.append("Problem: " + (r.get("message") or ""))
        if r.get("log"):
            parts.append("Error output (last lines):\n" + r["log"][-1200:])
    return FIX_HEAD.format(problem="\n".join(parts) or "Make it clearer and more dramatic.")


def act(studio_dir: Path, did: str, action: str, note: str = "") -> dict[str, Any]:
    d = _root(studio_dir) / did
    m = _read(d / "meta.json")
    if not isinstance(m, dict):
        raise KeyError(did)
    state = state_of(studio_dir, m)
    if action == "approve":
        if state != "preview_ready":
            raise ValueError("Önce önizleme videosu hazır olmalı.")
        meta, problems = check_source((d / f"v{m['version']}.py").read_text(encoding="utf-8"))
        if problems:
            raise ValueError("Kodda sorun var: " + problems[0])
        other = active_families(studio_dir).get(meta["FAMILY"])
        if other and other["id"] != did:
            raise ValueError("Bu isimde başka bir çizim zaten kullanılıyor.")
        m.update(owner_state="approved", approved_version=m["version"], family=meta["FAMILY"], fix_version=0,
                 approved_at=time.time())
    elif action == "fix":
        m.update(fix_version=m["version"], owner_note=(note or "").strip()[:600])
    elif action == "off":
        m["owner_state"] = "off"
    elif action == "on":
        if not m.get("approved_version"):
            raise ValueError("Bu çizim hiç onaylanmadı.")
        m["owner_state"] = "approved"
        m["version"] = max(int(m["version"]), int(m["approved_version"]))
    elif action == "delete":
        m["owner_state"] = "deleted"
    else:
        raise ValueError(f"unknown action {action}")
    m["updated"] = time.time()
    _write(d / "meta.json", m)
    owner_topics = _owner_topics()  # topics waiting for this family move into production
    owner_topics.rescore(studio_dir)
    return {"ok": True, "state": state_of(studio_dir, m)}


def view(studio_dir: Path) -> dict[str, Any]:
    owner_topics = _owner_topics()
    topics = owner_topics.load(studio_dir).get("topics", [])
    waiting = [t for t in owner_topics.ordered(topics) if t.get("state") == "needs_family"]
    rows = []
    for m in sorted(all_meta(studio_dir), key=lambda x: -float(x.get("updated") or 0)):
        st = state_of(studio_dir, m)
        icon, text = STATE_TR.get(st, ("⏳", st))
        r = _read(_root(studio_dir) / m["id"] / "result.json", {}) or {}
        preview = (_root(studio_dir) / m["id"] / f"preview_v{m['version']}.mp4").is_file()
        uses = [t for t in topics if t.get("family") and t.get("family") == m.get("family")]
        rows.append({"id": m["id"], "family": m.get("family", ""), "title_tr": m.get("title_tr") or m.get("family") or "Yeni çizim",
                     "state": st, "icon": icon, "state_tr": text, "version": m["version"],
                     "preview": bool(preview and st in ("preview_ready", "active", "fix_needed", "off")),
                     "problem": r.get("message", "") if st == "fix_needed" else "",
                     "owner_note": m.get("owner_note", ""),
                     "fix_prompt": fix_prompt(studio_dir, m) if st == "fix_needed" else "",
                     "topics": [t.get("tr") or t["en"] for t in topics if t["id"] in (m.get("topic_ids") or [])][:5],
                     "uses": len(uses)})
    return {"waiting": [{"id": t["id"], "en": t["en"], "tr": t.get("tr", "")} for t in waiting],
            "drawings": rows, "busy": any(r["state"] in ("checking", "rendering") for r in rows)}


def preview_path(studio_dir: Path, did: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{8}", did or ""):
        return None
    m = _read(_root(studio_dir) / did / "meta.json")
    if not isinstance(m, dict):
        return None
    for v in (m.get("version"), m.get("approved_version")):
        p = _root(studio_dir) / did / f"preview_v{v}.mp4"
        if v and p.is_file():
            return p
    return None
