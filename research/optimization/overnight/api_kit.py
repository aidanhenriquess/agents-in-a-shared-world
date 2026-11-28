"""Anthropic API support for the overnight kit: prices, cost from Mindcraft's llm_call records, API error checks, the
API key (read once, never written) and the scan that proves the key was not written anywhere.

Used by overnight.py (cost guard, smoke trial, key handling) and analyze.py (per-trial cost table). Read-only on run
folders; it never calls any API.

llm_call records come from mindcraft-ce/src/models/claude.js: ok, aborted, latency_s, status / error_type / error (on
failure), attempts (HTTP attempts, SDK retries included), http_errors (status of every non-2xx attempt), input_tokens,
cache_read_input_tokens, cache_creation_input_tokens, completion_tokens (= usage.output_tokens, thinking included),
reasoning_tokens, finish_reason (stop_reason), refusal_category, model.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
API_MODELS_FILE = HERE / "api_models.json"

# Errors that no retry fixes (claude-api reference, shared/error-codes.md): a bad key (401), billing (402), no permission
# (403), unknown model (404), a malformed or too large request (400, 413; also "credit balance is too low"). The smoke
# trial stops on any of them; the main trials on 401/402/403/404 at once, and on FATAL_STREAK failed calls in a row
# with a 400/413 and no successful call after them. A 429 for the usage tier's monthly spend cap (error_code
# enforced_spend_limit_reached, no retry-after) or a "credit balance" message stops at once too. Other 429s, 529 and
# 5xx are retried by the SDK and only counted.
FATAL_STATUSES = {400, 401, 402, 403, 404, 413}
ALWAYS_FATAL = {401, 402, 403, 404}
FATAL_TEXT = ("enforced_spend_limit_reached", "credit balance", "spend limit")
FATAL_STREAK = 10

# A trial counts as throttled (analyze.py) when more than 5% of its HTTP attempts got a 429, or the SDK needed more than
# 0.25 retries per call on average: its latency and decision rate then measure the account's rate limit, not the setup.
THROTTLE_429_SHARE = 0.05
THROTTLE_RETRIES_PER_CALL = 0.25
# Rate limits (anthropic-ratelimit-* headers): projected demand of a pair at K agents (the smoke trial's per-agent
# rates x K) above RATE_WARN of a limit -> loud warning; above RATE_SKIP -> that pair is skipped.
RATE_WARN = 0.8
RATE_SKIP = 1.5
# Anthropic API keys: sk-ant-... with letters, digits, - and _ only. Anything else (a space, a quote, a line break or
# another control character from a paste) is refused before anything starts: the SDK would put the key into an error
# message, which claude.js writes to the bench log.
KEY_RE = re.compile(r"^sk-ant-[A-Za-z0-9_-]+$")


def load_api_models(path: Path = API_MODELS_FILE) -> dict:
    return json.loads(Path(path).read_text())


def pct(xs, q):
    """Same interpolation as BENCH/analysis/summarize.py pct()."""
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


# --------------------------------------------------------------------------------------------- prices
def pricing_for(model_id: str | None, api_models: dict) -> dict | None:
    if not model_id:
        return None
    p = api_models.get("pricing", {})
    return p.get(model_id) or p.get(str(model_id).split("/")[-1])


DEFAULT_LAYOUT = "default"


def prompt_layout_of(params: dict | None) -> str:
    """claude.js params.prompt_layout ('state_after_history', research/optimization/cache-layout.md) or 'default'."""
    v = (params or {}).get("prompt_layout")
    return v if isinstance(v, str) and v else DEFAULT_LAYOUT


def write_ttl_of(params: dict | None) -> str:
    """claude.js writes the cache with the API default 5-minute TTL unless params.prompt_cache.ttl is '1h'."""
    pc = (params or {}).get("prompt_cache")
    return "1h" if isinstance(pc, dict) and pc.get("ttl") == "1h" else "5m"


def call_cost_usd(rec: dict, price: dict, write_ttl: str = "5m") -> float | None:
    """USD for one llm_call record. 0 for a failed request (not billed). None when the record has no usage (an
    aborted request, or a record from another provider)."""
    if not rec.get("ok"):
        return None if rec.get("aborted") else 0.0
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "completion_tokens")
    if all(rec.get(k) is None for k in keys):
        return None
    inp, cr, cw, out = (int(rec.get(k) or 0) for k in keys)
    prompt = inp + cr + cw
    long_ = prompt > price.get("long_prompt_above_tokens", float("inf"))
    rates = price["usd_per_mtok_long_prompt"] if long_ and price.get("usd_per_mtok_long_prompt") else price["usd_per_mtok"]
    wm = price["cache_write_multiplier"].get(write_ttl, price["cache_write_multiplier"]["5m"])
    return (inp * rates["input"] + cr * rates["input"] * price["cache_read_multiplier"]
            + cw * rates["input"] * wm + out * rates["output"]) / 1e6


def prior_usd_per_agent_hour(api_models: dict, model_id: str, write_ttl: str = "5m", model_key: str | None = None) -> float:
    """The cost_prior in api_models.json at this model's prices (see the _note there), times the model entry's
    cost_prior_scale (default 1; the *_cache entries: the replay estimate of cache-layout.md) when model_key is given."""
    scale = float(((api_models.get("models") or {}).get(model_key) or {}).get("cost_prior_scale", 1.0)) if model_key else 1.0
    pr = api_models["cost_prior"]
    price = pricing_for(model_id, api_models)
    n = pr["input_tokens_per_call"]
    cr = round(n * pr["cache_read_share"])
    cw = pr["cache_write_tokens_per_call"]
    rec = {"ok": True, "input_tokens": max(0, n - cr - cw), "cache_read_input_tokens": cr,
           "cache_creation_input_tokens": cw, "completion_tokens": pr["output_tokens_per_call"]}
    return call_cost_usd(rec, price, write_ttl) * pr["calls_per_agent_hour"] * scale


# --------------------------------------------------------------------------------------------- records
_CACHE: dict = {}


def read_llm_calls(run_dir: Path) -> list[dict]:
    """Every llm_call record of a run (whole run, warm-up included), sorted by time. Files that are still being
    written are read up to their last complete line; unchanged files are taken from a cache."""
    out: list[dict] = []
    d = Path(run_dir) / "mindcraft"
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.jsonl")):
        try:
            st = f.stat()
        except OSError:
            continue
        key = str(f)
        hit = _CACHE.get(key)
        if hit and hit[0] == (st.st_size, st.st_mtime_ns):
            out += hit[1]
            continue
        recs = []
        try:
            with open(f, "rb") as fh:
                for raw in fh:
                    if b'"llm_call"' not in raw or not raw.endswith(b"\n"):
                        continue
                    try:
                        e = json.loads(raw)
                    except ValueError:
                        continue
                    if e.get("event") == "llm_call":
                        recs.append(e)
        except OSError:
            continue
        _CACHE[key] = ((st.st_size, st.st_mtime_ns), recs)
        out += recs
    out.sort(key=lambda e: e.get("t_wall", 0))
    return out


def read_text_safe(path) -> str:
    """A file's text, or '' when it cannot be read."""
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def _read_events(path: Path, needle: bytes, event: str) -> list[dict]:
    """Records of one event from a JSONL file (complete lines only), cached by size and mtime."""
    try:
        st = path.stat()
    except OSError:
        return []
    key = ("ev", str(path), event)
    hit = _CACHE.get(key)
    if hit and hit[0] == (st.st_size, st.st_mtime_ns):
        return hit[1]
    recs = []
    try:
        with open(path, "rb") as fh:
            for raw in fh:
                if needle not in raw or not raw.endswith(b"\n"):
                    continue
                try:
                    e = json.loads(raw)
                except ValueError:
                    continue
                if e.get("event") == event:
                    recs.append(e)
    except OSError:
        return []
    _CACHE[key] = ((st.st_size, st.st_mtime_ns), recs)
    return recs


