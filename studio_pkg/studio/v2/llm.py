"""Cheap, budget-locked Claude calls for Studio v2.

Hard money rules (all in USD, from env, checked BEFORE every call with the worst case cost of that call):
  BW_MONTH_CAP  default 4.00   -> nothing runs past this in a calendar month
  BW_DAY_CAP    default 4.00 (no separate daily limit; the owner decides how many topics to load)
  BW_VIDEO_CAP  default 0.06   -> one video can never cost more than this
If a cap would be crossed, BudgetStop is raised and the worker waits (no partial overspend).

Cost settings (verified against platform.claude.com docs):
  Sonnet 5.5: output_config.effort="low", thinking={"type": "between_tools"} (no up-front thinking)
  Haiku 5.5:  output_config.effort="low", thinking={"type": "disabled"}
  Large static system prompts use prompt caching (cache_control ephemeral).
"""
import datetime, json, os, re, time

PRICES = {"claude-sonnet-5-5": (2.0, 10.0, 0.10), "claude-haiku-5-5": (0.10, 0.50, 0.01)}
SONNET = os.environ.get("BW_MODEL_AUTHOR", "claude-sonnet-5-5")
HAIKU = os.environ.get("BW_MODEL_LIGHT", "claude-haiku-5-5")
LEDGER = os.environ.get("BW_USAGE_LOG", "/data/storage/studio/api_usage.jsonl")
CAPS = {"month": min(4.00, float(os.environ.get("BW_MONTH_CAP", "4.00"))),
        # no real daily cap: the owner may load 20-30 topics at once; the month cap still protects the prepaid pack
        "day": min(4.00, float(os.environ.get("BW_DAY_CAP", "4.00"))),
        # owner approved 0.15 on 2026-12-04: grounding + fact-check fixes + a second repair; typical cost ~0.05-0.08
        "video": min(0.15, float(os.environ.get("BW_VIDEO_CAP", "0.15")))}


class BudgetStop(Exception):
    pass


def _rows():
    if not os.path.exists(LEDGER):
        return []
    out = []
    for line in open(LEDGER):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def spent(job=None):
    today = datetime.date.today()
    rows = _rows()
    month = sum(r.get("usd", 0) for r in rows if r.get("day", "")[:7] == today.isoformat()[:7])
    day = sum(r.get("usd", 0) for r in rows if r.get("day") == today.isoformat())
    video = sum(r.get("usd", 0) for r in rows if job and r.get("job") == job)
    return {"month": month, "day": day, "video": video}


def worst_case(model, in_tokens_est, max_tokens):
    pi, po, _ = PRICES.get(model, PRICES[SONNET])
    return (in_tokens_est * pi * 1.25 + max_tokens * po) / 1e6


def _authorize(model, in_est, max_tokens, job):
    need = worst_case(model, in_est, max_tokens)
    s = spent(job)
    for k in ("month", "day", "video"):
        if s[k] + need > CAPS[k]:
            raise BudgetStop(f"{k} cap ${CAPS[k]:.2f} would be exceeded (spent ${s[k]:.3f}, next call up to ${need:.3f})")


def _log(model, usage, job, step):
    pi, po, pc = PRICES.get(model, PRICES[SONNET])
    inp = getattr(usage, "input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    usd = (inp * pi + out * po + cr * pc + cw * pi * 1.25) / 1e6
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER, "a") as f:
        f.write(json.dumps({"ts": time.time(), "day": datetime.date.today().isoformat(), "job": job, "step": step,
                            "model": model, "in": inp, "out": out, "cache_read": cr, "cache_write": cw,
                            "usd": round(usd, 6)}) + "\n")
    return usd


def _api_status(state, message=""):
    """Last known state of the Claude API account, shown in the Control Center (ok / out_of_credit / auth_error)."""
    try:
        p = os.path.join(os.path.dirname(LEDGER), "api_status.json")
        with open(p + ".tmp", "w") as fh:
            json.dump({"state": state, "message": message[:300], "at": datetime.datetime.utcnow().isoformat() + "Z"}, fh)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


def ask(system, user, model=None, max_tokens=1800, job="-", step="-"):
    """One call, no hidden retries on content. Returns text."""
    import anthropic
    model = model or SONNET
    in_est = (len(system) + len(user)) // 3
    _authorize(model, in_est, max_tokens, job)
    thinking = {"type": "disabled"} if "haiku" in model else {"type": "between_tools"}
    client = anthropic.Anthropic()
    for attempt in range(3):
        try:
            r = client.messages.create(
                model=model, max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low"}, thinking=thinking)
            _log(model, r.usage, job, step)
            _api_status("ok")
            if r.stop_reason == "max_tokens":
                raise RuntimeError(f"{step}: output cut at max_tokens={max_tokens}")
            return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        except (anthropic.RateLimitError, anthropic.APIConnectionError):
            time.sleep(15 * (attempt + 1))
        except anthropic.APIStatusError as e:
            text = str(getattr(e, "message", "") or e)
            if "credit balance" in text.lower() or "billing" in text.lower():
                _api_status("out_of_credit", text)
                raise BudgetStop("Claude API credit is used up; top up at console.anthropic.com") from e
            if e.status_code in (401, 403):
                _api_status("auth_error", text)
            if e.status_code >= 500 and attempt < 2:
                time.sleep(10)
                continue
            raise
    raise RuntimeError("Claude API unreachable")


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in model output")
    return json.loads(m.group(0))
