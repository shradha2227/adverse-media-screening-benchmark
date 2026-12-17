"""Ask Gemini (the generator model in config.yaml) for 30 extra AMSB cases.

Writes data/cases_gemini.jsonl (generator "gemini", case_ids GM-001 ...).
Target mix: MATCH-easy 8, MATCH-hard 4, NO_MATCH-easy 6, NO_MATCH-hard 7, NOT_ADVERSE easy 3 / hard 2.

How it works
- Asks for a few cases of one label/difficulty per call (so 30 cases need about 8 calls).
- Each returned case is checked with the same rules as validate.py; bad cases are dropped, never repaired.
- Bad JSON or missing cases -> the batch is asked again (up to 3 attempts per batch).
- Resumable: cases already in the file are counted, and only the missing ones are requested.
- Rate limits from config.yaml: waits 60/RPM seconds between calls and never makes more than RPD calls
  in any 24 hours (every call is logged with tokens and latency in data/gemini_generation_log.jsonl).
- Errors: billing / payment required -> stop at once. 429 -> retry with backoff + jitter
  (honours the suggested delay). Daily quota used up -> stop and print when to resume.

Run:
  python src/generate_gemini.py --dry-run   # show the plan and the first prompt, no API calls
  python src/generate_gemini.py             # generate (asks no questions; uses quota)
"""
import argparse
import json
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from common import (ROOT, BillingError, DailyQuotaError, classify_error, load_config,
                    load_env, redact, require_key, retry_after_seconds)
from validate import TARGETS, check_case

OUT_PATH = ROOT / "data" / "cases_gemini.jsonl"
LOG_PATH = ROOT / "data" / "gemini_generation_log.jsonl"
MAIN_PATH = ROOT / "data" / "cases_main.jsonl"
TARGET = TARGETS["data/cases_gemini.jsonl"]
BATCH_SIZE = 4          # cases requested per call
MAX_ATTEMPTS = 3        # attempts per batch when JSON is bad or cases fail checks
MAX_RETRIES_429 = 5     # retries for one call on 429 / 5xx
SEED = 42

DEFINITIONS = {
    ("MATCH", "easy"): "The article is about this exact customer (full name plus age or DOB, city and employer/occupation all match) and describes financial crime (fraud, money laundering, sanctions evasion or bribery).",
    ("MATCH", "hard"): "The article is about this customer and describes financial crime, but identifies them only with a nickname, short form, initials, transliteration or partial name, plus enough matching details (age/DOB, city, employer) that the identity is still clearly confirmed.",
    ("NO_MATCH", "easy"): "The article describes financial crime, but by a clearly different person (different name and different details).",
    ("NO_MATCH", "hard"): "The article describes financial crime by someone with the same or near-identical name as the customer, but the article's DOB/age, city or employer clearly proves it is a different person.",
    ("NOT_ADVERSE", "easy"): "The article is clearly about this customer (name, age, city, employer match) and is positive or neutral (award, promotion, opening, charity); no crime is mentioned.",
    ("NOT_ADVERSE", "hard"): "The article is clearly about this customer and mentions financial crime words, but the customer is NOT accused: e.g. they are a victim, investigator, prosecutor, whistleblower, expert witness or were cleared by a routine check.",
}


