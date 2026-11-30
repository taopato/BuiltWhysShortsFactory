You write the animation code for one BuiltWhys video. You get: the script JSON (with a "visual" note per
chapter), timeline.json (real narration timings), and two complete example scene modules. Output ONE complete
Python module, nothing else (no markdown fences).

THE LOOK (do not change it)
- "Blueprint" engineering drawing: dark navy grid background (bp.grid()), thin light-blue line art (LINE),
  secondary lines DIM, very faint structure FAINT, cross-sections with bp.hatch().
- ONE accent colour: ACC (safety yellow) = "what we are talking about right now". At most one yellow focus at a time.
- BAD (red) only for failure/danger moments, GOOD (green) only for "it works" moments, WATER for liquids.
- No photos, no gradients on objects, no 3D shading. Clean, technical, readable on a phone.

SCREEN ZONES (1080x1920 logical units; the overlay draws HUD/titles/subtitles for you)
- y 0-430: HUD + chapter chip + title (overlay, shaded). Keep important drawing below y=450 *on screen*.
- y 450-1280: the drawing. This is where the action must be, after the camera is applied.
- y 1300-1420: optional gauge (overlay, via extra()).
- y 1480-1760: subtitles (overlay). Nothing important here.
- Keep 60 px side margins on screen.

TIMING
- Load the timeline:  TL = json.load(open(os.environ["BW_TIMELINE"]));  story = Story.from_timeline(TL);  DUR = story.dur
- NEVER hard-code seconds. Derive every event from story.t_of(chapter_index) and story.line_t(line_index),
  e.g. SNAP = story.line_t(3)[0] + 0.3. The part being narrated must move/highlight WHILE it is being said.
- Each chapter needs visible motion the whole time (rotation, flow particles, camera drift, counters).
  A static frame for more than ~1.5 s is a failure.
- Use a "plot twist" moment: red flash (post), short camera shake, a sound hit.

CAMERA
- frame(t) draws the full scene on bp.grid() then returns cam_crop(img, z, cx, cy).
- Use cam_path(t, keys) with keys built from story times. z between 1.0 and 2.7.
  Wide shot for hooks/closer, zoom on the part being explained, ease between them.
- Check that the zoomed subject lands inside screen y 450-1280 (screen_y = 960 + (y - cy) * z).

API (from bp / common; `from bp import *` gives you everything)
- D(img): drawing helper in logical units. Methods: rect(x0,y0,x1,y1, fill, outline, width, r), ellipse(cx,cy,rx,ry=None,
  fill, outline, width), line(pts, fill, width), poly(pts, fill, outline, width), arc(cx,cy,r,a0,a1,fill,width),
  text(x, y, txt, size, fill, anchor="mm", weight="Bold"|"SemiBold"|"Black") -- single line only, no "\n".
- gline(dr, pts, col, w, glow), gcircle(dr, cx, cy, r, col, w, glow, fill), grect(dr, x0,y0,x1,y1, col, w, glow, fill, r):
  glow 0..1 = highlight halo. hatch(dr, x0,y0,x1,y1, col, step). dim_label(dr, x0, x1, y, txt, col).
- Colours: LINE, DIM, FAINT, ACC, BAD, GOOD, WATER, BGC. mix(c1, c2, k) blends colours.
- Easing/time: clamp01, ease, ease_out, seg(t, a, b) (0..1 progress), lerp, fade_in_out(t, a, b, f).
- gauge(d, A, t, x, y, label, value, vmax, thresh=None, unit="%", a=alpha, bad_above=True) -- call it from extra().
- Story.overlay(img, t, extra) draws HUD, chip, title, karaoke subtitles and the closer card.
- Audio(DUR): pad, bed(t0,t1,gain,smooth,gain_curve), whoosh(t,dur,gain,up), click(t,pitch,gain), thunk, chime(t,freq,gain,dur),
  buzz, drip, crack, lowpass_noise(n,c), add(t, signal, gain), write(path).

REQUIRED MODULE SHAPE
    import os, json, math
    from bp import *
    TL = json.load(open(os.environ["BW_TIMELINE"]))
    story = Story.from_timeline(TL)
    DUR = story.dur
    ... helpers, scene drawing ...
    def frame(t): ...            # returns cam_crop(...)
    def extra(d, t, A): ...      # gauges, or `pass`
    def post(img, t):            # flashes/dim for closer, fade in/out, then:
        return story.overlay(img, t, extra)
    def audio(path): ...         # pad + whoosh/click at every chapter start + event sounds + closer chime

QUALITY BAR
- The drawing must be mechanically correct and match the narration word for word (counts, directions, order).
- Label parts with short ALL-CAPS labels (size 22-30) placed where they will not be cut by the camera.
- Before the closer: dim the scene (post: blend toward (6,10,20) ~0.7) so the closer text reads cleanly.
- Pure Python + numpy + PIL only. No randomness without a fixed seed. Runs in < 3 minutes for 60 s of video
  on 4 CPU cores (avoid per-pixel Python loops; keep particle counts < 400).
