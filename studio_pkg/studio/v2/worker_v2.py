"""Studio v2 worker: keeps a small stock of finished videos, cheaply, forever.

Every 10 minutes:
  - heartbeat with a reason (studio_heartbeat.json)
  - if < BW_READY_TARGET videos are waiting (ready_for_review/approved) and today < BW_DAILY_VIDEOS produced:
        take next topic -> pipeline_v2.py
  - if < 6 pending topics: planner (Haiku, ~$0.002) at most once a day
  - rejected_auto / failed topics are not retried; the reason stays in the job for the weekly report
  - budget stop -> wait (no partial spend)
Env: BW_READY_TARGET=4, BW_DAILY_VIDEOS=2, BW_STUDIO_DIR=/data/storage/studio
"""
import datetime, json, os, re, subprocess, sys, time

V2 = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, V2)
import llm  # noqa: E402
import prompts as P  # noqa: E402

STUDIO = os.environ.get("BW_STUDIO_DIR", "/data/storage/studio")
JOBS = os.environ.get("BW_JOBS_DIR", os.path.join(STUDIO, "jobs"))
QUEUE = os.path.join(STUDIO, "topics_v2.json")
HB = os.path.join(STUDIO, "studio_heartbeat.json")
TARGET = int(os.environ.get("BW_READY_TARGET", "4"))
DAILY = int(os.environ.get("BW_DAILY_VIDEOS", "2"))
PAID = os.environ.get("BW_ALLOW_PAID_API") == "1"


def beat(state, **kw):
    kw.update(state=state, ts=datetime.datetime.utcnow().isoformat() + "Z", spent=llm.spent())
    json.dump(kw, open(HB, "w"), indent=2)
    print(json.dumps(kw), flush=True)


def jobs():
    out = []
    if os.path.isdir(JOBS):
        for j in sorted(os.listdir(JOBS)):
            p = os.path.join(JOBS, j, "status.json")
            if os.path.exists(p):
                s = json.load(open(p))
                s["job"] = j
                out.append(s)
    return out


def load_q():
    return json.load(open(QUEUE)) if os.path.exists(QUEUE) else []


def save_q(q):
    json.dump(q, open(QUEUE, "w"), indent=2)


def plan(q):
    known = [t["topic"] for t in q]
    res = llm.parse_json(llm.ask(P.PLANNER, f"Give 8 topics. Already used or queued: {json.dumps(known)}",
                                 model=llm.HAIKU, max_tokens=900, job="planner", step="topics"))
    for t in res.get("topics", []):
        if t.get("topic") and t["topic"] not in known:
            q.append({"topic": t["topic"], "state": "pending", "hook": t.get("hook", "")})
    save_q(q)


