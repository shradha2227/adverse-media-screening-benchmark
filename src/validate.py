"""Check the AMSB case files and print a label x difficulty counts table.

Checks, for data/cases_main.jsonl and data/cases_gemini.jsonl:
  valid JSON on every line, all fields present, allowed labels and difficulties,
  article body 80-120 words, unique case_ids (across both files), and counts vs the target mix.

Run:  python src/validate.py
Exit code 0 = all checks passed, 1 = at least one problem.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LABELS = {"MATCH", "NO_MATCH", "NOT_ADVERSE"}
DIFFICULTIES = {"easy", "hard"}
TOP_FIELDS = ["case_id", "generator", "customer", "article", "gold_label", "difficulty", "discriminating_evidence"]
CUSTOMER_FIELDS = ["full_name", "date_of_birth", "nationality", "city", "occupation", "employer"]
ARTICLE_FIELDS = ["outlet", "published_date", "headline", "body"]

# Target mix. NOT_ADVERSE easy/hard split is our own choice (the brief gives only the total).
TARGETS = {
    "data/cases_main.jsonl": {"generator": "claude", "prefix": "CL-", "mix": {
        ("MATCH", "easy"): 30, ("MATCH", "hard"): 15,
        ("NO_MATCH", "easy"): 25, ("NO_MATCH", "hard"): 30,
        ("NOT_ADVERSE", "easy"): 10, ("NOT_ADVERSE", "hard"): 10}},
    "data/cases_gemini.jsonl": {"generator": "gemini", "prefix": "GM-", "mix": {
        ("MATCH", "easy"): 8, ("MATCH", "hard"): 4,
        ("NO_MATCH", "easy"): 6, ("NO_MATCH", "hard"): 7,
        ("NOT_ADVERSE", "easy"): 3, ("NOT_ADVERSE", "hard"): 2}},
}


def check_case(case, target):
    """Return a list of problems for one case (empty list = fine)."""
    problems = []
    for f in TOP_FIELDS:
        if f not in case or case[f] in (None, ""):
            problems.append(f"missing field {f}")
    for f in CUSTOMER_FIELDS:
        if not (case.get("customer") or {}).get(f):
            problems.append(f"missing customer.{f}")
    for f in ARTICLE_FIELDS:
        if not (case.get("article") or {}).get(f):
            problems.append(f"missing article.{f}")
    if case.get("gold_label") not in LABELS:
        problems.append(f"bad gold_label {case.get('gold_label')!r}")
    if case.get("difficulty") not in DIFFICULTIES:
        problems.append(f"bad difficulty {case.get('difficulty')!r}")
    if case.get("generator") != target["generator"]:
        problems.append(f"generator should be {target['generator']!r}")
    if not str(case.get("case_id", "")).startswith(target["prefix"]):
        problems.append(f"case_id should start with {target['prefix']}")
    words = len(str((case.get("article") or {}).get("body", "")).split())
    if not 80 <= words <= 120:
        problems.append(f"body has {words} words (need 80-120)")
    return problems


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # Windows console: allow accented names
    all_ok = True
    seen_ids = Counter()
    for rel_path, target in TARGETS.items():
        path = ROOT / rel_path
        print(f"\n=== {rel_path} ===")
        if not path.exists():
            print("  file not found (not generated yet)")
            all_ok = False
            continue
        counts = Counter()
        n_lines = 0
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            n_lines += 1
            try:
                case = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"  line {line_no}: invalid JSON ({e})")
                all_ok = False
                continue
            seen_ids[case.get("case_id")] += 1
            for p in check_case(case, target):
                print(f"  line {line_no} ({case.get('case_id')}): {p}")
                all_ok = False
            counts[(case.get("gold_label"), case.get("difficulty"))] += 1

        print(f"  {n_lines} cases\n")
        print(f"  {'label':<12} {'difficulty':<10} {'count':>5} {'target':>6}")
        for key, want in target["mix"].items():
            got = counts.get(key, 0)
            flag = "" if got == want else "  <-- MISMATCH"
            if got != want:
                all_ok = False
            print(f"  {key[0]:<12} {key[1]:<10} {got:>5} {want:>6}{flag}")
        for key in counts:
            if key not in target["mix"]:
                print(f"  unexpected combination {key}: {counts[key]}")
                all_ok = False

    dupes = [cid for cid, n in seen_ids.items() if n > 1]
    if dupes:
        print(f"\nDuplicate case_ids: {dupes}")
        all_ok = False
    print("\nRESULT:", "all checks passed" if all_ok else "problems found (see above)")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
