"""Validate an AMSB v2 case file (default v2/data/pilot.jsonl) against v2/SCHEMA.md and the frozen v2/LABELING_RULES.md.

Checks
 1. Schema: exactly the schema's fields, allowed values, valid dates; evidence passes rules.validate.
 2. case_id unique and equal to family_id + "-" + variant.
 3. gold_label == derive_label(evidence) for every case.
 4. Article body word count within 250-400.
 5. Families: exactly the 5 pilot variants (base, no_age, no_age+no_employer, diff_city, diff_dob), with the
    customer, outlet, date and headline identical, and each variant giving its planned label and rule
    (5a, 5b, 6, 4, 3). Pilot design: 10 distinct name origins, at least 3 families with a name variant.
 6. Within a family, each variant's article differs from the base only in the changed detail. A word diff per
    variant is printed and checked: no_age deletes only the DOB phrase; no_age+no_employer deletes only the DOB
    and employer phrases; diff_city replaces only the customer's city; diff_dob replaces only DOB date words.
 7. The article text agrees with the evidence:
    - age_dob: every stated age, full DOB ("born [on] D Month YYYY") and birth year ("born in YYYY") found in the
      body is coded with rules.code_age_dob and must give evidence.age_dob; absent also means no "born" at all;
    - employer: agree -> the profile employer appears; absent -> it does not appear (accents/case ignored);
    - city: agree -> the profile city appears; conflict/absent -> it does not appear;
    - occupation: agree -> the profile occupation appears (case ignored);
    - name: exact -> the profile full name appears (accents/case/hyphens ignored); variant -> it does not.
    Not checked from the text: accused, self_contradiction, and the second named person (see the builder).

Run (from the project folder):
  C:\\Python314\\python v2/validate_v2.py                    # validate the pilot
  C:\\Python314\\python v2/validate_v2.py --show P0001       # also print one family in full
Exit code 0 means every check passed.
"""
import argparse
import difflib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rules import LABELS, code_age_dob, derive_label, explain, validate  # noqa: E402

FIELDS = ["case_id", "family_id", "variant", "generator", "name_origin", "customer", "article", "gold_label",
          "case_type", "evidence"]
CUSTOMER_FIELDS = ["full_name", "date_of_birth", "nationality", "city", "occupation", "employer"]
ARTICLE_FIELDS = ["outlet", "published_date", "headline", "body"]
GENERATORS = {"claude", "gemini", "human"}
PLAN = {"base": ("MATCH", "5a"), "no_age": ("MATCH", "5b"), "no_age+no_employer": ("INSUFFICIENT_INFO", "6"),
        "diff_city": ("INSUFFICIENT_INFO", "4"), "diff_dob": ("NO_MATCH", "3")}
WORDS_MIN, WORDS_MAX = 250, 400
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
DOB_RE = re.compile(r"\bborn (?:on )?(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})\b")
BIRTH_YEAR_RE = re.compile(r"\bborn in (\d{4})\b")
AGE_RES = [re.compile(r"\b(\d{1,3})-year-old\b"), re.compile(r"\baged (\d{1,3})\b"),
           re.compile(r"\b[A-Z][\w'’-]*, (\d{1,3}),")]
CONNECTORS = {"(", ")", ",", "born", "on"}
EMPLOYER_CONNECTORS = {"at", "with", "of", "for"}


def norm(s):
    """Lowercase, strip accents, treat hyphens as spaces (for name/employer/city presence checks)."""
    s = s.replace("ı", "i").replace("ł", "l").replace("Ł", "L").replace("ø", "o")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower().replace("-", " "))


def tokens(s):
    return re.findall(r"\w+|[^\w\s]", s)


