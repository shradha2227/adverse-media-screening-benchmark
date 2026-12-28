"""AMSB v2, Phase A: three rule-based baselines on the v1 data, compared with the v1 LLMs' run-1 answers.

Reads data/cases_main.jsonl + data/cases_gemini.jsonl (the 150 v1 cases) and the cached v1 answers in results/raw/.
Makes no API calls. Uses only the Python standard library (difflib, unicodedata, re) plus pandas/numpy, and reuses
the metric and bootstrap functions of src/analyze.py (imported, not changed) so every number is computed the same
way as in v1.

The baselines (none of them can say NOT_ADVERSE: they always answer MATCH or NO_MATCH, so all 25 NOT_ADVERSE
cases are wrong for every baseline by construction):
  name_only               the customer's name fuzzy-matches a name in the article        -> MATCH, else NO_MATCH
  name_plus_dob           name matches AND the article's age / date of birth agrees      -> MATCH
                          (a conflicting age/DOB, a missing age/DOB, or no name match    -> NO_MATCH)
  name_dob_employer_city  as name_plus_dob, AND the customer's city AND employer are
                          both found in the article                                      -> MATCH, else NO_MATCH

Metrics (same definitions as v1): accuracy, macro-F1 over the 3 labels, MATCH recall, NO_MATCH-hard
false-positive rate, accuracy by case type (gold label x difficulty), each with a 95% bootstrap CI
(1,000 resamples over cases, seed 42; the same resamples for every system).

Outputs: v2/results/baselines.csv (every metric, long format, like results/metrics.csv) and
         v2/results/baseline_predictions.csv (one row per case: each baseline's answer and the evidence it used).

Run (from the project folder):  python v2/baselines.py
"""
import json
import re
import sys
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import analyze as v1  # noqa: E402  (v1 loader, metrics and bootstrap; read-only use)

OUT = ROOT / "v2" / "results"
BASELINES = ["name_only", "name_plus_dob", "name_dob_employer_city"]
LLM_NAMES = v1.MODEL_NAMES

# FUZZY THRESHOLD, fixed before any baseline was run and never tuned on the results:
# 0.85 on difflib's SequenceMatcher ratio is a conventional cut-off for "near-identical strings". It tolerates
# small spelling, accent, hyphen and apostrophe differences (e.g. "Al-Mansoori" vs "Al Mansoori") but rejects
# nicknames, initials and dropped name parts, which is exactly what a plain string-matching screen cannot handle.
# The same threshold is used for employer names.
THRESHOLD = 0.85

# Legal-form words dropped from employer names before matching (articles rarely print them).
LEGAL_FORMS = {"ltd", "limited", "llc", "llp", "inc", "plc", "gmbh", "ag", "sa", "sas", "sarl", "srl", "spa",
               "bv", "nv", "oy", "oyj", "ab", "asa", "as", "kft", "sro", "pty", "pvt", "jsc", "pjsc", "ooo",
               "kk", "co", "corp", "sl", "sae", "lda", "doo", "ad", "eood", "zrt", "nyrt", "tbk", "bhd", "sdn"}

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"], start=1)}
MONTH_RE = "(" + "|".join(list(MONTHS) + [m[:3] for m in MONTHS] + ["sept"]) + r")\.?"
BORN_RE = r"(?:born|date of birth|birth date|b\.)"


# ---------------------------------------------------------------- text helpers

