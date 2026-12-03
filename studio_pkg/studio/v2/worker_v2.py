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
import datetime, json, os, subprocess, sys, time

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
            js = jobs()
            waiting = sum(1 for s in js if s["state"] in ("ready_for_review", "approved"))
            today = datetime.date.today().isoformat()
            made_today = sum(1 for s in js if s.get("updated", "")[:10] == today and s["state"] in
                             ("ready_for_review", "rejected_auto", "failed"))
            q = load_q()
            pending = [t for t in q if t["state"] == "pending"]
            if PAID and len(pending) < 6 and last_plan != today:
                last_plan = today
                beat("planning", pending=len(pending))
                plan(q)
                continue
            if waiting >= TARGET:
                beat("idle", reason=f"{waiting} videos waiting (target {TARGET})")
            elif made_today >= DAILY:
                beat("idle", reason=f"daily limit {DAILY} videos reached")
            elif not PAID:
                from pathlib import Path
                from local_catalog import choose
                if choose(Path(JOBS)):
                    beat("producing", mode="local", api=False)
                    subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--next-local"], check=True)
                else:
                    beat("idle", reason="no unused local templates")
            elif not pending:
                beat("idle", reason="no topics")
            else:
                t = pending[0]
                t["state"] = "producing"
                jid = t.get("job") or datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
                t["job"] = jid
                save_q(q)
                beat("producing", topic=t["topic"], job=jid)
                subprocess.run([sys.executable, os.path.join(V2, "pipeline_v2.py"), "--topic", t["topic"],
                                "--allow-paid-api", "--job", jid])
                st = json.load(open(os.path.join(JOBS, jid, "status.json"))).get("state", "failed")
                t["state"] = "pending" if st == "waiting_budget" else st
                save_q(q)
                if st != "waiting_budget":
                    continue
        except llm.BudgetStop as e:
            beat("idle", reason=str(e))
        except Exception as e:
            beat("error", reason=str(e)[:400])
        for _ in range(10):  # wake early when the owner asks for a revision
            time.sleep(60)
            try:
                import revise
                if revise.pending():
                    break
            except Exception:
                break


if __name__ == "__main__":
    main()