def read_relay_calls(run_dir: Path) -> list[dict]:
    """The API relay's per-request records of a run (<run>/relay.jsonl, api_relay.py; QUESTIONS.md Q76a), by time."""
    out = list(_read_events(Path(run_dir) / "relay.jsonl", b'"relay"', "relay"))
    out.sort(key=lambda e: e.get("t_wall", 0))
    return out


def relay_usd(calls: list[dict], api_models: dict, write_ttl: str = "5m") -> float:
    """USD of the relay's forwarded calls that returned usage (every upstream call the API billed, including the ones
    whose agent had stopped waiting: client_gone)."""
    usd = 0.0
    for c in calls:
        u = c.get("usage") or None
        if c.get("status") != 200 or not isinstance(u, dict):
            continue
        price = pricing_for(c.get("model"), api_models)
        if not price:
            continue
        rec = {"ok": True, "input_tokens": u.get("input_tokens"), "cache_read_input_tokens": u.get("cache_read_input_tokens"),
               "cache_creation_input_tokens": u.get("cache_creation_input_tokens"), "completion_tokens": u.get("output_tokens")}
        v = call_cost_usd(rec, price, write_ttl)
        usd += v or 0.0
    return usd


def run_usd(run_dir: Path, calls: list[dict], api_models: dict, write_ttl: str = "5m") -> dict:
    """A run's spend for the budget: the larger of the agents' llm_call records (aborted calls estimated) and the
    relay's usage counts (what went upstream), so neither an agent log that is short of records nor a run without a
    relay makes the guard count less. {usd, usd_llm_call, usd_relay (None without a relay log), relay_calls}."""
    llm = summarize_calls(calls, api_models, write_ttl)["usd_total"] if calls else 0.0
    rel_calls = read_relay_calls(run_dir) if (Path(run_dir) / "relay.jsonl").exists() else None
    rel = relay_usd(rel_calls, api_models, write_ttl) if rel_calls is not None else None
    return {"usd": max(llm, rel or 0.0), "usd_llm_call": llm, "usd_relay": rel,
            "relay_calls": len(rel_calls) if rel_calls is not None else None}


