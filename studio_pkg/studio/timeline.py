"""Build the video timeline from REAL narration durations (voice first, picture second).

    python timeline.py --script script.json --durations lines/durations.json --out timeline.json

script.json (from the script writer):
  {"topic_label": "ELEVATOR",
   "chapters": [{"chip": "", "title": "CABLE SNAPS?", "accent": ["SNAPS"], "lines": ["...", "..."]},
                {"chip": "PART 1 · ROPES", "title": "NOT JUST ONE", "accent": ["ONE"], "lines": [...]}, ...],
   "closer": {"title": "ROPES CARRY IT.\\nRAILS CATCH IT.", "accent": ["CARRY", "CATCH"], "line": "..."}}
Line order in durations.json = all chapter lines in order, then the closer line.
"""
import argparse, json

START = 0.3
GAP = 0.22          # between lines inside a chapter
CHAPTER_GAP = 0.45  # extra pause before a new chapter (lets the title land)
TAIL = 2.2          # after the closer line


def build(script, durs):
    t = START
    k = 0
    chapters, lines = [], []
    for ci, ch in enumerate(script["chapters"]):
        if ci > 0:
            t += CHAPTER_GAP
        chapters.append({"t0": round(t if ci else 0.0, 2), "chip": ch["chip"], "title": ch["title"],
                         "accent": ch["accent"]})
        for text in ch["lines"]:
            d = durs[k]
            lines.append({"start": round(t, 2), "end": round(t + d, 2), "text": text})
            t += d + GAP
            k += 1
    t += CHAPTER_GAP
    c = script["closer"]
    d = durs[k]
    closer = {"t0": round(t, 2), "title": c["title"], "accent": c["accent"]}
    lines.append({"start": round(t, 2), "end": round(t + d, 2), "text": c["line"]})
    dur = round(t + d + TAIL, 1)
    return {"topic_label": script["topic_label"], "duration": dur, "chapters": chapters, "lines": lines,
            "closer": closer}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--durations", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tl = build(json.load(open(a.script)), json.load(open(a.durations))["durations"])
    json.dump(tl, open(a.out, "w"), indent=2)
    print(json.dumps({"duration": tl["duration"], "lines": len(tl["lines"])}))


if __name__ == "__main__":
    main()