def text_age_dob(case):
    """Code age_dob from the article body alone, using rules.code_age_dob for every statement found."""
    body = case["article"]["body"]
    dob = date.fromisoformat(case["customer"]["date_of_birth"])
    pub = date.fromisoformat(case["article"]["published_date"])
    results, found = [], []
    for d, m, y in DOB_RE.findall(body):
        stated = date(int(y), MONTHS.index(m) + 1, int(d))
        found.append(f"DOB {stated}")
        results.append(code_age_dob(dob, pub, stated_dob=stated))
    for y in BIRTH_YEAR_RE.findall(body):
        found.append(f"birth year {y}")
        results.append(code_age_dob(dob, pub, stated_birth_year=int(y)))
    for rx in AGE_RES:
        for a in rx.findall(body):
            found.append(f"age {a}")
            results.append(code_age_dob(dob, pub, stated_age=int(a)))
    if not results:
        coded = "absent"
    else:
        coded = "conflict" if "conflict" in results else "agree"
    return coded, found


def check_schema(c):
    errs = []
    if list(c) != FIELDS and set(c) != set(FIELDS):
        errs.append(f"fields {sorted(set(c) ^ set(FIELDS))} wrong")
        return errs
    for f in FIELDS:
        if f not in ("customer", "article", "evidence") and not (isinstance(c[f], str) and c[f]):
            errs.append(f"{f} must be a non-empty string")
    if set(c["customer"]) != set(CUSTOMER_FIELDS):
        errs.append("customer fields wrong")
    if set(c["article"]) != set(ARTICLE_FIELDS):
        errs.append("article fields wrong")
    for where, key in (("customer", "date_of_birth"), ("article", "published_date")):
        try:
            date.fromisoformat(c[where][key])
        except (KeyError, ValueError, TypeError):
            errs.append(f"{where}.{key} is not YYYY-MM-DD")
    if c["generator"] not in GENERATORS:
        errs.append(f"generator {c['generator']!r} not in {sorted(GENERATORS)}")
    if c["gold_label"] not in LABELS:
        errs.append(f"gold_label {c['gold_label']!r} not allowed")
    try:
        validate(c["evidence"])
    except ValueError as e:
        errs.append(str(e))
    return errs


def check_text_vs_evidence(c):
    errs, ev, cust = [], c["evidence"], c["customer"]
    body = c["article"]["body"]
    nbody = norm(body)
    coded, found = text_age_dob(c)
    if coded != ev["age_dob"]:
        errs.append(f"age_dob: evidence {ev['age_dob']}, text gives {coded} ({found or 'nothing stated'})")
    if ev["age_dob"] == "absent" and re.search(r"\bborn\b", body):
        errs.append("age_dob absent but the text contains 'born'")
    emp_in = norm(cust["employer"]) in nbody
    if ev["employer"] == "agree" and cust["employer"] not in body:
        errs.append("employer agree but the profile employer is not in the text")
    if ev["employer"] == "absent" and emp_in:
        errs.append("employer absent but the profile employer appears in the text")
    city_in = norm(cust["city"]) in nbody
    if ev["city"] == "agree" and cust["city"] not in body:
        errs.append("city agree but the profile city is not in the text")
    if ev["city"] in ("conflict", "absent") and city_in:
        errs.append(f"city {ev['city']} but the profile city appears in the text")
    if ev["occupation"] == "agree" and cust["occupation"].lower() not in body.lower():
        errs.append("occupation agree but the profile occupation is not in the text")
    name_in = norm(cust["full_name"]) in nbody
    if ev["name"] == "exact" and not name_in:
        errs.append("name exact but the profile full name is not in the text")
    if ev["name"] == "variant" and name_in:
        errs.append("name variant but the profile full name appears exactly")
    return errs


def word_diff(base, other):
    a, b = tokens(base["article"]["body"]), tokens(other["article"]["body"])
    return [(tag, a[i1:i2], b[j1:j2]) for tag, i1, i2, j1, j2 in
            difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]