def count_sandbox_denied(run_dir: Path) -> dict:
    """Sandbox walls of a run (QUESTIONS.md Q76): `sandbox_denied` records in the agents' logs (mindcraft-ce
    src/agent/ext/sandbox_alerts.js) and requests the relay refused. Not errors: counted for the notification only."""
    d = Path(run_dir)
    by_agent: dict = {}
    n_agent = 0
    if (d / "mindcraft").is_dir():
        for f in sorted((d / "mindcraft").glob("*.jsonl")):
            recs = _read_events(f, b'"sandbox_denied"', "sandbox_denied")
            if recs:
                n_agent += len(recs)
                by_agent[f.stem] = by_agent.get(f.stem, 0) + len(recs)
    refused = [c for c in read_relay_calls(d) if c.get("refused")]
    for c in refused:
        a = c.get("agent") or "?"
        by_agent[a] = by_agent.get(a, 0) + 1
    return {"agent_records": n_agent, "relay_refusals": len(refused), "total": n_agent + len(refused),
            "by_agent": by_agent}


def is_api_run(meta: dict | None, calls: list[dict]) -> bool:
    kit = ((meta or {}).get("config_snapshot") or {}).get("_kit") or {}
    if kit.get("api"):
        return True
    return any("cache_read_input_tokens" in c for c in calls)


def run_write_ttl(meta: dict | None) -> str:
    cfg = (meta or {}).get("config_snapshot") or {}
    model_key = ((meta or {}).get("plan") or {}).get("model")
    return write_ttl_of(((cfg.get("models") or {}).get(model_key) or {}).get("params"))


def run_prompt_layout(meta: dict | None) -> str:
    """The prompt layout of a run: its model's params.prompt_layout in the config snapshot ('default' when unset)."""
    cfg = (meta or {}).get("config_snapshot") or {}
    model_key = ((meta or {}).get("plan") or {}).get("model")
    return prompt_layout_of(((cfg.get("models") or {}).get(model_key) or {}).get("params"))


def call_token_means(calls: list[dict], t0: float | None = None, t1: float | None = None,
                     purpose: str | None = None) -> dict | None:
    """Mean tokens per successful call (uncached input, cache read, cache write, output) with t0 <= t_wall <= t1, of
    one purpose (conversation, memory_summary, ...) or of all; None when there is no such call."""
    sel = [c for c in calls if c.get("ok") and (t0 is None or c.get("t_wall", 0) >= t0)
           and (t1 is None or c.get("t_wall", 0) <= t1) and (purpose is None or c.get("purpose") == purpose)]
    if not sel:
        return None
    keys = {"input": "input_tokens", "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens",
            "output": "completion_tokens"}
    out = {k: sum(int(c.get(v) or 0) for c in sel) / len(sel) for k, v in keys.items()}
    out["calls"] = len(sel)
    return out


