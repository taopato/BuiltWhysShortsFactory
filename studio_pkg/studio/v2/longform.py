"""Long-form (16:9, 1920x1080) BuiltWhys videos built from finished Shorts. No paid API: Kokoro voice is local.

The owner picks Shorts and pastes an AI-written plan in the Control Center (automation/longform.py writes
<studio>/longform/<id>/plan.json). The worker builds the oldest queued plan:

  1. clean render of every Short's drawing (BW_CLEAN=1: no titles/subtitles; same timeline as the Short, so the
     Short's own final mix is reused as the sound) -> <job>/longform_clean.mp4 (cached by storyboard+timeline hash)
  2. local narration: intro, one bridge per segment ("Number three: ..."), outro
  3. parts, all 1920x1080 / 30 fps / AAC 48 kHz stereo:
       intro card -> [number card -> segment]... -> outro card
     a segment = the drawing big on the left (the Short's drawing zone), and on the right a panel with the segment
     number, the chapter title, karaoke subtitles and a progress bar
  4. concat, two-pass loudness -14 LUFS, thumbnail 1280x720, metadata with YouTube chapters + sources, QA
Writes status.json (state, step, done/total) all along, so the panel shows progress.

    python v2/longform.py build <id>          # one plan
    python v2/longform.py pending             # what the worker calls
"""
import hashlib, json, os, re, shutil, subprocess, sys, time, traceback
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

V2 = os.path.dirname(os.path.abspath(__file__))
STUDIO_CODE = os.path.dirname(V2)
sys.path.insert(0, STUDIO_CODE)
sys.path.insert(0, V2)
from bp import ACC, BAD, DIM, FAINT, GOOD, LINE, Story, clamp01, ease_out, font, mono, seg  # noqa: E402
from common import SR, Audio  # noqa: E402

STUDIO = Path(os.environ.get("BW_STUDIO_DIR", "/data/storage/studio"))
JOBS = Path(os.environ.get("BW_JOBS_DIR", str(STUDIO / "jobs")))
LONG = STUDIO / "longform"
KPY = os.environ.get("BW_KOKORO_PY", sys.executable)
LW, LH, FPS = 1920, 1080, 30
CROP_Y, CROP_H = 400, 1100           # the Short's drawing zone (between its title and its subtitles), full width
PIC_W = round(1080 * LH / CROP_H)    # 1060: the drawing scaled to the full height of the 16:9 frame
PIC_X = 30
PX0, PX1 = PIC_X + PIC_W + 60, LW - 70   # right panel
PW = PX1 - PX0
ENC = ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart"]
WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen twenty").split()
MIN_SEGMENTS, MAX_SEGMENTS = 6, 20


# ------------------------------------------------------------------ small helpers

def _read(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(p, data):
    p = Path(p)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _status(d, **kw):
    st = _read(d / "status.json", {}) or {}
    st.update(kw, updated=time.time())
    _write(d / "status.json", st)


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", **kw)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(str(cmd[0]))} failed: {(r.stderr or r.stdout)[-700:]}")
    return r


def _probe_duration(path):
    r = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(r.stdout.strip())


def _read_audio(path):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def _wrap(d, text, f, width):
    rows, cur = [], ""
    for w in str(text).split():
        nxt = (cur + " " + w).strip()
        if cur and d.textlength(nxt, font=f) > width:
            rows.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        rows.append(cur)
    return rows


def _fit(d, text, weight, size, width, max_rows, min_size=34):
    """Largest font size (down to min_size) at which text wraps into <= max_rows rows of `width` px."""
    while True:
        f = font(size, weight)
        rows = _wrap(d, text, f, width)
        fits = len(rows) <= max_rows and all(d.textlength(r, font=f) <= width for r in rows)  # one long word too
        if fits or size <= min_size:
            return f, rows, size
        size -= 4


_BG = None


def background():
    """1920x1080 blueprint grid, same palette as the Shorts."""
    global _BG
    if _BG is None:
        g = np.linspace(0, 1, LH)[:, None, None]
        top, bot = np.array((14, 24, 48)), np.array((6, 11, 24))
        arr = (top * (1 - g) + bot * g).repeat(LW, axis=1).astype(np.uint8)
        img = Image.fromarray(arr)
        d = ImageDraw.Draw(img)
        for x in range(0, LW + 1, 40):
            d.line([(x, 0), (x, LH)], fill=(32, 48, 82) if x % 200 == 0 else (22, 34, 60), width=2 if x % 200 == 0 else 1)
        for y in range(0, LH + 1, 40):
            d.line([(0, y), (LW, y)], fill=(32, 48, 82) if y % 200 == 0 else (22, 34, 60), width=2 if y % 200 == 0 else 1)
        _BG = img
    return _BG.copy()


