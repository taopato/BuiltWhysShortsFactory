"""Weekly demand research for the studio topic engine (read-only YouTube Data API, the channel's own OAuth token).

Runs as its own small service next to the Control Center because it needs the channel's Google OAuth token,
which the studio container (where model calls happen) must never hold. No model calls here.

For a set of niche queries it finds recent Shorts, reads their public statistics and the channel size, and writes
<studio>/research/latest.json with, per video: views, views per day since upload, and the "outlier multiple"
(views / subscribers: a video that beat its own channel by a lot is a strong topic signal, not just a big channel).

YouTube API Services policy: API data is refreshed weekly and anything older than 30 days is deleted (purge_old).
Quota: ~100 units per query + a few for statistics; 18 queries ~= 1,900 of the 10,000 daily units, once a week.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Broad niche queries + one or two per visual family we can draw (so demand for drawable topics is measured).
QUERIES = [
    "how it works shorts", "why is it designed this way shorts", "engineering explained shorts",
    "what happens if shorts engineering", "hidden engineering everyday objects", "mechanism animation explained",
    "how does it work inside", "why do they make it this way", "engineering facts shorts",
    "elevator safety how it works", "how locks work animation", "why airplane windows are round",
    "seatbelt how it works", "how a car works animation", "how does a toilet work", "why are manholes round",
    "how a zipper works", "pressure explained shorts",
    # owner 2026-12-04: stakes over trivia -- danger, "what happens if", safety systems people feel every day
    "what happens if engineering shorts", "car safety feature explained", "how airbags work slow motion",
    "why planes don't fall", "safety mechanism you never noticed", "what happens in a car crash slow motion",
]
RESEARCH_EVERY_DAYS = 7
KEEP_DAYS = 30


def access_token(env: dict[str, str]) -> str:
    data = urllib.parse.urlencode({
        "client_id": env["GOOGLE_CLIENT_ID"], "client_secret": env["GOOGLE_CLIENT_SECRET"],
        "refresh_token": env["GOOGLE_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=data, timeout=20) as r:
        return json.load(r)["access_token"]


def yt(token: str, path: str, **params: Any) -> dict[str, Any]:
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def score_rows(videos: dict[str, dict], subs: dict[str, int], now: datetime) -> list[dict[str, Any]]:
    rows = []
    for vid, it in videos.items():
        st, sn = it.get("statistics", {}), it.get("snippet", {})
        views = int(st.get("viewCount", 0) or 0)
        try:
            age_days = max(1.0, (now - datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 86400)
        except (KeyError, ValueError):
            age_days = 30.0
        s = max(1000, subs.get(sn.get("channelId", ""), 0))
        rows.append({
            "id": vid, "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
            "views": views, "likes": int(st.get("likeCount", 0) or 0), "age_days": round(age_days, 1),
            "views_per_day": round(views / age_days), "subs": s, "multiple": round(views / s, 2),
            "url": f"https://www.youtube.com/shorts/{vid}",
        })
    # demand signal: fast AND beat its own channel. log keeps one mega-hit from swamping everything.
    for r in rows:
        r["signal"] = round(math.log10(1 + r["views_per_day"]) * 0.6 + math.log10(1 + r["multiple"]) * 0.4, 3)
    rows.sort(key=lambda r: -r["signal"])
    return rows


def research(token: str, queries: list[str], now: datetime) -> dict[str, Any]:
    since = (now - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    videos: dict[str, dict] = {}
    by_query: dict[str, list[str]] = {}
    for q in queries:
        r = yt(token, "search", part="id", q=q, type="video", videoDuration="short", order="viewCount",
               maxResults=25, publishedAfter=since, relevanceLanguage="en", safeSearch="strict")
        ids = [it["id"]["videoId"] for it in r.get("items", []) if it.get("id", {}).get("videoId")]
        by_query[q] = ids
        for vid in ids:
            videos.setdefault(vid, {})
    ids = list(videos)
    for i in range(0, len(ids), 50):
        r = yt(token, "videos", part="statistics,snippet", id=",".join(ids[i:i + 50]))
        for it in r.get("items", []):
            videos[it["id"]] = it
    videos = {k: v for k, v in videos.items() if v}
    chans = sorted({v["snippet"]["channelId"] for v in videos.values()})
    subs: dict[str, int] = {}
    for i in range(0, len(chans), 50):
        r = yt(token, "channels", part="statistics", id=",".join(chans[i:i + 50]))
        for it in r.get("items", []):
            subs[it["id"]] = int(it.get("statistics", {}).get("subscriberCount", 0) or 0)
    rows = score_rows(videos, subs, now)
    return {"fetched_at": now.isoformat(timespec="seconds"), "queries": by_query, "videos": rows[:300],
            "policy": "YouTube API data; refreshed weekly, deleted after 30 days"}


def purge_old(research_dir: Path, now: datetime) -> int:
    n = 0
    for p in research_dir.glob("research-*.json"):
        if now - datetime.fromtimestamp(p.stat().st_mtime, timezone.utc) > timedelta(days=KEEP_DAYS):
            p.unlink()
            n += 1
    return n


def due(research_dir: Path, now: datetime) -> bool:
    latest = research_dir / "latest.json"
    if not latest.is_file():
        return True
    return now - datetime.fromtimestamp(latest.stat().st_mtime, timezone.utc) > timedelta(days=RESEARCH_EVERY_DAYS)


def run_once(studio_dir: Path, env: dict[str, str], force: bool = False) -> str:
    now = datetime.now(timezone.utc)
    rd = studio_dir / "research"
    rd.mkdir(parents=True, exist_ok=True)
    purged = purge_old(rd, now)
    if not force and not due(rd, now):
        return f"not due (purged {purged})"
    data = research(access_token(env), QUERIES, now)
    stamp = now.strftime("%Y%m%d")
    for name in (f"research-{stamp}.json", "latest.json"):
        tmp = rd / (name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(rd / name)
    return f"researched {len(data['videos'])} videos from {len(QUERIES)} queries (purged {purged})"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--studio-dir", default=os.environ.get("BW_STUDIO_DIR", "/MoneyPrinterTurbo/storage/studio"))
    a = ap.parse_args()
    while True:
        try:
            print(run_once(Path(a.studio_dir), dict(os.environ), a.force), flush=True)
        except Exception as exc:  # keep the service alive; next try in an hour
            print("research error:", type(exc).__name__, str(exc)[:200], file=sys.stderr, flush=True)
        if a.once:
            return 0
        a.force = False
        time.sleep(3600)


if __name__ == "__main__":
    sys.exit(main())
