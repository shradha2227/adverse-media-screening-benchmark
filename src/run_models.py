"""Run the AMSB benchmark: every case x model x run, with one fixed prompt (src/prompt.py).

Each answer is cached in results/raw/{model}/run{n}/{case_id}.json, so the script can stop at any time
(Ctrl+C, a daily limit, a crash) and resume later, even the next day, without repeating a call.

Each cache file holds: raw text, parsed JSON (or null), parse_ok, parse_error, decision,
input / output / reasoning tokens (from the API's usage fields), latency in seconds, timestamp,
model_id, temperature, max_tokens, seed, prompt_version and finish_reason.

Rules
- The model sees only the customer profile and the article (see prompt.py).
- A cached answer is reused only if it was made with the current prompt version, model_id, temperature,
  max_tokens and seed. If any differ, the script stops with a message instead of mixing results.
- Strict parsing: the reply must be a JSON object whose "decision" is exactly MATCH, NO_MATCH or
  NOT_ADVERSE. Anything else is recorded as a parse failure. Decisions are never guessed or repaired.
- Rate limits come from config.yaml. Each model has its own budget: it waits between calls
  (requests/min and tokens/min) and never goes over requests/day or tokens/day in any rolling 24 hours.
  When one model's daily budget is used up, the other models keep going.
- Errors: billing / payment required -> stop everything at once, never retried.
  429 and 5xx -> retry with exponential backoff + jitter, honouring retry-after; after 6 retries the
  call is skipped for this session and retried on the next run.
  Daily quota used up -> that model stops for today; the script prints when to resume.
  Network down (connection/DNS errors or timeouts with no successful call for 5 minutes, or the
  provider's name failing to resolve 3 checks in a row) -> stops cleanly with "Network unavailable".
  Attempts that never reached the server are logged but do not use the daily budget; timeouts do,
  because the server may have received them. Any other API error -> stops cleanly with the message.
- Free tiers only: no cost estimates. Tokens and latency are logged for every call.

Run (from the project folder):
  python src/run_models.py --dry-run                 # plan only: calls still needed and time estimate
  python src/run_models.py --limit 5 --runs 1        # the 5-case test (1 run per model)
  python src/run_models.py                           # full benchmark (all cases, runs 1-3, all models)
  python src/run_models.py --models groq_20b --runs 2 --cases CL-001,GM-004
Options:
  --models   comma list of model keys from config.yaml (default: all)
  --runs     number of runs: 3 means runs 1, 2 and 3 (default: runs_per_case from config.yaml)
  --limit    only the first N cases of the fixed case order (seed 42 shuffle of all 150)
  --cases    comma list of case_ids (overrides --limit)
  --dry-run  make no API calls
"""
import argparse
import json
import math
import random
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

from common import (ROOT, BillingError, DailyQuotaError, classify_error, load_config, load_env,
                    redact, require_key, retry_after_seconds)
from prompt import LABELS, PROMPT_VERSION, build_prompt

SEED = 42
RAW = ROOT / "results" / "raw"
MAX_RETRIES = 6
DEFAULT_TOKENS_PER_CALL = 1500  # used for the tokens/min budget until real usage is known


# ---------------------------------------------------------------- data

def read_jsonl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_cases():
    """All 150 cases in a fixed, mixed order (seed 42), so --limit N gives a varied sample."""
    cases = read_jsonl(ROOT / "data" / "cases_main.jsonl") + read_jsonl(ROOT / "data" / "cases_gemini.jsonl")
    cases.sort(key=lambda c: c["case_id"])
    random.Random(SEED).shuffle(cases)
    return cases


def cache_path(model_key, run, case_id):
    return RAW / model_key / f"run{run}" / f"{case_id}.json"


class StaleCacheError(Exception):
    """A cached answer was made with different settings (prompt, model, temperature ...) than now."""


