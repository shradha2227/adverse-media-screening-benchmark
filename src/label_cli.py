"""Hand-label a fixed random sample of AMSB cases to check the gold labels.

Shows 30 cases (20 from cases_main.jsonl, 10 from cases_gemini.jsonl, chosen with seed 42), one at a time,
WITHOUT the gold label, difficulty or evidence. Type:
    M = MATCH        (article is about this customer and describes financial crime)
    N = NO_MATCH     (article is adverse but about a different person)
    A = NOT_ADVERSE  (article is about this customer but is not adverse)
    Q = quit (answers so far are saved; run again to resume where you stopped)
Answers are saved after every case to data/hand_labels.csv.
When all 30 are done it prints percent agreement (overall and per generator) and lists every
disagreement with the gold label and discriminating_evidence.

Run:
  python src/label_cli.py                # label / resume the 30-case sample, then report
  python src/label_cli.py --report       # only print the report for the answers saved so far
  python src/label_cli.py --case GM-009  # extra check of one case; saved to data/hand_labels_extra.csv,
                                         # NOT counted in the agreement percentage
"""
import argparse
import csv
import json
import random
import sys
import textwrap
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "data" / "cases_main.jsonl"
GEMINI = ROOT / "data" / "cases_gemini.jsonl"
SEED = 42
N_MAIN, N_GEMINI = 20, 10
KEYS = {"M": "MATCH", "N": "NO_MATCH", "A": "NOT_ADVERSE"}
FIELDS = ["case_id", "generator", "hand_label", "labelled_at"]


def read_jsonl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def all_cases():
    return {c["case_id"]: c for c in read_jsonl(MAIN) + read_jsonl(GEMINI)}


def sample_ids():
    """The fixed sample: same seed, same files -> same 30 case_ids in the same order, every run."""
    rng = random.Random(SEED)
    main_ids = sorted(c["case_id"] for c in read_jsonl(MAIN))
    gem_ids = sorted(c["case_id"] for c in read_jsonl(GEMINI))
    chosen = rng.sample(main_ids, N_MAIN) + rng.sample(gem_ids, N_GEMINI)
    rng.shuffle(chosen)  # mix the two generators so you cannot tell which is which by position
    return chosen


def load_answers(path):
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as fh:
        return {row["case_id"]: row for row in csv.DictReader(fh)}


def save_answer(path, case, label):
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"case_id": case["case_id"], "generator": case["generator"], "hand_label": label,
                    "labelled_at": datetime.now().isoformat(timespec="seconds")})


def show_case(case, pos, total):
    cu, a = case["customer"], case["article"]
    wrap = lambda s: textwrap.fill(s, width=90, initial_indent="  ", subsequent_indent="  ")
    print("\n" + "=" * 90)
    print(f"Case {pos} of {total}")  # case_id hidden: its CL-/GM- prefix would reveal the generator
    print("-" * 90)
    print("CUSTOMER")
    print(f"  Name:         {cu['full_name']}")
    print(f"  Born:         {cu['date_of_birth']}")
    print(f"  Nationality:  {cu['nationality']}")
    print(f"  City:         {cu['city']}")
    print(f"  Occupation:   {cu['occupation']}")
    print(f"  Employer:     {cu['employer']}")
    print("ARTICLE")
    print(f"  {a['outlet']}, {a['published_date']}")
    print(wrap(a["headline"].upper()))
    print()
    print(wrap(a["body"]))
    print("-" * 90)


def ask():
    while True:
        ans = input("M = MATCH, N = NO_MATCH, A = NOT_ADVERSE, Q = quit > ").strip().upper()
        if ans in KEYS or ans == "Q":
            return ans
        print("  Please type M, N, A or Q.")


def report(answers, cases, ids):
    done = [i for i in ids if i in answers]
    print("\n" + "=" * 90)
    print(f"REPORT  ({len(done)} of {len(ids)} sample cases labelled)")
    if len(done) < len(ids):
        print("  Not finished yet: percentages below cover only the cases labelled so far.")
    if not done:
        return
    groups = {"overall": done,
              "claude": [i for i in done if cases[i]["generator"] == "claude"],
              "gemini": [i for i in done if cases[i]["generator"] == "gemini"]}
    for name, group in groups.items():
        if group:
            agree = sum(answers[i]["hand_label"] == cases[i]["gold_label"] for i in group)
            print(f"  Agreement {name:<8} {agree:>2} / {len(group):<2} = {100 * agree / len(group):5.1f}%")
    dis = [i for i in done if answers[i]["hand_label"] != cases[i]["gold_label"]]
    print(f"\nDISAGREEMENTS ({len(dis)})")
    for i in dis:
        c = cases[i]
        print(f"\n  {i} ({c['generator']}, {c['difficulty']})  you: {answers[i]['hand_label']}   gold: {c['gold_label']}")
        print(textwrap.fill("evidence: " + c["discriminating_evidence"], width=90,
                            initial_indent="    ", subsequent_indent="    "))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--report", action="store_true", help="only print the report")
    p.add_argument("--case", help="label one extra case (not counted in agreement), e.g. GM-009")
    p.add_argument("--out", default=str(ROOT / "data" / "hand_labels.csv"), help=argparse.SUPPRESS)
    args = p.parse_args()
    cases = all_cases()

    if args.case:
        out = ROOT / "data" / "hand_labels_extra.csv"
        c = cases[args.case]
        show_case(c, 1, 1)
        ans = ask()
        if ans == "Q":
            return
        save_answer(out, c, KEYS[ans])
        print(f"\nYou: {KEYS[ans]}   gold: {c['gold_label']} ({c['difficulty']})  - saved to {out.name}, not counted in agreement")
        print(textwrap.fill("evidence: " + c["discriminating_evidence"], width=90, initial_indent="  ", subsequent_indent="  "))
        return

    out = Path(args.out)
    ids = sample_ids()
    answers = load_answers(out)
    if not args.report:
        todo = [i for i in ids if i not in answers]
        if answers and todo:
            print(f"Resuming: {len(answers)} done, {len(todo)} to go.")
        for i in todo:
            show_case(cases[i], ids.index(i) + 1, len(ids))
            ans = ask()
            if ans == "Q":
                print(f"Saved. {len(load_answers(out))} of {len(ids)} done. Run the same command to resume.")
                return
            save_answer(out, cases[i], KEYS[ans])
        answers = load_answers(out)
    report(answers, cases, ids)


if __name__ == "__main__":
    main()