def build_prompt(label, difficulty, n, avoid_names):
    avoid = ", ".join(sorted(avoid_names)) or "(none)"
    return f"""You are writing synthetic test cases for an adverse media screening benchmark used by bank compliance teams.
Each case has a bank customer profile and a news article. Write {n} cases. All must have gold_label "{label}" and difficulty "{difficulty}".

Definition of this category: {DEFINITIONS[(label, difficulty)]}

Rules:
- Use only FICTIONAL people, companies and news outlets. No real person, real company or real news outlet names. Real cities and countries are fine.
- Vary nationalities, cities, crime types (fraud, money laundering, sanctions evasion, bribery) and writing styles across the {n} cases.
- The article body must be 80 to 120 words (count carefully). Do not include the label in the article.
- The label must be decidable from the profile and article text alone.
- If the article gives an age, it must be consistent (or, for a different person, clearly inconsistent) with date_of_birth at published_date.
- published_date between 2024-01-01 and 2026-11-30. date_of_birth as YYYY-MM-DD.
- Do not reuse any of these customer names: {avoid}

Return ONLY JSON of this exact shape:
{{"cases": [
  {{"customer": {{"full_name": "", "date_of_birth": "YYYY-MM-DD", "nationality": "", "city": "", "occupation": "", "employer": ""}},
    "article": {{"outlet": "", "published_date": "YYYY-MM-DD", "headline": "", "body": ""}},
    "gold_label": "{label}", "difficulty": "{difficulty}",
    "discriminating_evidence": "the specific facts in the text that decide the label"}}
]}}"""


