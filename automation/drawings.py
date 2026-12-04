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
    if not (isinstance(modes, dict) and 2 <= len(modes) <= 7):
        problems.append("MODES must be a dict with 2-7 entries: {\"hook\": \"...\", \"other_mode\": \"...\"}.")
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
    return {"cam": (1.05 + 0.05 * seg(t, 0, 6), 540, 940), "impacts": [event] if mode in ("hook", "melt") else []}
'''

PROMPT_HEAD = """You are writing ONE Python file: a new animated drawing for BuiltWhys, an English YouTube Shorts channel.
Videos are vertical 1080x1920, dark navy "technical blueprint" style; the engine draws the background, titles and
subtitles. Your file only draws the mechanism, frame by frame.

TOPIC(S) THIS DRAWING MUST SHOW:
{topics}

WHAT THE FILE MUST CONTAIN (exact names):
- FAMILY = "short_lowercase_name"          e.g. "airbag" (letters, digits, _; not: elevator, engine, seatbelt, gears ...)
- TITLE_TR = "Turkish name"                e.g. "Hava yastığı"
- KEYWORDS = ["words", "found in topic titles"]   1-20 English words/phrases, lowercase
- DRAWS = "One sentence: exactly what the drawing shows."
- MODES = {{"hook": "...", "mode2": "...", ...}}   2-7 modes; "hook" is the dramatic first 2 seconds (the key moment
  at 0.5 s: something snaps, fires, crashes, bursts). Each other mode = one step of the explanation.
- def draw(dr, mode, t, event): draws one frame.
    mode  = one of MODES;  t = seconds since this part started (0..~8);  event = second of the key moment
            (0.5 in hook). Everything must MOVE continuously with t (never a still picture) and the key change
            must happen at `event`.
    return {{"cam": (zoom 1.0-1.5, center_x, center_y), "impacts": [seconds of crashes/snaps, red flash + shake],
             "clicks": [seconds of small click sounds]}}   (all keys optional)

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
- Plan first (in your head): for each topic, what is the ONE hidden part, and what must the viewer SEE happen to it?
  Then design the modes as a story: hook (the danger or mystery, already moving at t=0, the key moment at 0.5 s) ->
  what is inside (cut-away reveal) -> the trick working step by step -> the outcome (danger avoided, GOOD green).
- If several topics are listed, make ONE scene per topic and name each topic's modes with its own prefix
  (e.g. "lid_hook", "lid_flow"); each topic must still have its own dramatic hook-style mode, and MODES must also
  contain "hook" (use the first topic's hook).
- Recognisable shapes: draw the real object's silhouette in true proportions first (a cup looks like a cup), then
  cut it open. Use 3-4 tones per part (shade_rect top/bottom colours, soft_shadow) so it looks solid, not flat.
- Motion everywhere: liquids flow as moving dots, springs compress, parts slide with ease(), small idle vibration;
  the camera ("cam") slowly zooms toward the part that matters in each mode.
- At most 2 labels on screen at a time, each 1-2 UPPERCASE words, placed next to the part with a short dim_label or
  line. Never cover the moving part. Numbers only if certain (e.g. "68°C" only if you are sure it is standard).
- The key moment must be unmistakable: a red flash/impact for danger, a yellow glow for the saving part, then green.
- Avoid: tiny details under 20 px, more than ~12 moving parts, text-heavy screens, people, faces, logos.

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