def summarize_calls(calls: list[dict], api_models: dict, write_ttl: str = "5m", t0: float | None = None,
                    t1: float | None = None) -> dict:
    """Cost, tokens, refusals, HTTP errors, retries and latency of the llm_call records with t0 <= t_wall <= t1."""
    sel = [c for c in calls if (t0 is None or c.get("t_wall", 0) >= t0) and (t1 is None or c.get("t_wall", 0) <= t1)]
    ok = [c for c in sel if c.get("ok")]
    aborted = [c for c in sel if not c.get("ok") and c.get("aborted")]
    failed = [c for c in sel if not c.get("ok") and not c.get("aborted")]
    tok = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "thinking": 0}
    usd, unpriced = 0.0, 0
    for c in ok:
        tok["input"] += int(c.get("input_tokens") or 0)
        tok["cache_read"] += int(c.get("cache_read_input_tokens") or 0)
        tok["cache_write"] += int(c.get("cache_creation_input_tokens") or 0)
        tok["output"] += int(c.get("completion_tokens") or 0)
        tok["thinking"] += int(c.get("reasoning_tokens") or 0)
        price = pricing_for(c.get("model"), api_models)
        v = call_cost_usd(c, price, write_ttl) if price else None
        if v is None:
            unpriced += 1
        else:
            usd += v
    # an aborted request is billed for the work done before the abort but reports no usage: estimated at the mean
    # cost of the successful calls of the same records
    mean_ok = usd / (len(ok) - unpriced) if len(ok) > unpriced else 0.0
    usd_aborted = mean_ok * len(aborted)
    statuses: list[int] = []
    for c in sel:
        st = [s for s in (c.get("http_errors") or []) if isinstance(s, int)]
        if not st and not c.get("ok") and not c.get("aborted") and isinstance(c.get("status"), int):
            st = [c["status"]]
        statuses += st
    by_status: dict = {}
    for s in statuses:
        by_status[str(s)] = by_status.get(str(s), 0) + 1
    prompt_in = tok["input"] + tok["cache_read"] + tok["cache_write"]
    return {
        "calls": len(sel), "ok": len(ok), "failed": len(failed), "aborted": len(aborted),
        "refusals": sum(1 for c in ok if c.get("finish_reason") == "refusal"),
        "max_tokens_stops": sum(1 for c in ok if c.get("finish_reason") == "max_tokens"),
        "retries": sum(max(0, int(c.get("attempts") or 1) - 1) for c in sel if c.get("attempts") is not None),
        "http_429": sum(1 for s in statuses if s == 429), "http_529": sum(1 for s in statuses if s == 529),
        "http_5xx": sum(1 for s in statuses if 500 <= s <= 599 and s != 529),
        "http_4xx": sum(1 for s in statuses if 400 <= s <= 499 and s != 429),
        "http_errors_by_status": by_status,
        "attempts": sum(int(c.get("attempts") or 1) for c in sel),
        "tokens": tok,
        "cache_read_share": round(tok["cache_read"] / prompt_in, 3) if prompt_in else None,
        "usd": usd, "usd_aborted_estimate": usd_aborted, "usd_total": usd + usd_aborted, "unpriced_calls": unpriced,
        "p50_latency_s": pct([c.get("latency_s") for c in ok], .5),
        "p95_latency_s": pct([c.get("latency_s") for c in ok], .95),
    }


def throttle_numbers(s: dict) -> tuple[float | None, float | None, bool]:
    """(429 share of HTTP attempts, mean retries per call, throttled?) of a summarize_calls() result."""
    att, calls = s.get("attempts") or 0, s.get("calls") or 0
    share = s["http_429"] / att if att else None
    rpc = s["retries"] / calls if calls else None
    return share, rpc, bool((share or 0) > THROTTLE_429_SHARE or (rpc or 0) > THROTTLE_RETRIES_PER_CALL)


# --------------------------------------------------------------------------------------------- rate limits
def latest_rate_limits(calls: list[dict]) -> dict | None:
    """Per-minute limits from the last llm_call record that carries anthropic-ratelimit-* headers (claude.js
    `ratelimit`): {'requests': RPM, 'input_tokens': ITPM, 'output_tokens': OTPM, 'tokens': ...} (missing ones left out)."""
    for c in reversed(calls):
        rl = c.get("ratelimit")
        if isinstance(rl, dict) and rl:
            out = {}
            for key in ("requests", "input-tokens", "output-tokens", "tokens"):
                v = rl.get(f"{key}-limit")
                if isinstance(v, (int, float)) and v > 0:
                    out[key.replace("-", "_")] = v
            return out or None
    return None