def check_cached(path, expected):
    """Return True if a valid cached answer exists. Refuse (raise) if it was made with other settings.

    expected: dict of settings every cache file must match, e.g. prompt_version, model_id, temperature.
    The script never silently mixes answers from a different prompt or settings into one benchmark.
    """
    if not path.exists():
        return False
    rec = json.loads(path.read_text(encoding="utf-8"))
    diffs = {k: (rec.get(k), v) for k, v in expected.items() if rec.get(k) != v}
    if diffs:
        detail = ", ".join(f"{k}: cached {a!r} vs now {b!r}" for k, (a, b) in diffs.items())
        raise StaleCacheError(f"{path.relative_to(ROOT)} was made with different settings ({detail}). "
                              "Refusing to reuse it. Restore the original settings, or move the old "
                              "results/raw folder aside to start a new benchmark.")
    return True


def expected_settings(cfg, model_key):
    gen = cfg["generation"]
    return {"prompt_version": PROMPT_VERSION, "model_id": cfg["models"][model_key]["model_id"],
            "temperature": gen["temperature"], "max_tokens": gen["max_tokens"], "seed": SEED}


# ---------------------------------------------------------------- parsing

def parse_reply(text):
    """Strict parse. Returns (parsed dict or None, parse_ok, parse_error). Never repairs anything."""
    try:
        obj = json.loads(text.strip())
    except (json.JSONDecodeError, AttributeError) as e:
        return None, False, f"invalid JSON: {e}"
    if not isinstance(obj, dict):
        return None, False, "JSON is not an object"
    if obj.get("decision") not in LABELS:
        return obj, False, f"decision not one of {LABELS}: {obj.get('decision')!r}"
    return obj, True, None


# ---------------------------------------------------------------- rate limiting

class Budget:
    """Tracks one model's calls and tokens; reads past calls from its log so budgets survive restarts."""

    def __init__(self, model_key, limits, margin=1.0):
        # margin > 1 paces below the provider's per-minute limits (config: pacing_safety_margin)
        self.limits = dict(limits)
        for k in ("requests_per_minute", "tokens_per_minute"):
            if self.limits.get(k):
                self.limits[k] = self.limits[k] / margin
        self.log_path = RAW / model_key / "calls_log.jsonl"
        self.events = []  # (time, tokens)
        if self.log_path.exists():
            for r in read_jsonl(self.log_path):
                if r.get("counts_toward_budget", True):  # entries before this field existed all count
                    self.events.append((datetime.fromisoformat(r["timestamp"]), r.get("total_tokens") or 0))

    def record(self, record):
        """Append to the log. Attempts that never reached the server are logged but not counted."""
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        if record.get("counts_toward_budget", True):
            self.events.append((datetime.fromisoformat(record["timestamp"]), record.get("total_tokens") or 0))

    def _window(self, seconds):
        now = datetime.now(timezone.utc)
        return [(t, k) for t, k in self.events if (now - t).total_seconds() < seconds]

    def typical_tokens(self):
        """Tokens to plan for on the next call: the 90th percentile of the last 20 calls (a heavy call)."""
        used = sorted(k for _, k in self.events[-20:] if k)
        return used[int(0.9 * (len(used) - 1))] if used else DEFAULT_TOKENS_PER_CALL

    def calls_today(self):
        return len(self._window(86400))

    def resume_time(self):
        """When the full daily budget is free again: 24 h after the most recent call in the window."""
        day = sorted(t for t, _ in self._window(86400))
        return (day[-1] + timedelta(hours=24)).astimezone() if day else datetime.now().astimezone()

    def wait_seconds(self):
        """Seconds to wait before the next call, or raise DailyQuotaError if today's budget is used up."""
        L = self.limits
        day = self._window(86400)
        if L.get("requests_per_day") and len(day) >= L["requests_per_day"]:
            raise DailyQuotaError(f"{len(day)} calls in the last 24h (limit {L['requests_per_day']})")
        need = self.typical_tokens()
        if L.get("tokens_per_day") and sum(k for _, k in day) + need > L["tokens_per_day"]:
            raise DailyQuotaError(f"{sum(k for _, k in day)} tokens in the last 24h (limit {L['tokens_per_day']})")
        now = datetime.now(timezone.utc)
        minute = sorted(self._window(60))
        wait = 0.0
        if minute and L.get("requests_per_minute"):
            # space calls evenly: at least 60/RPM seconds after the previous call
            wait = max(wait, 60 / L["requests_per_minute"] - (now - minute[-1][0]).total_seconds())
            if len(minute) >= L["requests_per_minute"]:
                wait = max(wait, 60 - (now - minute[0][0]).total_seconds())
        if minute and L.get("tokens_per_minute"):
            used = sum(k for _, k in minute)
            for t, k in minute:  # wait until enough old calls drop out of the 60 s window
                if used + need <= L["tokens_per_minute"]:
                    break
                wait = max(wait, 60 - (now - t).total_seconds())
                used -= k
        return max(0.0, wait)