def _hud(d, label):
    d.rectangle([70, 52, 92, 74], outline=ACC, width=3)
    d.line([(76, 68), (86, 58)], fill=ACC, width=3)
    d.text((108, 48), "BUILTWHYS", font=mono(26), fill=LINE)
    d.text((108 + d.textlength("BUILTWHYS ", font=mono(26)), 48), "/ " + label.upper()[:40], font=mono(26), fill=DIM)


def _accent_text(d, x, y, rows, f, accent, line_h, centre=None):
    for r, row in enumerate(rows):
        words = row.split(" ")
        tw = d.textlength(row, font=f)
        xx = (centre - tw / 2) if centre is not None else x
        for wi, w in enumerate(words):
            piece = w + (" " if wi < len(words) - 1 else "")
            col = ACC if w.strip("?.!,:'\"").upper() in accent else (240, 244, 252)
            d.text((xx + 3, y + r * line_h + 4), piece, font=f, fill=(0, 0, 0))
            d.text((xx, y + r * line_h), piece, font=f, fill=col)
            xx += d.textlength(piece, font=f)


# ------------------------------------------------------------------ step 1: clean renders

def _key(job):
    h = hashlib.sha1()
    for n in ("storyboard.json", "timeline.json"):
        h.update((job / n).read_bytes())
    return h.hexdigest()[:16]


def clean_render(job):
    """The Short's drawing without titles/subtitles, same timeline (so the Short's final mix fits it exactly)."""
    out, key = job / "longform_clean.mp4", _key(job)
    if out.is_file() and (_read(job / "longform_clean.json", {}) or {}).get("key") == key:
        return out
    import custom_families
    import sandbox
    sb = json.loads((job / "storyboard.json").read_text(encoding="utf-8"))
    sbp = job / "longform_storyboard.json"
    custom = custom_families.files_for(sb.get("family"))
    if custom:  # the long version gets the varied shots even if the Short was made before them
        custom_families.own_opening(sb)
        custom_families.vary_shots(sb)
    sbp.write_text(json.dumps(sb, indent=2), encoding="utf-8")
    if custom:
        ok, log = sandbox.run_beats(str(job), str(sbp), str(job / "timeline.json"), custom, timeout=3600,
                                    clean=True, out_name="longform_clean.mp4")
        if not ok:
            raise RuntimeError(f"clean render failed for {job.name}: {log[-500:]}")
    else:
        work = job / "longform_render"
        shutil.rmtree(work, ignore_errors=True)
        env = dict(os.environ, BW_CLEAN="1", BW_TIMELINE=str(job / "timeline.json"), BW_STORYBOARD=str(sbp))
        _run(["nice", "-n", "19", sys.executable, os.path.join(STUDIO_CODE, "run_scene.py"),
              os.path.join(V2, "beats.py"), "--out", str(work)], env=env, timeout=3600)
        shutil.move(str(work / "video_sfx.mp4"), str(out))
        shutil.rmtree(work, ignore_errors=True)
    _write(job / "longform_clean.json", {"key": key})
    return out


# ------------------------------------------------------------------ step 3: parts

class Pipe:
    """Raw RGB frames in, H.264 + the given audio out."""

    def __init__(self, out, audio, extra_audio=()):
        self.p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                   "-s", f"{LW}x{LH}", "-r", str(FPS), "-i", "-", "-i", str(audio), *extra_audio,
                                   "-map", "0:v", "-map", "1:a", *ENC, "-shortest", str(out)],
                                  stdin=subprocess.PIPE)

    def put(self, img):
        self.p.stdin.write(img.tobytes())

    def close(self):
        self.p.stdin.close()
        if self.p.wait() != 0:
            raise RuntimeError("ffmpeg could not encode a long-form part")


def _fade(img, t, dur, fin=0.25, fout=0.25):
    k = clamp01(t / fin) * clamp01((dur - t) / fout)
    return img if k >= 1 else Image.blend(Image.new("RGB", img.size), img, k)