def per_agent_demand(calls: list[dict], agents: int, t0: float, t1: float) -> dict | None:
    """Per agent and minute between t0 and t1: HTTP requests (every attempt counts toward RPM), input tokens that
    count toward ITPM (uncached input + cache writes; cache reads do not) and output tokens."""
    if not agents or t1 <= t0:
        return None
    sel = [c for c in calls if t0 <= c.get("t_wall", 0) <= t1]
    if not sel:
        return None
    mins = agents * (t1 - t0) / 60
    req = sum(int(c.get("attempts") or 1) for c in sel)
    itok = sum(int(c.get("input_tokens") or 0) + int(c.get("cache_creation_input_tokens") or 0) for c in sel if c.get("ok"))
    otok = sum(int(c.get("completion_tokens") or 0) for c in sel if c.get("ok"))
    return {"requests": req / mins, "input_tokens": itok / mins, "output_tokens": otok / mins,
            "tokens": (itok + otok) / mins, "agent_minutes": round(mins, 2), "calls": len(sel)}


def rate_projection(limits: dict, demand: dict, k: int) -> dict:
    """Projected demand at k agents against each limit: {name: {demand, limit, share}}, worst share, decision."""
    rows = {}
    for name, lim in limits.items():
        if name == "tokens" and ("input_tokens" in limits or "output_tokens" in limits):
            continue  # the combined limit only matters when the separate ones are not reported
        d = demand.get(name)
        if d is None:
            continue
        rows[name] = {"demand_per_min": round(d * k), "limit_per_min": lim, "share": round(d * k / lim, 3)}
    worst = max((r["share"] for r in rows.values()), default=0.0)
    decision = "skip" if worst > RATE_SKIP else ("warn" if worst > RATE_WARN else "ok")
    return {"k": k, "limits": rows, "worst_share": worst, "decision": decision}


# --------------------------------------------------------------------------------------------- errors
def fatal_api_error(calls: list[dict], smoke: bool) -> str | None:
    """A reason to stop every API step, or None (see FATAL_STATUSES above). Smoke trial: any 400/401/402/403/404/413.
    Main trials: any 401/402/403/404, a spend-cap or credit message, or FATAL_STREAK failed calls in a row with a
    400/413 and no successful call after them."""
    def statuses(c):
        st = [s for s in (c.get("http_errors") or []) if isinstance(s, int)]
        if isinstance(c.get("status"), int):
            st.append(c["status"])
        return st

    def describe(c, s):
        return (f"HTTP {s} {c.get('error_type') or ''} from the Anthropic API: {(c.get('error') or '')[:240]}"
                .replace("  ", " ").strip())

    for c in calls:
        if c.get("ok") or c.get("aborted"):
            continue
        for s in statuses(c):
            if s in ALWAYS_FATAL or (smoke and s in FATAL_STATUSES):
                return describe(c, s)
        text = (c.get("error") or "").lower()
        if any(t in text for t in FATAL_TEXT):
            return describe(c, c.get("status")) + " (spend cap or credit: retries cannot fix it)"
    streak = []
    for c in calls:
        if c.get("ok"):
            streak = []
        elif not c.get("aborted") and any(s in FATAL_STATUSES for s in statuses(c)):
            streak.append(c)
    if len(streak) >= FATAL_STREAK:
        s = next(s for s in statuses(streak[-1]) if s in FATAL_STATUSES)
        return f"{len(streak)} calls in a row failed, last: " + describe(streak[-1], s)
    return None


# --------------------------------------------------------------------------------------------- the key
def is_loopback_url(url: str | None) -> bool:
    """http://127.0.0.1:<port> or http://localhost:<port> (the mock servers); anything else is not a mock."""
    from urllib.parse import urlparse
    try:
        u = urlparse(url or "")
        port = u.port
    except ValueError:
        return False
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost") and port is not None