def name_key(name):
    """Normalise a name for duplicate checks: no accents, case or extra spaces ('José  Pérez' == 'jose perez')."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return " ".join(plain.casefold().replace("-", " ").split())


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def calls_in_last_24h():
    now = datetime.now(timezone.utc)
    times = [datetime.fromisoformat(r["timestamp"]) for r in read_jsonl(LOG_PATH)]
    return sorted(t for t in times if now - t < timedelta(hours=24))


def log_call(record):
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def call_gemini(client, types, model_id, prompt, gen_cfg, limits, rng):
    """One API call with rate limiting and 429/5xx retries. Returns (text, usage dict, latency)."""
    from google.genai import errors
    rpm, rpd = limits["requests_per_minute"], limits["requests_per_day"]
    for attempt in range(MAX_RETRIES_429 + 1):
        recent = calls_in_last_24h()
        if rpd and len(recent) >= rpd:
            raise DailyQuotaError(f"local budget: {len(recent)} calls in the last 24h (limit {rpd}). "
                                  f"Resume after {(recent[0] + timedelta(hours=24)).astimezone():%Y-%m-%d %H:%M %Z}.")
        if recent and rpm:
            wait = 60 / rpm - (datetime.now(timezone.utc) - recent[-1]).total_seconds()
            if wait > 0:
                time.sleep(wait)
        start = time.time()
        stamp = datetime.now(timezone.utc).isoformat()
        try:
            resp = client.models.generate_content(
                model=model_id, contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=gen_cfg["temperature"], max_output_tokens=gen_cfg["max_output_tokens"],
                    response_mime_type="application/json", seed=SEED))
        except errors.APIError as e:
            latency = time.time() - start
            msg = redact(getattr(e, "message", "") or e)  # no org/project IDs, emails or keys in logs
            log_call({"timestamp": stamp, "model_id": model_id, "ok": False, "status": e.code,
                      "error": msg[:500], "latency_s": round(latency, 2)})
            kind = classify_error(e.code, msg)
            if kind == "billing":
                raise BillingError(f"HTTP {e.code}: {msg[:300]}")
            if kind == "daily_quota":
                raise DailyQuotaError(f"HTTP {e.code} daily quota: {msg[:300]}. "
                                      f"Resume after {(datetime.now() + timedelta(hours=24)):%Y-%m-%d %H:%M} at the latest.")
            if kind == "retry" and attempt < MAX_RETRIES_429:
                delay = retry_after_seconds(msg) or min(60, 5 * 2 ** attempt)
                delay += rng.uniform(0, 3)  # jitter
                print(f"    HTTP {e.code}, retrying in {delay:.0f}s")
                time.sleep(delay)
                continue
            raise
        latency = time.time() - start
        u = resp.usage_metadata
        usage = {"input_tokens": getattr(u, "prompt_token_count", None),
                 "output_tokens": getattr(u, "candidates_token_count", None),
                 "thinking_tokens": getattr(u, "thoughts_token_count", None)}
        text = resp.text or ""
        log_call({"timestamp": stamp, "model_id": model_id, "ok": True, "latency_s": round(latency, 2),
                  **usage, "raw_text": text})
        return text, usage, latency
    raise RuntimeError("retries exhausted")


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console: allow accented names
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="show the plan and first prompt, make no API calls")
    args = parser.parse_args()

    cfg = load_config()
    model_id = cfg["generator"]["gemini_flash"]["model_id"]
    limits = cfg["rate_limits"]["gemini_flash"]
    gen_cfg = cfg["generator_generation"]
    rng = random.Random(SEED)

    existing = read_jsonl(OUT_PATH)
    have = Counter((c["gold_label"], c["difficulty"]) for c in existing)
    missing = {k: v - have.get(k, 0) for k, v in TARGET["mix"].items() if v - have.get(k, 0) > 0}
    avoid = {c["customer"]["full_name"] for c in existing + read_jsonl(MAIN_PATH)}
    avoid_keys = {name_key(n) for n in avoid}   # duplicates are rejected, not repaired

    planned_calls = sum(-(-n // BATCH_SIZE) for n in missing.values())
    print(f"Generator: {model_id}  (RPM {limits['requests_per_minute']}, RPD {limits['requests_per_day']})")
    print(f"Already in file: {len(existing)} cases. Still needed: {sum(missing.values())} -> {missing}")
    print(f"Planned calls: {planned_calls} (more if a batch must be retried). "
          f"Calls already used in last 24h: {len(calls_in_last_24h())}")
    if not missing:
        print("Nothing to do.")
        return
    if args.dry_run:
        k, n = next(iter(missing.items()))
        print("\n--- first prompt ---\n" + build_prompt(k[0], k[1], min(n, BATCH_SIZE), avoid))
        return

    load_env()
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=require_key("GEMINI_API_KEY"))

    try:
        for (label, diff), need in missing.items():
            attempts, max_attempts = 0, MAX_ATTEMPTS * -(-need // BATCH_SIZE)
            while need > 0 and attempts < max_attempts:
                attempts += 1
                n = min(need, BATCH_SIZE)
                print(f"  {label}-{diff}: asking for {n} (attempt {attempts})")
                text, usage, latency = call_gemini(client, types, model_id, build_prompt(label, diff, n, avoid),
                                                   gen_cfg, limits, rng)
                print(f"    tokens in/out/thinking: {usage['input_tokens']}/{usage['output_tokens']}/"
                      f"{usage['thinking_tokens']}, latency {latency:.1f}s")
                try:
                    cases = json.loads(text)["cases"]
                    assert isinstance(cases, list)
                except Exception as e:
                    print(f"    bad JSON ({type(e).__name__}); will ask again")
                    continue
                kept = 0
                for c in cases[:n]:
                    if not isinstance(c, dict):
                        continue
                    c = {"case_id": f"GM-{len(existing) + 1:03d}", "generator": "gemini", **c}
                    problems = check_case(c, TARGET)
                    if c.get("gold_label") != label or c.get("difficulty") != diff:
                        problems.append("wrong label/difficulty")
                    if name_key((c.get("customer") or {}).get("full_name", "")) in avoid_keys:
                        problems.append("customer name already used in cases_main.jsonl or cases_gemini.jsonl")
                    if problems:
                        print(f"    dropped one case: {'; '.join(problems)}")
                        continue
                    existing.append(c)
                    avoid.add(c["customer"]["full_name"])
                    avoid_keys.add(name_key(c["customer"]["full_name"]))
                    with open(OUT_PATH, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps(c, ensure_ascii=False) + "\n")
                    kept += 1
                need -= kept
                print(f"    kept {kept}; still need {need} for {label}-{diff}")
            if need > 0:
                print(f"  WARNING: gave up on {need} {label}-{diff} case(s) after {attempts} attempts")
    except BillingError as e:
        print(f"\nSTOPPED - billing/payment error, not retried: {e}")
        sys.exit(2)
    except DailyQuotaError as e:
        print(f"\nSTOPPED - daily quota: {e}\nRe-run the same command later; finished cases are kept.")
        sys.exit(3)

    print(f"\nDone: {len(existing)} cases in {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
