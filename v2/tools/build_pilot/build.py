"""Build v2/data/pilot.jsonl (50 cases) from the 10 pilot families in families.py in this folder.

families.py is the MASTER COPY of the pilot. To fix a case, edit families.py and rebuild; do not hand-edit
pilot.jsonl. The output is deterministic: the same families.py always gives the same file, byte for byte.

Each family gives 5 variants (the article text is identical except for the changed detail):
  A  base                full: stated DOB agrees, employer, city, occupation   -> MATCH (rule 5a)
  B  no_age              the DOB phrase removed                               -> MATCH (rule 5b)
  C  no_age+no_employer  the DOB phrase and the employer phrase removed       -> INSUFFICIENT_INFO (rule 6)
  D  diff_city           full, but the customer's city replaced by alt_city   -> INSUFFICIENT_INFO (rule 4)
  E  diff_dob            full, but a different stated full DOB (alt_dob)      -> NO_MATCH (rule 3)
gold_label is always derive_label(evidence) from v2/rules.py; the builder also checks it equals the plan above.
Writes nothing if any check fails. Full checks are in v2/validate_v2.py.

Run (from the project folder):  C:\\Python314\\python v2/tools/build_pilot/build.py
"""
import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent.parent
OUT = V2 / "data" / "pilot.jsonl"
sys.path.insert(0, str(V2))
from rules import explain  # noqa: E402

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
# variant, case_type, which DOB to state (profile/alt/None), employer stated?, which city, evidence changes, plan
VARIANTS = [
    ("base", "A_full", "profile", True, "profile", {}, ("MATCH", "5a")),
    ("no_age", "B_no_age", None, True, "profile", {"age_dob": "absent"}, ("MATCH", "5b")),
    ("no_age+no_employer", "C_no_age_no_employer", None, False, "profile",
     {"age_dob": "absent", "employer": "absent"}, ("INSUFFICIENT_INFO", "6")),
    ("diff_city", "D_different_city", "profile", True, "alt", {"city": "conflict"}, ("INSUFFICIENT_INFO", "4")),
    ("diff_dob", "E_different_dob", "alt", True, "profile", {"age_dob": "conflict"}, ("NO_MATCH", "3")),
]
WORDS_MIN, WORDS_MAX = 250, 400


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def load_families():
    spec = importlib.util.spec_from_file_location("families", HERE / "families.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FAMILIES


def build_case(fam, variant, case_type, dob_which, employer_on, city_which, changes):
    cust = fam["customer"]
    dob = {"profile": cust["date_of_birth"], "alt": fam["alt_dob"], None: None}[dob_which]
    body = (fam["body"]
            .replace("{dob}", fam["dob_phrase"].replace("{d}", long_date(dob)) if dob else "")
            .replace("{employer}", fam["employer_phrase"] if employer_on else "")
            .replace("{city}", cust["city"] if city_which == "profile" else fam["alt_city"]))
    evidence = {"accused": "yes", "self_contradiction": "no", "name": fam["name"], "age_dob": "agree",
                "employer": "agree", "city": "agree", "occupation": "agree", **changes}
    label, _ = explain(evidence)
    return {
        "case_id": f"{fam['family_id']}-{variant}",
        "family_id": fam["family_id"],
        "variant": variant,
        "generator": "claude",
        "name_origin": fam["name_origin"],
        "customer": dict(cust),
        "article": {"outlet": fam["outlet"], "published_date": fam["published_date"],
                    "headline": fam["headline"], "body": body},
        "gold_label": label,
        "case_type": case_type,
        "evidence": evidence,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    families = load_families()
    cases, errors = [], []
    for fam in families:
        if any(s not in fam["body"] for s in ("{dob}", "{employer}", "{city}")):
            errors.append(f"{fam['family_id']}: body is missing a slot")
        for variant, case_type, dob_which, emp, city_which, changes, plan in VARIANTS:
            case = build_case(fam, variant, case_type, dob_which, emp, city_which, changes)
            got = explain(case["evidence"])
            if got != plan:
                errors.append(f"{case['case_id']}: derived {got}, planned {plan}")
            n = len(case["article"]["body"].split())
            if not WORDS_MIN <= n <= WORDS_MAX:
                errors.append(f"{case['case_id']}: body has {n} words (need {WORDS_MIN}-{WORDS_MAX})")
            if "{" in case["article"]["body"]:
                errors.append(f"{case['case_id']}: unfilled slot")
            cases.append(case)
    if errors:
        print("NOT WRITTEN. Errors:\n  " + "\n  ".join(errors))
        sys.exit(1)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} cases from {len(families)} families to {OUT.relative_to(V2.parent)}")
    print(f"  families with a second named person: {sum(1 for f in families if f['second_person'])} "
          f"({', '.join(f['family_id'] for f in families if f['second_person'])})")
    print(f"  families with a name variant in the article: {sum(1 for f in families if f['name'] == 'variant')} "
          f"({', '.join(f['family_id'] for f in families if f['name'] == 'variant')})")
    print(f"  name origins: {len({f['name_origin'] for f in families})} distinct")


if __name__ == "__main__":
    main()