def check_diff(base, other, hunks):
    """Check that the variant changes only its detail. Returns a list of errors."""
    v, cust = other["variant"], base["customer"]
    dob = date.fromisoformat(cust["date_of_birth"])
    date_words = {str(dob.day), MONTHS[dob.month - 1], str(dob.year)}
    deleted = [t for _, a, _ in hunks for t in a]
    inserted = [t for _, _, b in hunks for t in b]
    tags = {tag for tag, _, _ in hunks}
    if not hunks:
        return ["no difference from base"]
    if v == "no_age":
        bad = set(deleted) - CONNECTORS - date_words
        if tags != {"delete"} or bad or str(dob.year) not in deleted:
            return [f"no_age must delete only the DOB phrase (tags {sorted(tags)}, unexpected {sorted(bad)})"]
    elif v == "no_age+no_employer":
        emp = set(tokens(cust["employer"]))
        bad = set(deleted) - CONNECTORS - date_words - emp - EMPLOYER_CONNECTORS
        if tags != {"delete"} or bad or not emp <= set(deleted) or str(dob.year) not in deleted:
            return [f"no_age+no_employer must delete only the DOB and employer phrases "
                    f"(tags {sorted(tags)}, unexpected {sorted(bad)})"]
    elif v == "diff_city":
        city = tokens(cust["city"])
        n_city = len(re.findall(re.escape(cust["city"]), base["article"]["body"]))
        news = {tuple(b) for _, _, b in hunks}
        if (tags != {"replace"} or any(a != city for _, a, _ in hunks) or len(news) != 1
                or len(hunks) != n_city):
            return [f"diff_city must replace every '{cust['city']}' (x{n_city}) with one other city, nothing else"]
    elif v == "diff_dob":
        date_like = set(MONTHS) | {t for t in inserted if t.isdigit()}
        if tags != {"replace"} or set(deleted) - date_words or set(inserted) - date_like:
            return ["diff_dob must replace only date words of the DOB"]
    return []


