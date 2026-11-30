"""BuiltWhys Studio worker: keeps the review/publish queue stocked, one video at a time.

Loop (every 10 min):
  - write a heartbeat with a reason (even when idle)
  - if fewer than BW_READY_TARGET videos are waiting (ready_for_review + approved, not yet published)
    and nothing is rendering -> take the next pending topic and run produce_video.py
  - if fewer than 5 pending topics -> run research.py (at most once per day)
Env: BW_READY_TARGET (default 4), BW_STUDIO_DIR, BW_JOBS_DIR
The Control Center adapter (see RUNBOOK) ingests jobs/*/status.json == ready_for_review into the approval queue.
"""
import datetime, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.environ.get("BW_STUDIO_DIR", "/opt/builtwhys/storage/studio")
JOBS = os.environ.get("BW_JOBS_DIR", os.path.join(STUDIO, "jobs"))
TARGET = int(os.environ.get("BW_READY_TARGET", "4"))
HB = os.path.join(STUDIO, "studio_heartbeat.json")


def beat(state, **kw):
    kw.update(state=state, ts=datetime.datetime.utcnow().isoformat() + "Z")
    json.dump(kw, open(HB, "w"), indent=2)
    print(json.dumps(kw), flush=True)


def jobs_by_state():
    out = {}
    if not os.path.isdir(JOBS):
        return out
    for j in os.listdir(JOBS):
        p = os.path.join(JOBS, j, "status.json")
        if os.path.exists(p):
            s = json.load(open(p))
            out.setdefault(s.get("state"), []).append(j)
    return out


def main():
    os.makedirs(JOBS, exist_ok=True)
    last_research = None
    while True:
        try:
            st = jobs_by_state()
            waiting = len(st.get("ready_for_review", [])) + len(st.get("approved", []))
            qpath = os.path.join(STUDIO, "topics_queue.json")
            queue = json.load(open(qpath)) if os.path.exists(qpath) else []
            pending = [q for q in queue if q.get("state") == "pending"]
            today = datetime.date.today()
            if len(pending) < 5 and last_research != today:
                beat("researching", pending=len(pending))
                subprocess.run([sys.executable, os.path.join(HERE, "research.py"), "--count", "10"], check=False)
                last_research = today
                continue
            if st.get("waiting_budget"):
                beat("idle", reason="daily API budget reached; retry tomorrow", waiting=waiting)
            elif waiting >= TARGET:
                beat("idle", reason=f"queue full ({waiting}/{TARGET} waiting for review/publish)")
            elif not pending:
                beat("idle", reason="no pending topics")
            else:
                t = pending[0]
                t["state"] = "producing"
                json.dump(queue, open(qpath, "w"), indent=2)
                jid = t.pop("resume_job", None) or datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
                beat("producing", topic=t["topic"], job=jid)
                r = subprocess.run([sys.executable, os.path.join(HERE, "produce_video.py"), "--topic", t["topic"],
                                    "--format", t.get("format", ""), "--job", jid])
                sp = os.path.join(JOBS, jid, "status.json")
                js = json.load(open(sp)).get("state") if os.path.exists(sp) else "failed"
                if js == "waiting_budget":
                    t["state"] = "pending"  # retry the same topic tomorrow (job folder is resumable)
                    t["resume_job"] = jid
                else:
                    t["state"] = "done" if (r.returncode == 0 and js in ("ready_for_review", "needs_human")) else "failed"
                    t["job"] = jid
                json.dump(queue, open(qpath, "w"), indent=2)
                if js != "waiting_budget":
                    continue
        except Exception as e:  # never die silently
            beat("error", reason=str(e)[:500])
        time.sleep(600)


if __name__ == "__main__":
    main()
