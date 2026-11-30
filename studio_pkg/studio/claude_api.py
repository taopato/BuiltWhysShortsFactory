"""Thin Claude API layer with cost logging and a hard daily budget.

Env:
  ANTHROPIC_API_KEY        separate key for the server (set a monthly spend limit in the Console too)
  BW_MODEL_AUTHOR          default claude-sonnet-5-5  (scripts, scene code, vision QA)
  BW_MODEL_LIGHT           default claude-haiku-5-5   (metadata, topic shortlists)
  BW_EFFORT                default medium  (thinking depth of the author model; thinking counts toward max_tokens)
  BW_DAILY_USD_CAP         default 1.50  -> calls stop for the day when reached (pipeline waits, never fails)
  BW_USAGE_LOG             default /opt/builtwhys/storage/studio/api_usage.jsonl
"""
import base64, datetime, json, os, re, time

PRICES = {  # USD per million tokens: input, output, cache_read  (platform.claude.com pricing, Nov 2026)
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
AUTHOR = os.environ.get("BW_MODEL_AUTHOR", "claude-sonnet-5-5")
LIGHT = os.environ.get("BW_MODEL_LIGHT", "claude-haiku-5-5")
EFFORT = os.environ.get("BW_EFFORT", "medium")
CAP = float(os.environ.get("BW_DAILY_USD_CAP", "1.50"))
LOG = os.environ.get("BW_USAGE_LOG", "/opt/builtwhys/storage/studio/api_usage.jsonl")
PROMPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


class BudgetExceeded(Exception):
    pass


def prompt(name):
    return open(os.path.join(PROMPTS, name)).read()


def spent_today():
    if not os.path.exists(LOG):
        return 0.0
    today = datetime.date.today().isoformat()
    tot = 0.0
    for line in open(LOG):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("day") == today:
            tot += r.get("usd", 0.0)
    return tot


def _log(model, usage, job, step):
    pi, po, pc = PRICES.get(model, PRICES["claude-sonnet-5-5"])
    inp = getattr(usage, "input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    cr = getattr(usage, "cache_read_input_tokens", 0) or 0
    cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
    usd = (inp * pi + out * po + cr * pc + cw * pi * 1.25) / 1e6
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": time.time(), "day": datetime.date.today().isoformat(), "job": job, "step": step,
                            "model": model, "in": inp, "out": out, "cache_read": cr, "cache_write": cw,
                            "usd": round(usd, 5)}) + "\n")
    return usd


def call(system, content, model=None, max_tokens=16000, job="-", step="-", cache_system=True):
    """content: str or list of content blocks. Returns text."""
    import anthropic  # pip install anthropic
    if spent_today() >= CAP:
        raise BudgetExceeded(f"daily cap ${CAP} reached")
    model = model or AUTHOR
    client = anthropic.Anthropic()
    sys_blocks = [{"type": "text", "text": system}]
    if cache_system:
        sys_blocks[0]["cache_control"] = {"type": "ephemeral"}
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    for attempt in range(4):
        try:
            # streamed: long thinking + code output would otherwise run into HTTP timeouts
            with client.messages.stream(model=model, max_tokens=max_tokens, system=sys_blocks,
                                        output_config={"effort": "low" if model == LIGHT else EFFORT},
                                        messages=[{"role": "user", "content": content}]) as stream:
                r = stream.get_final_message()
            _log(model, r.usage, job, step)  # cost is logged even when the answer is unusable
            if r.stop_reason in ("max_tokens", "refusal"):
                raise RuntimeError(f"Claude API step '{step}' ended with stop_reason={r.stop_reason}")
            return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        except anthropic.RateLimitError:
            time.sleep(20 * (attempt + 1))
        except anthropic.APIStatusError as e:
            if e.status_code >= 500 and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Claude API: too many retries")


def image_block(path):
    data = base64.standard_b64encode(open(path, "rb").read()).decode()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}


def parse_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in model output")
    return json.loads(m.group(0))


def strip_code(text):
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"
