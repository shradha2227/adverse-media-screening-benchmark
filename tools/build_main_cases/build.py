"""Build data/cases_main.jsonl from the master case sources part_a.py ... part_d.py in this folder.

The part_*.py files are the MASTER COPY of the 120 Claude-written cases. To fix a case (e.g. in Step 2),
edit the part file, log the fix in data/label_fixes.md, then rebuild. Do not hand-edit cases_main.jsonl.

What it does
- Fills {age} / {cust_age} from the customer's date of birth and the article date.
- Checks: body 80-120 words; every "(same age)" claim in the evidence equals the customer's real age;
  for those same-age cases, the article contains a date of birth that differs from the customer's
  and gives the same age at the article date.
- Shuffles with seed 42 and numbers the cases CL-001 ... CL-120. The same parts always give the same IDs.
- Writes nothing if any check fails.

Run (from the project folder):  python tools/build_main_cases/build.py
"""
import json
import random
import re
import sys
import importlib.util
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "data" / "cases_main.jsonl"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def age_at(dob, on):
    b, d = date.fromisoformat(dob), date.fromisoformat(on)
    return d.year - b.year - ((d.month, d.day) < (b.month, b.day))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cases = []
    for p in "abcd":
        spec = importlib.util.spec_from_file_location(f"part_{p}", HERE / f"part_{p}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cases += mod.CASES

    out, problems, dob_checks = [], [], []
    for c in cases:
        f = [x.strip() for x in c["cust"].split("|")]
        assert len(f) == 6, c["cust"]
        a = age_at(f[1], c["date"])
        fill = lambda s: s.replace("{age}", str(a)).replace("{cust_age}", str(a))
        body, ev = fill(c["body"]), fill(c["ev"])

        wc = len(body.split())
        if not 80 <= wc <= 120:
            problems.append(f"{f[0]}: {wc} words")

        m_same = re.search(r"is (\d+) \(same age\)", ev)
        if m_same:
            if int(m_same.group(1)) != a:
                problems.append(f"{f[0]}: same-age claim {m_same.group(1)} != {a}")
            dates = re.findall(rf"\b(\d{{1,2}} (?:{MONTHS}) \d{{4}})\b", body)
            if len(dates) != 1:
                problems.append(f"{f[0]}: expected exactly one full date of birth in the article, found {dates}")
            else:
                alt = datetime.strptime(dates[0], "%d %B %Y").date().isoformat()
                alt_age = age_at(alt, c["date"])
                if alt == f[1]:
                    problems.append(f"{f[0]}: article DOB equals customer DOB")
                if alt_age != a:
                    problems.append(f"{f[0]}: article DOB gives age {alt_age}, customer is {a}")
                sentence = next(s for s in re.split(r"(?<=\.) ", body) if dates[0] in s)
                dob_checks.append(f"{f[0]:<19} customer {f[1]} | article {alt} | ages {a}/{alt_age} | {wc} words\n"
                                  f"{'':<19} \"{sentence}\"")

        out.append({"generator": "claude",
                    "customer": dict(zip(["full_name", "date_of_birth", "nationality", "city", "occupation", "employer"], f)),
                    "article": {"outlet": c["outlet"], "published_date": c["date"], "headline": c["headline"], "body": body},
                    "gold_label": c["label"], "difficulty": c["diff"], "discriminating_evidence": ev})

    print("Same-age NO_MATCH-hard cases (date-of-birth check):")
    print("\n".join(dob_checks))
    print(f"\ncases: {len(out)}   problems: {problems or 'none'}")
    if problems:
        sys.exit(1)
    random.Random(42).shuffle(out)
    with open(OUT, "w", encoding="utf-8") as fh:
        for i, c in enumerate(out, 1):
            fh.write(json.dumps({"case_id": f"CL-{i:03d}", **c}, ensure_ascii=False) + "\n")
    print(f"written {OUT}")


if __name__ == "__main__":
    main()