# ---------------------------------------------------------------- provider calls

def call_groq(client, model_id, prompt, gen):
    resp = client.chat.completions.create(
        model=model_id, messages=[{"role": "user", "content": prompt}],
        temperature=gen["temperature"], max_completion_tokens=gen["max_tokens"], seed=SEED,
        response_format={"type": "json_object"})
    choice, u = resp.choices[0], resp.usage
    details = getattr(u, "completion_tokens_details", None)
    return {"raw_text": choice.message.content or "",
            "reasoning_text": getattr(choice.message, "reasoning", None),
            "finish_reason": choice.finish_reason,
            "input_tokens": u.prompt_tokens, "output_tokens": u.completion_tokens,
            "reasoning_tokens": getattr(details, "reasoning_tokens", None) if details else None,
            "total_tokens": u.total_tokens}


def call_gemini(client, types, model_id, prompt, gen):
    resp = client.models.generate_content(
        model=model_id, contents=prompt,
        config=types.GenerateContentConfig(temperature=gen["temperature"], max_output_tokens=gen["max_tokens"],
                                           seed=SEED, response_mime_type="application/json"))
    u = resp.usage_metadata
    cand = resp.candidates[0] if resp.candidates else None
    try:
        text = resp.text or ""
    except Exception:  # blocked or empty reply
        text = ""
    return {"raw_text": text, "reasoning_text": None,
            "finish_reason": str(getattr(cand, "finish_reason", None)),
            "input_tokens": u.prompt_token_count, "output_tokens": u.candidates_token_count,
            "reasoning_tokens": u.thoughts_token_count, "total_tokens": u.total_token_count}


def error_info(exc):
    """(status code or None, message, headers) for an SDK error."""
    status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    status = status if isinstance(status, int) else None
    resp = getattr(exc, "response", None)
    headers = dict(getattr(resp, "headers", {}) or {})
    return status, str(getattr(exc, "message", "") or exc), headers


class NetworkDownError(Exception):
    """The internet / DNS looks unavailable. Stop cleanly; the user reruns later."""


class SkipForNowError(Exception):
    """This call kept failing (429/5xx); skip it this session. It is retried on the next run."""


class FatalAPIError(Exception):
    """An error that retrying cannot fix (e.g. HTTP 400/401/404). Stop cleanly with the message."""


PROVIDER_HOSTS = {"groq": "api.groq.com", "google": "generativelanguage.googleapis.com"}
NETWORK_GIVE_UP_SECONDS = 300   # stop after network failures continue this long with no successful call
DNS_GIVE_UP_CHECKS = 3          # ... or after this many name lookups of the provider fail in a row


def network_error_kind(exc):
    """'timeout', 'connection' (never reached the server, incl. DNS failure) or None (not a network error)."""
    names = " ".join(c.__name__ for c in type(exc).__mro__)
    text = str(exc).lower()
    if "Timeout" in names or "timed out" in text:
        return "timeout"
    if ("Connect" in names or isinstance(exc, OSError) or "getaddrinfo" in text
            or "name resolution" in text or "could not resolve" in text or "connection error" in text):
        return "connection"
    return None


def dns_ok(host):
    """True if the provider's host name can be looked up (no request is sent to the provider)."""
    import socket
    try:
        socket.getaddrinfo(host, 443)
        return True
    except OSError:
        return False