def segment_part(job, idx, total, title, out):
    """The Short's drawing big on the left, a reading panel on the right, the Short's own sound."""
    tl = json.loads((job / "timeline.json").read_text(encoding="utf-8"))
    story = Story.from_timeline(tl)
    clean = clean_render(job)
    dur = _probe_duration(job / "final.mp4")
    rd = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(clean), "-vf",
                           f"crop=1080:{CROP_H}:0:{CROP_Y},scale={PIC_W}:{LH}:flags=lanczos",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    # final.mp4 carries the Short's voice + effects; fade its edges so segments never click
    audio = out.with_suffix(".wav")
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(job / "final.mp4"), "-vn", "-af",
          f"afade=t=in:d=0.08,afade=t=out:st={max(0.0, dur - 0.35):.2f}:d=0.35", "-ar", "48000", "-ac", "2",
          str(audio)])
    base = background()
    bd = ImageDraw.Draw(base)
    _hud(bd, story.topic)
    bd.line([(PX0 - 30, 110), (PX0 - 30, LH - 60)], fill=FAINT, width=2)
    num = f"{idx:02d}"
    bd.text((PX0, 110), num, font=font(150, "Black"), fill=ACC)
    bd.text((PX0 + bd.textlength(num, font=font(150, "Black")) + 18, 196), f"/ {total:02d}", font=mono(40), fill=DIM)
    tf, trows, _ = _fit(bd, title.upper(), "Black", 46, PW, 2, 32)
    for r, row in enumerate(trows):
        bd.text((PX0, 300 + r * (tf.size + 10)), row, font=tf, fill=LINE)
    edge = Image.new("L", (PIC_W, LH), 255)
    ed = ImageDraw.Draw(edge)
    for i in range(90):  # feather the drawing's left/right edges into the grid (zoomed shots end softly)
        v = int(255 * (i / 90) ** 1.5)
        ed.line([(i, 0), (i, LH)], fill=v)
        ed.line([(PIC_W - 1 - i, 0), (PIC_W - 1 - i, LH)], fill=v)
    fbytes = PIC_W * LH * 3
    pipe = Pipe(out, audio)
    n = int(round(dur * FPS))
    sub_f = font(50, "Bold")
    last = None
    for i in range(n):
        t = i / FPS
        raw = rd.stdout.read(fbytes)
        if len(raw) == fbytes:
            last = Image.frombuffer("RGB", (PIC_W, LH), raw, "raw", "RGB", 0, 1)
        img = base.copy()
        if last is not None:
            img.paste(last, (PIC_X, 0), edge)
        d = ImageDraw.Draw(img)
        # chapter chip + title (or the closer's big line)
        ci = story.chapter_at(t)
        in_closer = story.closer and t >= story.closer[0]
        if in_closer:
            c0, big, acc = story.closer
            a = clamp01((t - c0) / 0.4)
            f, rows, _ = _fit(d, big.replace("\n", " "), "Black", 70, PW, 3, 44)
            if a > 0.05:
                _accent_text(d, PX0, 440, rows, f, acc, f.size + 14)
        elif ci is not None:
            t0, chip, ctitle, acc = story.chapters[ci]
            rise = (1 - ease_out(seg(t, t0, t0 + 0.4))) * 20
            if chip:
                cf = mono(26)
                cw = d.textlength(chip, font=cf)
                d.rounded_rectangle([PX0, 430 + rise, PX0 + cw + 36, 474 + rise], radius=10, outline=ACC, width=2,
                                    fill=(10, 18, 36))
                d.text((PX0 + 18, 437 + rise), chip, font=cf, fill=ACC)
            f, rows, _ = _fit(d, ctitle, "Black", 76, PW, 2, 48)
            _accent_text(d, PX0, 496 + rise, rows, f, acc, f.size + 12)
        # karaoke subtitles: spoken words bright, the rest dim
        for s0, s1, txt in story.lines:
            if s0 <= t < s1 + 0.3:
                words = txt.split()
                lens = [len(w) + 2 for w in words]
                tot, accu, starts = sum(lens), 0, []
                for L in lens:
                    starts.append(s0 + (s1 - s0) * 0.92 * accu / tot)
                    accu += L
                rows = _wrap(d, txt, sub_f, PW)
                y, k = 720, 0
                for row in rows[:4]:
                    x = PX0
                    for w in row.split(" "):
                        col = (250, 250, 255) if t >= starts[min(k, len(starts) - 1)] else (96, 118, 160)
                        d.text((x + 2, y + 3), w, font=sub_f, fill=(0, 0, 0))
                        d.text((x, y), w, font=sub_f, fill=col)
                        x += d.textlength(w + " ", font=sub_f)
                        k += 1
                    y += 62
                break
        # progress through this segment
        d.rectangle([PX0, LH - 70, PX1, LH - 64], fill=FAINT)
        d.rectangle([PX0, LH - 70, PX0 + PW * clamp01(t / dur), LH - 64], fill=ACC)
        pipe.put(_fade(img, t, dur))
    rd.stdout.close()
    rd.wait()
    pipe.close()
    audio.unlink(missing_ok=True)
    return dur