def main():
    os.makedirs(JOBS, exist_ok=True)
    last_plan = None
    while True:
        try:
            import revise
            for rp in revise.pending():  # owner revisions always go first (cost ~$0.02 each, capped by llm.py)
                beat("revising", file=os.path.basename(rp))
                revise.run(rp)
            import custom_families
            # owner-pasted drawings: free sandboxed preview, before videos
            custom_families.process_pending(on_start=lambda fam: beat("drawing", reason=f"drawing preview: {fam}"))
            import longform  # owner-planned long videos: free (local voice), one per round, before new Shorts
            longform.process_pending(on_start=lambda lid: beat("longform", reason=f"long video: {lid}"))
            js = jobs()
            waiting = sum(1 for s in js if s["state"] in ("ready_for_review", "approved"))
            today = datetime.date.today().isoformat()
            made_today = sum(1 for s in js if s.get("updated", "")[:10] == today and s["state"] in
                             ("ready_for_review", "rejected_auto", "approved", "published"))
            # failures before the newest approved drawing do not count: its topics get a fresh chance today
            fresh = datetime.datetime.utcfromtimestamp(custom_families.last_approval()).isoformat()
            js_fail = [s for s in js if s.get("updated", "") > fresh]
            failed_today = sum(1 for s in js_fail if s.get("updated", "")[:10] == today and s["state"] == "failed")
            from pathlib import Path
            from local_catalog import choose as choose_local
            import topic_pool
            if PAID and last_plan != today:  # rebuild the viral pool when new research landed (no-op otherwise)
                if topic_pool.build() is not None:  # None = no research yet: try again next round
                    last_plan = today
            import owner_topics
            mine = owner_topics.choose() if PAID else None
            # the owner's own topics skip every daily, stock and failure limit below; only the month budget stops them
            if not mine and waiting >= TARGET:
                beat("idle", reason=f"{waiting} videos waiting (target {TARGET})")
            elif not mine and made_today >= DAILY:
                beat("idle", reason=f"daily limit {DAILY} videos reached")
            elif not mine and failed_today >= 6:
                beat("idle", reason=f"{failed_today} failed attempts today; waiting until tomorrow")
            elif not mine and PAID and not choose_local(Path(JOBS)) and sum(
                    1 for s in js_fail if s["job"].startswith("pool-") and s.get("updated", "")[:10] == today
                    and s["state"] == "failed") >= 4:  # each failed try costs <= $0.03; the $0.25 day cap is the hard stop
                beat("idle", reason="4 paid topic attempts failed today; paused until tomorrow (raw outputs saved)")
            elif not mine and choose_local(Path(JOBS)):  # owner-approved templates: free
                beat("producing", mode="local", api=False)
                subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--next-local"], check=True)
            elif not PAID:
                beat("idle", reason="no unused local templates (paid topic engine is off)")
            else:
                t =({"topic": mine["en"], "family": mine["family"], "hook": mine.get("hook", ""),
                      "angle": mine.get("why", ""), "score": mine.get("score", 70), "demand": mine.get("demand", 50),
                      "stakes": mine.get("stakes", 0.8), "evidence": [], "owner_id": mine["id"]}
                     if mine else topic_pool.choose())
                if not t:
                    beat("idle", reason="no drawable topic above the score floor; see wishlist")
                else:
                    slug = re.sub(r"[^a-z0-9]+", "-", t["topic"].lower()).strip("-")[:40]
                    jid = t.get("job") or f"pool-{datetime.datetime.utcnow():%m%d}-{slug}"
                    mark = ((lambda s, j: owner_topics.mark(t["owner_id"], s, j)) if t.get("owner_id")
                            else (lambda s, j: topic_pool.mark(t["topic"], s, j)))
                    mark("producing", jid)
                    beat("producing", topic=t["topic"], job=jid, score=t["score"])
                    hint = (f"{t['topic']}\nUse visual family: {t['family']}. Hook idea: {t.get('hook', '')}. "
                            f"Why viewers click: {t.get('angle', '')}")
                    if mine and mine.get("mechanism"):
                        hint += f"\nThe drawing shows: {mine['mechanism']}"
                    if mine and mine.get("wikipedia"):  # the owner's AI named the exact source article
                        hint += f"\nWikipedia article: {mine['wikipedia']}"
                    env = dict(os.environ, BW_POOL_META=json.dumps({"topic_score": t["score"], "demand": t["demand"],
                                                                     "stakes": t.get("stakes", 0.8),
                                                                     "evidence": t.get("evidence", [])[:2]}))
                    subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--topic", hint,
                                    "--allow-paid-api", "--job", jid], env=env)
                    status = json.load(open(os.path.join(JOBS, jid, "status.json")))
                    st = status.get("state", "failed")
                    if st == "waiting_budget" and "video cap" in str(status.get("reason", "")):
                        st = "failed"  # this topic alone is too expensive: move on instead of blocking the queue
                    mark("pending" if st == "waiting_budget" else st, jid)
                    if st != "waiting_budget":
                        continue
        except llm.BudgetStop as e:
            beat("idle", reason=str(e))
        except Exception as e:
            beat("error", reason=str(e)[:400])
        try:
            import custom_families
            approved_seen = custom_families.last_approval()
        except Exception:
            approved_seen = 0
        for _ in range(10):  # wake early for an owner revision, a pasted drawing or a newly approved drawing
            time.sleep(60)
            try:
                import revise
                import custom_families
                import longform
                if revise.pending() or custom_families.pending() or custom_families.last_approval() > approved_seen \
                        or longform.pending():
                    break
            except Exception:
                break


if __name__ == "__main__":
    main()
