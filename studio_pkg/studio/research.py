"""Weekly research: find outlier Shorts in our niche (read-only YouTube Data API) and ask Claude for topics.

    python research.py --count 10
Env: YOUTUBE_API_KEY (read-only key, no OAuth needed), BW_STUDIO_DIR (default /opt/builtwhys/storage/studio)
Writes: outliers.json, appends new topics to topics_queue.json
Quota: ~ (queries x 100) + 2 units; default 8 queries -> ~810 of the 10,000 daily units.
"""
import argparse, json, os, statistics, sys, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude_api as C  # noqa: E402

STUDIO = os.environ.get("BW_STUDIO_DIR", "/opt/builtwhys/storage/studio")
QUERIES = ["how it works shorts", "why is it designed this way", "engineering explained shorts",
           "what happens inside", "hidden engineering everyday objects", "how does a lock work",
           "mechanism animation explained", "why do cars have"]


def yt(path, **params):
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    return json.load(urllib.request.urlopen(url, timeout=20))


def outliers():
    vids = {}
    for q in QUERIES:
        r = yt("search", part="snippet", q=q, type="video", videoDuration="short", order="viewCount",
               maxResults=25, publishedAfter="2026-01-01T00:00:00Z", relevanceLanguage="en")
        for it in r.get("items", []):
            vids[it["id"]["videoId"]] = it["snippet"]
    ids = list(vids)
    stats, chans = {}, set()
    for i in range(0, len(ids), 50):
        r = yt("videos", part="statistics,snippet", id=",".join(ids[i:i + 50]))
        for it in r["items"]:
            stats[it["id"]] = it
            chans.add(it["snippet"]["channelId"])
    subs = {}
    cl = list(chans)
    for i in range(0, len(cl), 50):
        r = yt("channels", part="statistics", id=",".join(cl[i:i + 50]))
        for it in r["items"]:
            subs[it["id"]] = int(it["statistics"].get("subscriberCount", 0) or 0)
    rows = []
    for vid, it in stats.items():
        views = int(it["statistics"].get("viewCount", 0))
        s = max(1000, subs.get(it["snippet"]["channelId"], 0))
        rows.append({"id": vid, "title": it["snippet"]["title"], "channel": it["snippet"]["channelTitle"],
                     "views": views, "subs": s, "multiple": round(views / s, 2)})
    med = statistics.median([r["multiple"] for r in rows]) if rows else 1
    rows = [r for r in rows if r["multiple"] >= 3 * med]
    rows.sort(key=lambda r: -r["multiple"])
    return rows[:40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=10)
    a = ap.parse_args()
    os.makedirs(STUDIO, exist_ok=True)
    out = outliers() if os.environ.get("YOUTUBE_API_KEY") else []
    json.dump(out, open(os.path.join(STUDIO, "outliers.json"), "w"), indent=2)
    qpath = os.path.join(STUDIO, "topics_queue.json")
    queue = json.load(open(qpath)) if os.path.exists(qpath) else []
    hist_path = os.path.join(STUDIO, "performance.json")  # written by analytics adapter: [{topic, views_48h, avg_pct, ...}]
    history = json.load(open(hist_path)) if os.path.exists(hist_path) else []
    ask = (f"Outliers:\n{json.dumps(out[:40])}\n\nOur videos and 48h stats:\n{json.dumps(history[-60:])}\n\n"
           f"Already queued/published/rejected topics:\n{json.dumps([q['topic'] for q in queue])}\n\n"
           f"Give exactly {a.count} topics.")
    res = C.parse_json(C.call(C.prompt("topic_planner.md"), ask, job="research", step="topics"))
    for t in res["topics"]:
        t["state"] = "pending"
        queue.append(t)
    json.dump(queue, open(qpath, "w"), indent=2)
    print(json.dumps({"outliers": len(out), "added": len(res["topics"])}))


if __name__ == "__main__":
    main()