class NetworkMonitor:
    """Shared by all models: an outage affects every provider at once.

    Any successful call resets it. While network errors continue, it decides when to give up:
    after NETWORK_GIVE_UP_SECONDS of failures, or after DNS_GIVE_UP_CHECKS failed name lookups in a row.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self.first_failure = None
        self.dns_failures = 0

    def failure(self, host):
        now = time.time()
        if self.first_failure is None:
            self.first_failure = now
        self.dns_failures = 0 if dns_ok(host) else self.dns_failures + 1
        down_for = now - self.first_failure
        if self.dns_failures >= DNS_GIVE_UP_CHECKS:
            raise NetworkDownError(f"cannot look up {host} ({self.dns_failures} checks in a row)")
        if down_for >= NETWORK_GIVE_UP_SECONDS:
            raise NetworkDownError(f"network errors for {down_for / 60:.0f} minutes with no successful call")


def call_with_retries(model_key, provider, client, types, model_id, prompt, gen, budget, rng, network):
    """Make one call, handling every error without crashing.

    - network error: retry with backoff until NetworkMonitor gives up (-> NetworkDownError).
      Attempts that never reached the server (connection/DNS errors) are logged but do not use the
      daily budget, and while DNS fails no request is sent at all. Timeouts do count, because the
      server may have received the request.
    - 429 / 5xx: retry up to MAX_RETRIES with backoff + jitter, then SkipForNowError (retried next run).
    - billing -> BillingError; daily quota -> DailyQuotaError; anything else -> FatalAPIError.
    """
    host = PROVIDER_HOSTS[provider]
    api_retries = 0
    net_attempt = 0
    while True:
        if network.first_failure is not None and not dns_ok(host):
            # network already failing and the provider's name cannot be looked up: don't send anything
            network.failure(host)  # may raise NetworkDownError
            delay = min(60, 5 * 2 ** net_attempt) + rng.uniform(0, 3)
            net_attempt += 1
            print(f"      no network (cannot look up {host}); checking again in {delay:.0f}s")
            time.sleep(delay)
            continue
        wait = budget.wait_seconds()  # may raise DailyQuotaError
        if wait > 0:
            time.sleep(wait)
        stamp = datetime.now(timezone.utc).isoformat()
        start = time.time()
        try:
            out = (call_groq(client, model_id, prompt, gen) if provider == "groq"
                   else call_gemini(client, types, model_id, prompt, gen))
        except Exception as exc:
            status, msg, headers = error_info(exc)
            msg = redact(msg)  # no org/project IDs, emails or keys in logs or on screen
            net_kind = network_error_kind(exc) if status is None else None
            budget.record({"timestamp": stamp, "ok": False, "status": status, "error": msg[:300],
                           "error_type": net_kind or type(exc).__name__,
                           "counts_toward_budget": net_kind != "connection"})
            if net_kind:
                network.failure(host)  # may raise NetworkDownError
                delay = min(60, 5 * 2 ** net_attempt) + rng.uniform(0, 3)
                net_attempt += 1
                print(f"      network {net_kind} ({type(exc).__name__}); retrying in {delay:.0f}s")
                time.sleep(delay)
                continue
            kind = classify_error(status, msg)
            if kind == "billing":
                raise BillingError(f"{model_key}: HTTP {status}: {msg[:300]}")
            if kind == "daily_quota":
                raise DailyQuotaError(f"provider says daily quota reached: {msg[:200]}")
            if kind == "retry":
                if api_retries >= MAX_RETRIES:
                    raise SkipForNowError(f"HTTP {status} after {api_retries} retries: {msg[:150]}")
                delay = retry_after_seconds(msg, headers) or min(120, 4 * 2 ** api_retries)
                delay += rng.uniform(0, 0.25 * delay + 1)  # jitter
                api_retries += 1
                print(f"      HTTP {status} ({type(exc).__name__}); retry {api_retries} in {delay:.0f}s")
                time.sleep(delay)
                continue
            raise FatalAPIError(f"{model_key}: HTTP {status} {type(exc).__name__}: {msg[:300]}")
        network.reset()
        out["latency_s"] = round(time.time() - start, 3)
        out["timestamp"] = stamp
        budget.record({"timestamp": stamp, "ok": True, "total_tokens": out["total_tokens"]})
        return out


# ---------------------------------------------------------------- reporting

def cached_records(model_keys, runs, case_ids):
    for m in model_keys:
        for r in runs:
            for cid in case_ids:
                p = cache_path(m, r, cid)
                if p.exists():
                    yield m, r, cid, json.loads(p.read_text(encoding="utf-8"))


def projection(cfg, model_keys, runs, cases, budgets):
    """Calls still needed per model and how long that takes under the free-tier limits."""
    print("\nProjection for the requested work (cached answers are not repeated):")
    print(f"  {'model':<18}{'done':>6}{'to do':>7}{'RPD':>6}{'used 24h':>9}{'days':>6}  per-call time basis")
    for m in model_keys:
        lim = budgets[m].limits  # per-minute limits already reduced by any pacing_safety_margin
        exp = expected_settings(cfg, m)
        todo = sum(1 for r in runs for c in cases if not check_cached(cache_path(m, r, c["case_id"]), exp))
        done = len(runs) * len(cases) - todo
        rpd = lim.get("requests_per_day") or todo or 1
        left_today = max(0, rpd - budgets[m].calls_today())
        days = 0 if todo == 0 else (1 if todo <= left_today else 1 + math.ceil((todo - left_today) / rpd))
        lat = [rec["latency_s"] for mm, _, _, rec in cached_records([m], runs or [1], [c["case_id"] for c in cases]) if mm == m]
        lat_med = statistics.median(lat) if lat else None
        per_call = max(60 / (lim.get("requests_per_minute") or 60), lat_med or 0)
        tpm = lim.get("tokens_per_minute")
        if tpm:
            per_call = max(per_call, 60 * budgets[m].typical_tokens() / tpm)
        first_day_min = min(todo, left_today) * per_call / 60
        print(f"  {m:<18}{done:>6}{todo:>7}{rpd:>6}{budgets[m].calls_today():>9}{days:>6}  "
              f"~{per_call:.1f}s/call -> ~{first_day_min:.0f} min of calls today"
              + (f" (median latency {lat_med:.1f}s)" if lat_med else ""))
    print("  Models run interleaved, so wall-clock time per day is about the slowest model's minutes, not the sum.")


def summary(model_keys, runs, case_ids):
    rows = list(cached_records(model_keys, runs, case_ids))
    print("\nCached answers for the requested cases:")
    print(f"  {'model':<18}{'answers':>8}{'parse fail':>11}{'med in':>8}{'med out':>8}{'med reason':>11}{'med lat s':>10}")
    for m in model_keys:
        rs = [rec for mm, _, _, rec in rows if mm == m]
        if not rs:
            print(f"  {m:<18}{0:>8}")
            continue
        med = lambda k: statistics.median([r[k] for r in rs if r.get(k) is not None] or [0])
        print(f"  {m:<18}{len(rs):>8}{sum(not r['parse_ok'] for r in rs):>11}{med('input_tokens'):>8.0f}"
              f"{med('output_tokens'):>8.0f}{med('reasoning_tokens'):>11.0f}{med('latency_s'):>10.1f}")


# ---------------------------------------------------------------- main

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models")
    ap.add_argument("--runs", type=int)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--cases")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    gen = cfg["generation"]
    model_keys = args.models.split(",") if args.models else list(cfg["models"])
    for m in model_keys:
        if m not in cfg["models"]:
            raise SystemExit(f"unknown model key {m!r}; choose from {list(cfg['models'])}")
    runs = list(range(1, (args.runs or cfg["runs_per_case"]) + 1))
    cases = load_cases()
    if args.cases:
        wanted = args.cases.split(",")
        cases = [c for c in cases if c["case_id"] in wanted]
        missing = set(wanted) - {c["case_id"] for c in cases}
        if missing:
            raise SystemExit(f"unknown case_ids: {sorted(missing)}")
    elif args.limit:
        cases = cases[:args.limit]
    margins = cfg.get("pacing_safety_margin") or {}
    budgets = {m: Budget(m, cfg["rate_limits"][m], margins.get(m, 1.0)) for m in model_keys}

    print(f"Models: {', '.join(f'{m} ({cfg['models'][m]['model_id']})' for m in model_keys)}")
    print(f"Runs: {runs}   Cases: {len(cases)}   temperature {gen['temperature']}, max_tokens {gen['max_tokens']}, "
          f"seed {SEED}, prompt version {PROMPT_VERSION}")
    try:
        projection(cfg, model_keys, runs, cases, budgets)
    except StaleCacheError as e:
        raise SystemExit(f"\nSTOPPED - {e}")
    if args.dry_run:
        return

    load_env()
    clients, types = {}, None
    if any(cfg["models"][m]["provider"] == "groq" for m in model_keys):
        import groq
        clients["groq"] = groq.Groq(api_key=require_key("GROQ_API_KEY"), max_retries=0)
    if any(cfg["models"][m]["provider"] == "google" for m in model_keys):
        from google import genai
        from google.genai import types
        clients["google"] = genai.Client(api_key=require_key("GEMINI_API_KEY"))

    rng = random.Random(SEED)
    network = NetworkMonitor()
    stopped = {}  # model_key -> reason it stopped for today
    skipped = []  # calls skipped this session after repeated 429/5xx; retried on the next run
    made = {m: 0 for m in model_keys}
    total = len(runs) * len(cases) * len(model_keys)
    step = 0
    try:
        for run in runs:
            for case in cases:
                prompt = build_prompt(case)
                for m in model_keys:
                    step += 1
                    path = cache_path(m, run, case["case_id"])
                    if m in stopped or check_cached(path, expected_settings(cfg, m)):
                        continue
                    provider, model_id = cfg["models"][m]["provider"], cfg["models"][m]["model_id"]
                    try:
                        out = call_with_retries(m, provider, clients[provider], types, model_id, prompt,
                                                gen, budgets[m], rng, network)
                    except DailyQuotaError as e:
                        stopped[m] = str(e)
                        print(f"  [{m}] daily budget reached: {e}. Stopping this model for today.")
                        continue
                    except SkipForNowError as e:
                        skipped.append(f"run{run} {m} {case['case_id']}")
                        print(f"  [{m}] skipping {case['case_id']} for now ({e}); it will be retried next run.")
                        continue
                    parsed, ok, err = parse_reply(out["raw_text"])
                    record = {"case_id": case["case_id"], "model_key": m, "model_id": model_id, "run": run,
                              "temperature": gen["temperature"], "max_tokens": gen["max_tokens"], "seed": SEED,
                              "prompt_version": PROMPT_VERSION, "raw_text": out["raw_text"],
                              "parsed": parsed, "parse_ok": ok, "parse_error": err,
                              "decision": parsed["decision"] if ok else None,
                              **{k: out[k] for k in ("input_tokens", "output_tokens", "reasoning_tokens",
                                                     "total_tokens", "latency_s", "timestamp", "finish_reason",
                                                     "reasoning_text")}}
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
                    made[m] += 1
                    print(f"  [{step}/{total}] run{run} {m:<17} {case['case_id']}  "
                          f"{(record['decision'] or 'PARSE FAIL'):<11} tokens {out['input_tokens']}/"
                          f"{out['output_tokens']} (reasoning {out['reasoning_tokens']})  {out['latency_s']:.1f}s")
    except BillingError as e:
        print(f"\nSTOPPED - billing/payment error, not retried: {e}")
        summary(model_keys, runs, [c["case_id"] for c in cases])
        sys.exit(2)
    except NetworkDownError as e:
        print(f"\nSTOPPED - Network unavailable ({e}).")
        print("Check your internet connection and rerun the same command: python src/run_models.py")
        print("Finished answers are saved. Attempts that never reached the server did not use the daily budget.")
        print(f"\nNew calls this session: {made}")
        summary(model_keys, runs, [c["case_id"] for c in cases])
        sys.exit(4)
    except FatalAPIError as e:
        print(f"\nSTOPPED - unexpected API error that retrying cannot fix: {e}")
        print("Finished answers are saved. Fix the cause (or tell Claude) and rerun the same command.")
        summary(model_keys, runs, [c["case_id"] for c in cases])
        sys.exit(5)
    except StaleCacheError as e:
        raise SystemExit(f"\nSTOPPED - {e}")
    except KeyboardInterrupt:
        print("\nInterrupted. Finished answers are cached; run the same command to resume.")

    print(f"\nNew calls this session: {made}")
    if skipped:
        print(f"Skipped for now after repeated 429/5xx errors (retried next run): {', '.join(skipped)}")
    summary(model_keys, runs, [c["case_id"] for c in cases])
    if stopped:
        print("\nSome models hit their daily budget. Resume with the same command after:")
        for m in stopped:
            print(f"  {m}: {budgets[m].resume_time():%Y-%m-%d %H:%M %Z}")
    projection(cfg, model_keys, runs, cases, budgets)


if __name__ == "__main__":
    main()