def card_part(out, kind, voice_wav, number=0, total=0, title="", sub="", thumb=None):
    """intro / number / outro card: big type on the grid, local narration, whoosh + low drone (tension)."""
    vlen = len(_read_audio(voice_wav)) / SR if voice_wav else 0.0
    lead = 0.45
    dur = max({"intro": 4.5, "number": 2.6, "outro": 5.0}[kind], lead + vlen + 0.7)
    au = Audio(dur, seed=11 + number)
    au.pad(0, dur, freqs=(55, 82.4, 110, 116.5), gain=0.06)  # minor-second rub: unease under the number
    au.whoosh(0.02, 0.6, 0.3)
    if kind != "outro":
        au.thunk(lead - 0.05, 0.5)
    if voice_wav:
        v = _read_audio(voice_wav)
        au.add(lead, v / (np.max(np.abs(v)) + 1e-6) * 0.9, 1.0)
    wav = out.with_suffix(".wav")
    au.write(str(wav))
    pipe = Pipe(out, wav)
    for i in range(int(round(dur * FPS))):
        t = i / FPS
        img = background()
        d = ImageDraw.Draw(img)
        _hud(d, "hidden engineering")
        k = ease_out(seg(t, 0.05, 0.55))
        if kind == "number":
            nf = font(int(260 + 60 * (1 - k)), "Black")
            s = f"{number:02d}"
            d.text((LW / 2 - d.textlength(s, font=nf) / 2, 210 - 40 * (1 - k)), s, font=nf, fill=ACC)
            d.text((LW / 2 - d.textlength(f"OF {total:02d}", font=mono(34)) / 2, 520), f"OF {total:02d}",
                   font=mono(34), fill=DIM)
            f, rows, _ = _fit(d, title.upper(), "Black", 70, 1500, 2, 44)
            for r, row in enumerate(rows):
                a = clamp01((t - 0.3) / 0.4)
                col = tuple(int(c * a) for c in (240, 244, 252))
                d.text((LW / 2 - d.textlength(row, font=f) / 2, 610 + r * (f.size + 12)), row, font=f, fill=col)
            if sub:
                sf, srows, _ = _fit(d, sub, "Medium", 40, 1400, 2, 30)
                for r, row in enumerate(srows):
                    d.text((LW / 2 - d.textlength(row, font=sf) / 2, 820 + r * 52), row, font=sf,
                           fill=tuple(int(c * clamp01((t - 0.6) / 0.4)) for c in BAD))
        else:
            big = title.upper()
            f, rows, _ = _fit(d, big, "Black", 112, 1600, 3, 60)
            y0 = LH / 2 - len(rows) * (f.size + 16) / 2 - 40
            for r, row in enumerate(rows):
                a = clamp01((t - 0.15 * r) / 0.45)
                d.text((LW / 2 - d.textlength(row, font=f) / 2, y0 + r * (f.size + 16) + 30 * (1 - a)), row,
                       font=f, fill=tuple(int(c * a) for c in (ACC if r == len(rows) - 1 else (240, 244, 252))))
            if sub:
                sf, srows, _ = _fit(d, sub.upper(), "Bold", 40, 1500, 2, 30)
                for r, row in enumerate(srows):
                    d.text((LW / 2 - d.textlength(row, font=sf) / 2, y0 + len(rows) * (f.size + 16) + 50 + r * 52),
                           row, font=sf, fill=DIM)
        pipe.put(_fade(img, t, dur, 0.2, 0.25))
    pipe.close()
    wav.unlink(missing_ok=True)
    return dur


# ------------------------------------------------------------------ thumbnail, metadata, QA