def strip_accents(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


def tokens(text):
    """Letter tokens with their character offsets; accents removed, lower case. Hyphens/apostrophes split words."""
    return [(strip_accents(m.group()).lower(), m.start()) for m in re.finditer(r"[^\W\d_]+", text)]


def best_window(target_tokens, article_toks):
    """Best SequenceMatcher ratio between the target string and any run of article tokens whose length is
    within one token of the target's. Returns (ratio, character offset of the best run, matched text)."""
    target = " ".join(target_tokens)
    n = len(target_tokens)
    best = (0.0, None, "")
    for k in range(max(1, n - 1), n + 2):
        for i in range(0, len(article_toks) - k + 1):
            cand = " ".join(t for t, _ in article_toks[i:i + k])
            r = SequenceMatcher(None, target, cand).ratio()
            if r > best[0]:
                best = (r, article_toks[i][1], cand)
    return best


def contains_sequence(needle_tokens, article_toks):
    words = [t for t, _ in article_toks]
    k = len(needle_tokens)
    return k > 0 and any(words[i:i + k] == needle_tokens for i in range(len(words) - k + 1))


def age_on(dob, on):
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


# ---------------------------------------------------------------- age / date-of-birth evidence

def birth_mentions(body):
    """All stated ages, full birth dates and birth years in the article, with their character positions."""
    found = {"age": [], "dob": [], "year": []}
    for pat in (r",\s*(\d{1,3})\s*,", r"\b(\d{1,3})-year-old\b", r"\baged?\s+(\d{1,3})\b"):
        for m in re.finditer(pat, body, flags=re.I):
            a = int(m.group(1))
            if 16 <= a <= 100:
                found["age"].append((m.start(), a))
    date_pats = [
        (rf"{BORN_RE}[^.]{{0,25}}?\b(\d{{4}})-(\d{{2}})-(\d{{2}})\b", ("y", "m", "d")),
        (rf"{BORN_RE}[^.]{{0,25}}?\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MONTH_RE}\s*,?\s+(\d{{4}})\b", ("d", "M", "y")),
        (rf"{BORN_RE}[^.]{{0,25}}?\b{MONTH_RE}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", ("M", "d", "y")),
    ]
    for pat, order in date_pats:
        for m in re.finditer(pat, body, flags=re.I):
            parts = dict(zip(order, m.groups()))
            month = int(parts["m"]) if "m" in parts else MONTHS.get(parts["M"].lower().rstrip("."), None)
            if month is None:  # 3-letter abbreviation
                month = next(v for k, v in MONTHS.items() if k.startswith(parts["M"].lower()[:3]))
            try:
                found["dob"].append((m.start(), date(int(parts["y"]), month, int(parts["d"]))))
            except ValueError:
                pass
    for m in re.finditer(rf"{BORN_RE}\s+(?:in\s+)?(\d{{4}})\b", body, flags=re.I):
        found["year"].append((m.start(), int(m.group(1))))
    return found


def dob_status(case, name_pos):
    """'agree', 'conflict' or 'missing', using the age/DOB mentions nearest the matched name.
    Any conflicting check wins over an agreeing one (e.g. same age but a different full date of birth)."""
    body = case["article"]["body"]
    dob = date.fromisoformat(case["customer"]["date_of_birth"])
    published = date.fromisoformat(case["article"]["published_date"])
    found = birth_mentions(body)
    near = lambda items: min(items, key=lambda x: abs(x[0] - (name_pos or 0)))[1] if items else None
    checks = {}
    if (d := near(found["dob"])) is not None:
        checks["dob"] = d == dob
    elif (y := near(found["year"])) is not None:
        checks["year"] = y == dob.year
    if (a := near(found["age"])) is not None:
        checks["age"] = a == age_on(dob, published)
    if not checks:
        return "missing", checks
    return ("conflict" if not all(checks.values()) else "agree"), checks


# ---------------------------------------------------------------- the three baselines

def evidence(case):
    body = case["article"]["body"]
    art = tokens(body)
    cust = case["customer"]
    name_r, name_pos, name_hit = best_window([t for t, _ in tokens(cust["full_name"])], art)
    status, checks = dob_status(case, name_pos)
    city_ok = contains_sequence([t for t, _ in tokens(cust["city"])], art)
    emp_toks = [t for t, _ in tokens(cust["employer"]) if t not in LEGAL_FORMS and len(t) > 1]
    emp_r, _, emp_hit = best_window(emp_toks, art) if emp_toks else (0.0, None, "")
    return {"name_ratio": round(name_r, 3), "name_hit": name_hit, "dob_status": status,
            "dob_checks": ";".join(f"{k}={'ok' if v else 'conflict'}" for k, v in checks.items()) or "none",
            "city_found": city_ok, "employer_ratio": round(emp_r, 3), "employer_hit": emp_hit}


def predict(ev):
    name_ok = ev["name_ratio"] >= THRESHOLD
    emp_ok = ev["employer_ratio"] >= THRESHOLD
    p1 = "MATCH" if name_ok else "NO_MATCH"
    p2 = "MATCH" if name_ok and ev["dob_status"] == "agree" else "NO_MATCH"
    p3 = "MATCH" if p2 == "MATCH" and ev["city_found"] and emp_ok else "NO_MATCH"
    return {"name_only": p1, "name_plus_dob": p2, "name_dob_employer_city": p3}


# ---------------------------------------------------------------- main

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    info, pred, _ = v1.load()                      # 150 cases sorted by case_id; v1 LLM answers (n x 3 runs)
    cases = {}
    for f in ("cases_main.jsonl", "cases_gemini.jsonl"):
        for line in (ROOT / "data" / f).read_text(encoding="utf-8").splitlines():
            if line.strip():
                c = json.loads(line)
                cases[c["case_id"]] = c
    gold = info["gold"].to_numpy()
    n = len(info)
    W = v1.boot_weights(n)                         # same 1,000 resamples (seed 42) as v1
    allc = np.ones(n, dtype=bool)
    hard_nm = ((info["gold"] == "NO_MATCH") & (info["difficulty"] == "hard")).to_numpy()
    types = [(lab, d) for lab in v1.LABELS for d in ("easy", "hard")]

    rows = []
    for cid in info["case_id"]:
        ev = evidence(cases[cid])
        rows.append({"case_id": cid, "generator": cases[cid]["generator"], "gold": cases[cid]["gold_label"],
                     "difficulty": cases[cid]["difficulty"], **predict(ev), **ev})
    preds = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    preds.to_csv(OUT / "baseline_predictions.csv", index=False)

    systems = {b: preds[b].to_numpy(dtype=object)[:, None] for b in BASELINES}
    systems.update({f"{m} (run 1)": pred[m][:, :1] for m in v1.MODELS})

    out = []
    def add(system, subset, metric, pt, lo, hi, k):
        out.append({"system": system, "kind": "baseline" if system in BASELINES else "llm_run1",
                    "subset": subset, "metric": metric, "value": pt, "ci_low": lo, "ci_high": hi, "n_cases": k})

    fpr = lambda p, g, w: v1.fpr_nomatch_hard(p, g, w, hard_nm)
    for s, p in systems.items():
        for metric, fn in (("accuracy", v1.accuracy), ("macro_f1", v1.macro_f1),
                           ("match_recall", v1.match_recall), ("nomatch_hard_fpr", fpr)):
            pt, lo, hi, _ = v1.with_ci(fn, p, gold, allc, W)
            k = {"match_recall": int((gold == "MATCH").sum()), "nomatch_hard_fpr": int(hard_nm.sum())}.get(metric, n)
            add(s, "all", metric, pt, lo, hi, k)
        for lab, d in types:
            mask = ((info["gold"] == lab) & (info["difficulty"] == d)).to_numpy()
            pt, lo, hi, _ = v1.with_ci(v1.accuracy, p, gold, mask, W)
            add(s, f"{lab}-{d}", "accuracy", pt, lo, hi, int(mask.sum()))
    res = pd.DataFrame(out)
    res.to_csv(OUT / "baselines.csv", index=False, float_format="%.6f")

    # ------------------------------------------------------------ printing
    pc = lambda v: "n/a" if pd.isna(v) else f"{100 * v:.1f}%"
    ci = lambda r: f"{pc(r.value)} [{pc(r.ci_low)}, {pc(r.ci_high)}]"
    get = lambda s, sub, met: res[(res.system == s) & (res.subset == sub) & (res.metric == met)].iloc[0]

    print(f"AMSB v2 Phase A: rule-based baselines on the 150 v1 cases. No API calls.")
    print(f"Fuzzy-name threshold: {THRESHOLD} (difflib ratio; fixed in a code comment before running, not tuned).")
    print("NOTE: no baseline tries to detect NOT_ADVERSE. They only ever answer MATCH or NO_MATCH, so all 25")
    print("      NOT_ADVERSE cases are wrong for every baseline by construction.")
    print("Rule for a missing age/DOB in name_plus_dob and name_dob_employer_city: no agreeing age/DOB -> NO_MATCH.")
    print(f"Bootstrap: {v1.N_BOOT} resamples over cases, seed {v1.SEED}; same resamples for every system.")
    print("LLM rows: run 1 of the cached v1 answers in results/raw/ (1 answer per case).")

    print("\n=== Evidence the rules found (150 cases) ===")
    print(f"  name ratio >= {THRESHOLD}: {int((preds.name_ratio >= THRESHOLD).sum())} cases")
    print(f"  age/DOB status: " + ", ".join(f"{k} {v}" for k, v in preds.dob_status.value_counts().items()))
    print(f"  city found: {int(preds.city_found.sum())}   employer ratio >= {THRESHOLD}: "
          f"{int((preds.employer_ratio >= THRESHOLD).sum())}")

    print("\n=== Overall (95% bootstrap CIs) ===")
    hdr = f"  {'system':<26}{'accuracy':<26}{'macro-F1':<24}{'MATCH recall':<26}NO_MATCH-hard FPR"
    print(hdr)
    for s in systems:
        a, f, mr, fp = (get(s, "all", m) for m in ("accuracy", "macro_f1", "match_recall", "nomatch_hard_fpr"))
        f1 = f"{f.value:.3f} [{f.ci_low:.3f}, {f.ci_high:.3f}]"
        print(f"  {s:<26}{ci(a):<26}{f1:<24}{ci(mr):<26}{ci(fp)}")

    print("\n=== Accuracy by case type (gold label - difficulty; 95% bootstrap CIs) ===")
    for lab, d in types:
        k = int(get(BASELINES[0], f"{lab}-{d}", "accuracy").n_cases)
        print(f"  {lab}-{d} ({k} cases)")
        for s in systems:
            print(f"    {s:<26}{ci(get(s, f'{lab}-{d}', 'accuracy'))}")

    print("\n=== Check: LLM run-1 accuracy here vs results/metrics.csv (variance, run1) ===")
    m = pd.read_csv(ROOT / "results" / "metrics.csv")
    for mk in v1.MODELS:
        ref = m[(m.section == "variance") & (m.model == mk) & (m.subset == "run1")].value.iloc[0]
        here = get(f"{mk} (run 1)", "all", "accuracy").value
        print(f"  {mk:<20} here {pc(here)}   metrics.csv {pc(ref)}   {'same' if abs(here - ref) < 5e-6 else 'DIFFERENT'}")  # metrics.csv keeps 6 decimals

    print("\n=== Cases each baseline gets wrong, by case type ===")
    for b in BASELINES:
        wrong = preds[preds[b] != preds.gold]
        print(f"\n--- {b}: {len(wrong)} wrong of {n}")
        for lab, d in types:
            w = wrong[(wrong.gold == lab) & (wrong.difficulty == d)]
            if w.empty:
                continue
            print(f"  {lab}-{d}: {len(w)} wrong")
            if lab == "NOT_ADVERSE":
                print(f"    (never predicted) {', '.join(w.case_id)}")
                continue
            for _, r in w.iterrows():
                print(f"    {r.case_id} -> {r[b]:<9} name {r.name_ratio:.2f} '{r.name_hit}' | age/DOB {r.dob_status}"
                      f" ({r.dob_checks}) | city {'yes' if r.city_found else 'no'} | employer {r.employer_ratio:.2f}")

    print(f"\nSaved {(OUT / 'baselines.csv').relative_to(ROOT)} ({len(res)} rows) and "
          f"{(OUT / 'baseline_predictions.csv').relative_to(ROOT)} ({len(preds)} rows).")


if __name__ == "__main__":
    main()