def show_family(cases):
    for c in cases:
        label, rule = explain(c["evidence"])
        print("=" * 100)
        print(f"{c['case_id']}   variant {c['variant']}   case_type {c['case_type']}   "
              f"gold_label {c['gold_label']} (rule {rule})")
        print(f"customer: {json.dumps(c['customer'], ensure_ascii=False)}")
        print(f"evidence: {json.dumps(c['evidence'])}")
        a = c["article"]
        print(f"article:  {a['outlet']} | {a['published_date']} | {a['headline']}")
        print(f"body ({len(a['body'].split())} words):\n{a['body']}")
    print("=" * 100)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default=str(HERE / "data" / "pilot.jsonl"))
    ap.add_argument("--show", help="print this family in full, e.g. P0001")
    args = ap.parse_args()

    cases = [json.loads(line) for line in open(args.path, encoding="utf-8") if line.strip()]
    print(f"File: {args.path}\nCases: {len(cases)}\n")
    failures = 0

    def report(name, errs_by_case):
        nonlocal failures
        bad = {k: v for k, v in errs_by_case.items() if v}
        failures += len(bad)
        print(f"  {'PASS' if not bad else 'FAIL'}  {name}" + ("" if not bad else f": {len(bad)} case(s)"))
        for k, v in bad.items():
            for e in v:
                print(f"        {k}: {e}")

    print("Checks:")
    report("schema (fields, values, dates, evidence)", {c.get("case_id", "?"): check_schema(c) for c in cases})
    ids = Counter(c["case_id"] for c in cases)
    report("case_id unique and = family_id-variant",
           {c["case_id"]: (["duplicate id"] if ids[c["case_id"]] > 1 else [])
            + ([] if c["case_id"] == f"{c['family_id']}-{c['variant']}" else ["id != family_id-variant"])
            for c in cases})
    report("gold_label == derive_label(evidence)",
           {c["case_id"]: ([] if c["gold_label"] == derive_label(c["evidence"])
                           else [f"gold {c['gold_label']}, derived {derive_label(c['evidence'])}"]) for c in cases})
    wc = {c["case_id"]: len(c["article"]["body"].split()) for c in cases}
    report(f"body word count {WORDS_MIN}-{WORDS_MAX} (min {min(wc.values())}, max {max(wc.values())})",
           {k: ([] if WORDS_MIN <= n <= WORDS_MAX else [f"{n} words"]) for k, n in wc.items()})

    fams = defaultdict(dict)
    for c in cases:
        fams[c["family_id"]][c["variant"]] = c
    fam_errs = {}
    for fid, vs in fams.items():
        e = []
        if set(vs) != set(PLAN) or sum(1 for c in cases if c["family_id"] == fid) != 5:
            e.append(f"variants {sorted(vs)}; expected the 5 pilot variants once each")
        for key in ("customer", "name_origin"):
            if len({json.dumps(c[key], sort_keys=True, ensure_ascii=False) for c in vs.values()}) != 1:
                e.append(f"{key} differs across variants")
        for key in ("outlet", "published_date", "headline"):
            if len({c["article"][key] for c in vs.values()}) != 1:
                e.append(f"article.{key} differs across variants")
        for v, c in vs.items():
            if v in PLAN and explain(c["evidence"]) != PLAN[v]:
                e.append(f"{v}: gives {explain(c['evidence'])}, planned {PLAN[v]}")
        fam_errs[fid] = e
    report(f"families: 5 variants each, shared profile/outlet/date/headline, planned label+rule ({len(fams)} families)",
           fam_errs)
    origins = {vs["base"]["name_origin"] for vs in fams.values() if "base" in vs}
    n_variant = sum(1 for vs in fams.values() if "base" in vs and vs["base"]["evidence"]["name"] == "variant")
    report(f"pilot design: name origins distinct ({len(origins)} for {len(fams)} families), "
           f"name-variant families >= 3 ({n_variant})",
           {"design": ([] if len(origins) == len(fams) == 10 else ["need 10 families, 10 distinct origins"])
            + ([] if n_variant >= 3 else ["fewer than 3 name-variant families"])})
    report("article text agrees with evidence (age/DOB via code_age_dob, employer, city, occupation, name)",
           {c["case_id"]: check_text_vs_evidence(c) for c in cases})

    print("\nWord diff of each variant against its family's base (- removed, + added):")
    diff_errs = {}
    for fid in sorted(fams):
        base = fams[fid].get("base")
        if base is None:
            continue
        for v in ("no_age", "no_age+no_employer", "diff_city", "diff_dob"):
            if v not in fams[fid]:
                continue
            hunks = word_diff(base, fams[fid][v])
            shown = "  ".join((f"-[{' '.join(a)}]" if a else "") + (f"+[{' '.join(b)}]" if b else "")
                              for _, a, b in hunks)
            errs = check_diff(base, fams[fid][v], hunks)
            diff_errs[f"{fid}-{v}"] = errs
            print(f"  {'ok  ' if not errs else 'BAD '}{fid}-{v:<19} {shown}")
    print()
    report("articles differ from base only in the changed detail", diff_errs)

    print("\nLabel counts:")
    for l in LABELS:
        print(f"  {l:<18} {sum(1 for c in cases if c['gold_label'] == l):>3}")
    print("By variant (label and rule derived from evidence):")
    for v in PLAN:
        got = Counter("{} ({})".format(*explain(c["evidence"])) for c in cases if c["variant"] == v)
        print(f"  {v:<19} " + ", ".join(f"{k} x{n}" for k, n in got.items()))

    print(f"\n{'ALL CHECKS PASSED' if failures == 0 else f'{failures} FAILURE(S)'}")
    if args.show:
        print(f"\nFamily {args.show} in full:")
        show_family([fams[args.show][v] for v in PLAN if v in fams.get(args.show, {})])
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