def thumbnail(job, text, out):
    """1280x720: the scariest frame of the first segment (its hook moment) + 2-3 huge words."""
    clean = job / "longform_clean.mp4"
    still = out.with_name("thumb_src.png")
    _run(["ffmpeg", "-y", "-v", "error", "-ss", "0.9", "-i", str(clean), "-frames:v", "1", "-vf",
          f"crop=1080:{CROP_H}:0:{CROP_Y}", str(still)])
    pic = Image.open(still).convert("RGB")
    W, H = 1280, 720
    img = background().resize((W, H))
    ph = H
    pw = int(pic.width * ph / pic.height)
    pic = pic.resize((pw, ph), Image.LANCZOS)
    img.paste(pic, (-30, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([pw - 60, 0, W, H], fill=(8, 13, 28))
    d.line([(pw - 60, 0), (pw - 60, H)], fill=BAD, width=6)
    x0, wmax = pw - 20, W - (pw - 20) - 30
    f, rows, _ = _fit(d, text.upper(), "Black", 108, wmax, 4, 52)
    y = H / 2 - len(rows) * (f.size + 10) / 2
    for r, row in enumerate(rows):
        col = ACC if r == len(rows) - 1 else (250, 250, 255)
        d.text((x0 + 4, y + 5), row, font=f, fill=(0, 0, 0))
        d.text((x0, y), row, font=f, fill=col)
        y += f.size + 10
    d.rounded_rectangle([40, 36, 250, 92], radius=12, fill=BAD)
    d.text((58, 44), "DANGER", font=font(40, "Black"), fill=(255, 255, 255))
    img.save(out, quality=92)
    still.unlink(missing_ok=True)


def _ts(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def metadata(plan, chapters, segs):
    sources, tags = [], []
    for job in segs:
        sb = _read(job / "storyboard.json", {}) or {}
        for c in sb.get("claims", []):
            u = str(c.get("source", ""))
            if u.startswith("http") and u not in sources:
                sources.append(u)
        for t in (sb.get("metadata") or {}).get("tags", []):
            if t not in tags:
                tags.append(t)
    lines = [plan.get("description", "").strip(), "", "Chapters:"]
    lines += [f"{_ts(t)} {name}" for t, name in chapters]
    lines += ["", "Every mechanism is explained from public engineering sources:"] + [f"- {u}" for u in sources[:40]]
    lines += ["", "BuiltWhys - why everyday things are built the way they are. A Takosware project."]
    tags = (list(plan.get("tags") or []) + tags)[:30]
    return {"title": plan["title"][:100], "description": "\n".join(lines)[:4900], "tags": tags,
            "chapters": [{"t": t, "title": n} for t, n in chapters], "sources": sources}


def qa(out, segs, dur):
    issues = []
    r = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
              "-of", "csv=p=0", str(out)])
    if r.stdout.strip() != f"{LW},{LH}":
        issues.append(f"resolution {r.stdout.strip()}, expected {LW}x{LH}")
    if not (300 <= dur <= 1500):
        issues.append(f"duration {dur:.0f}s is outside 5-25 minutes")
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", meas)
    lufs = float(m[-1]) if m else None
    if lufs is None or not (-16.5 <= lufs <= -12.5):
        issues.append(f"loudness {lufs} LUFS, expected about -14")
    fams = [(_read(j / "storyboard.json", {}) or {}).get("chapters", [{}])[0].get("beat", {}) for j in segs]
    keys = [(b.get("type"), b.get("mode")) for b in fams]
    if len(set(keys)) < len(keys):
        issues.append("two segments open on the same scene")
    return {"pass": not issues, "issues": issues, "duration": round(dur, 1), "lufs": lufs, "segments": len(segs)}


# ------------------------------------------------------------------ build

def validate_plan(plan):
    probs = []
    segs = plan.get("segments") or []
    if not (MIN_SEGMENTS <= len(segs) <= MAX_SEGMENTS):
        probs.append(f"{len(segs)} segments; {MIN_SEGMENTS}-{MAX_SEGMENTS} needed")
    for s in segs:
        j = JOBS / str(s.get("job", ""))
        if not (j / "final.mp4").is_file() or not (j / "timeline.json").is_file():
            probs.append(f"Short not found or not finished: {s.get('job')}")
    if not str(plan.get("title", "")).strip():
        probs.append("title missing")
    return probs


def build(lid):
    d = LONG / lid
    plan = _read(d / "plan.json")
    if not plan:
        raise RuntimeError("plan.json missing")
    probs = validate_plan(plan)
    if probs:
        _status(d, state="failed", error="; ".join(probs))
        return
    segs = [JOBS / s["job"] for s in plan["segments"]]
    n = len(segs)
    total_steps = n * 2 + 4
    step = [0]

    def tick(label):
        step[0] += 1
        _status(d, state="building", step=label, done=step[0], total=total_steps)

    _status(d, state="building", step="starting", done=0, total=total_steps, error="", started=time.time())
    for i, job in enumerate(segs, 1):
        clean_render(job)
        tick(f"drawing {i}/{n} rendered")
    parts = d / "parts"
    shutil.rmtree(parts, ignore_errors=True)
    parts.mkdir(parents=True)
    # narration: intro, a bridge per segment, outro
    bridges = []
    for i, s in enumerate(plan["segments"], 1):
        b = str(s.get("bridge") or "").strip()
        bridges.append(f"Number {WORDS[i] if i < len(WORDS) else i}. {b}".strip())
    lines = [plan.get("intro") or f"{n} machines around you are one failure away from disaster."] + bridges + \
            [plan.get("outro") or "Which one scared you the most? Tell me in the comments."]
    (d / "voice_lines.json").write_text(json.dumps(lines), encoding="utf-8")
    vd = d / "voice"
    shutil.rmtree(vd, ignore_errors=True)
    _run([KPY, os.path.join(STUDIO_CODE, "tts_kokoro.py"), "--text-lines", str(d / "voice_lines.json"),
          "--out", str(vd)], timeout=1800)
    tick("narration recorded")
    order, chapters, t = [], [], 0.0
    p = parts / "000_intro.mp4"
    t += card_part(p, "intro", vd / "line_00.wav", title=plan["title"], sub=plan.get("intro_sub", ""))
    order.append(p)
    chapters.append((0, "Intro"))
    for i, (job, s) in enumerate(zip(segs, plan["segments"]), 1):
        title = s.get("title") or (_read(job / "metadata.json", {}) or {}).get("title") or job.name
        chapters.append((t, f"{i}. {title}"))
        p = parts / f"{i:03d}a_card.mp4"
        t += card_part(p, "number", vd / f"line_{i:02d}.wav", number=i, total=n, title=title,
                       sub=s.get("danger", ""))
        order.append(p)
        p = parts / f"{i:03d}b_segment.mp4"
        t += segment_part(job, i, n, title, p)
        order.append(p)
        tick(f"part {i}/{n} edited")
    p = parts / "999_outro.mp4"
    t += card_part(p, "outro", vd / f"line_{n + 1:02d}.wav", title=plan.get("outro_title") or "SUBSCRIBE FOR MORE",
                   sub="New hidden engineering every day")
    order.append(p)
    (parts / "list.txt").write_text("".join(f"file '{x.name}'\n" for x in order), encoding="utf-8")
    joined = d / "joined.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(parts / "list.txt"), "-c", "copy",
          str(joined)], cwd=str(parts))
    meas = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(joined), "-af",
                           "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                          capture_output=True, text=True).stderr
    m = json.loads(meas[meas.rfind("{"):meas.rfind("}") + 1])
    ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    final = d / "final.mp4"
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(joined), "-map", "0:v", "-map", "0:a", "-c:v", "copy", "-af", ln,
          "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)])
    joined.unlink(missing_ok=True)
    tick("sound mastered")
    thumbnail(segs[int(plan.get("thumb_index") or 0)] if segs else segs[0], plan.get("thumb_text") or plan["title"],
              d / "thumbnail.jpg")
    meta = metadata(plan, chapters, segs)
    _write(d / "metadata.json", meta)
    tick("thumbnail and description ready")
    dur = _probe_duration(final)
    res = qa(final, segs, dur)
    _write(d / "qa.json", res)
    shutil.rmtree(parts, ignore_errors=True)
    _status(d, state="ready" if res["pass"] else "qa_failed", step="done", done=total_steps, total=total_steps,
            duration=round(dur, 1), error="; ".join(res["issues"]))


def pending():
    if not LONG.is_dir():
        return []
    out = []
    for d in sorted(LONG.iterdir()):
        st = _read(d / "status.json", {}) or {}
        if st.get("state") == "queued" or (st.get("state") == "building" and time.time() - st.get("updated", 0) > 3 * 3600):
            out.append(d.name)
    return out


def process_pending(on_start=None):
    """Called by worker_v2 each round: builds at most one queued long video."""
    for lid in pending()[:1]:
        if on_start:
            on_start(lid)
        try:
            build(lid)
        except Exception as e:  # one broken plan must never stop the Shorts factory
            _status(LONG / lid, state="failed", error=str(e)[:600], trace=traceback.format_exc()[-2000:])


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "build":
        build(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "pending":
        process_pending(lambda lid: print("building", lid, flush=True))
    else:
        print(__doc__)
