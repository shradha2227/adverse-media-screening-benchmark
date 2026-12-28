"""Check v2/rules.py against the 12 worked examples in v2/LABELING_RULES.md.

The examples are read from LABELING_RULES.md itself (each example's `evidence:` and `label:` lines), so the
document and the code cannot drift apart unnoticed. Also checks that every label appears at least twice and that
invalid evidence is rejected. Standard library only (no pytest).

Run (from the project folder):  C:\\Python314\\python v2/test_rules.py
Exit code 0 means every check passed.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rules import LABELS, explain  # noqa: E402

EXAMPLE_RE = re.compile(
    r"^### Example (\d+): (.+?)$.*?^- evidence: `(\{.*?\})`\s*$\s*^- label: `([A-Z_]+)` \(rule: (\w+)\)",
    re.M | re.S)


def load_examples():
    text = (HERE / "LABELING_RULES.md").read_text(encoding="utf-8")
    return [(int(n), title, json.loads(ev), label, rule) for n, title, ev, label, rule in EXAMPLE_RE.findall(text)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    failures = 0
    examples = load_examples()
    print(f"Worked examples found in LABELING_RULES.md: {len(examples)}")
    if [n for n, *_ in examples] != list(range(1, 13)):
        print(f"  FAIL: expected examples 1-12 in order, found {[n for n, *_ in examples]}")
        failures += 1

    for n, title, ev, want_label, want_rule in examples:
        got_label, got_rule = explain(ev)
        ok = (got_label, got_rule) == (want_label, want_rule)
        failures += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  Example {n:>2}: {title:<62} "
              f"documented {want_label} (rule {want_rule})  derived {got_label} (rule {got_rule})")

    counts = Counter(label for *_, label, _ in examples)
    print("\nExamples per label: " + ", ".join(f"{l} {counts[l]}" for l in LABELS))
    short = [l for l in LABELS if counts[l] < 2]
    if short:
        print(f"  FAIL: fewer than 2 examples for {short}")
        failures += 1
    else:
        print("  PASS  every label has at least 2 examples")

    print("\nInvalid evidence is rejected:")
    good = examples[0][2]
    bad_cases = {
        "missing field": {k: v for k, v in good.items() if k != "city"},
        "unexpected field": {**good, "nationality": "agree"},
        "bad value": {**good, "age_dob": "maybe"},
    }
    for what, bad in bad_cases.items():
        try:
            explain(bad)
            print(f"  FAIL  {what}: accepted")
            failures += 1
        except ValueError:
            print(f"  PASS  {what}: rejected")

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} CHECK(S) FAILED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