def read_dotenv_value(path: Path, name: str) -> str:
    """The value of NAME in a .env file (lines NAME=value, optional `export `, optional matching quotes, # comments).
    '' if the file or the name is missing. Only the file's own text is read; nothing is executed or expanded."""
    try:
        lines = Path(path).read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        return ""
    val = ""
    for line in lines:
        s = line.strip()
        if s.startswith("export "):
            s = s[len("export "):].lstrip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, v = s.split("=", 1)
        if key.strip() != name:
            continue
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        elif " #" in v:
            v = v.split(" #", 1)[0].rstrip()
        val = v.strip()  # the last assignment wins, as in a shell
    return val


def read_api_key(repo: Path, mock: bool) -> tuple[str | None, str]:
    """(key, where it came from). Real mode: REPO/keys.json first, then the environment (the order getKey() in
    mindcraft-ce/src/utils/keys.js uses), then BENCH/.env (the folder that holds REPO), then the .env in the folder
    above BENCH. Mock mode: only the environment, and only a key containing FAKE, so a real
    key never reaches even the local fake server. Leading/trailing whitespace is stripped; a key that then does not
    match KEY_RE is refused (the reason names its length and source, never the key). The key is never logged."""
    if mock:
        k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        src = "environment (mock; keys.json is not read in mock mode)"
        if not k:
            return None, "mock mode reads ANTHROPIC_API_KEY from the environment only, and it is not set"
        if "FAKE" not in k:
            return None, "mock mode accepts only a fake key (ANTHROPIC_API_KEY must contain FAKE)"
    else:
        p = Path(repo) / "keys.json"
        try:
            k = (json.loads(p.read_text()).get("ANTHROPIC_API_KEY") or "")
            k = k.strip() if isinstance(k, str) else ""
        except (OSError, ValueError, AttributeError):
            k = ""
        src = f"{p.parent.name}/keys.json"
        if not k:
            k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
            src = "environment variable ANTHROPIC_API_KEY"
        # BENCH/.env, then the folder above BENCH: both outside the Mindcraft tree, so never frozen or archived
        bench = Path(repo).resolve().parent
        dotenvs = [bench / ".env", bench.parent / ".env"]
        for dotenv in dotenvs:
            if k:
                break
            k = read_dotenv_value(dotenv, "ANTHROPIC_API_KEY")
            src = f"{dotenv.parent.name}/.env"
        if not k:
            return None, (f"ANTHROPIC_API_KEY is empty in {p}, not set in the environment and not in "
                          + " or ".join(str(d) for d in dotenvs))
    if not KEY_RE.match(k):
        bad = sorted({("a control character" if ord(ch) < 32 or ord(ch) == 127 else "a space" if ch == " " else
                       "a quote" if ch in "\"'" else "a non-ASCII character" if ord(ch) > 127 else "an unexpected character")
                      for ch in k[7:] if not re.match(r"[A-Za-z0-9_-]", ch)})
        why = ("does not start with sk-ant-" if not k.startswith("sk-ant-") else "contains " + ", ".join(bad))
        return None, (f"the API key from {src} ({len(k)} characters) {why}; an Anthropic key is sk-ant- followed by "
                      "letters, digits, - and _ only. Paste it again (no quotes or line breaks)")
    return k, src


def secret_forms(secret: str) -> list[str]:
    """The key as written raw and as it appears inside JSON (json.dumps escapes control characters, quotes and
    backslashes; with KEY_RE they are the same, the second form is a guard)."""
    return sorted({secret, json.dumps(secret)[1:-1], json.dumps(secret, ensure_ascii=False)[1:-1]})


def scan_for_secret(root: Path, secret: str, chunk: int = 8 << 20) -> list[str]:
    """Files under root (symlinks are not followed) that contain secret, raw or JSON-escaped; paths relative to root.
    Reads in chunks with an overlap, so a match across a chunk border is found."""
    if not secret or len(secret) < 8:
        raise ValueError("refusing to scan for a secret shorter than 8 characters")
    needles = [f.encode() for f in secret_forms(secret)]
    keep = max(len(n) for n in needles) - 1
    hits: list[str] = []
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            p = Path(dirpath) / name
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                with open(p, "rb") as fh:
                    tail = b""
                    while True:
                        buf = fh.read(chunk)
                        if not buf:
                            break
                        win = tail + buf
                        if any(n in win for n in needles):
                            hits.append(str(p.relative_to(root)))
                            break
                        tail = win[-keep:] if keep else b""
            except OSError:
                continue
    return hits
