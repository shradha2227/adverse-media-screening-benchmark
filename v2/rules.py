"""AMSB v2 frozen labeling rules: derive a case's gold label from its structured evidence.

This implements v2/LABELING_RULES.md (amended and frozen 2026-12-27) exactly, rule by rule, in the documented
order (the first rule that fires decides). The evidence fields and their allowed values are defined in v2/SCHEMA.md.

Use:
    from rules import derive_label, explain, code_age_dob
    derive_label(evidence)  -> "MATCH" | "NO_MATCH" | "NOT_ADVERSE" | "INSUFFICIENT_INFO"
    explain(evidence)       -> (label, rule)   where rule is "1", "2", "3", "4", "5a", "5b" or "6"
    code_age_dob(...)       -> "agree" | "conflict" | "absent"   (how evidence.age_dob is coded)
"""
from datetime import date

ALLOWED = {
    "accused": {"yes", "no"},
    "self_contradiction": {"yes", "no"},
    "name": {"exact", "variant", "different"},
    "age_dob": {"agree", "conflict", "absent"},
    "employer": {"agree", "conflict", "absent"},
    "city": {"agree", "conflict", "absent"},
    "occupation": {"agree", "conflict", "absent"},
}
LABELS = ("MATCH", "NO_MATCH", "NOT_ADVERSE", "INSUFFICIENT_INFO")
DETAIL_FIELDS = ("age_dob", "employer", "city", "occupation")
AGE_TOLERANCE_YEARS = 1  # applies to stated ages only; a stated DOB or birth year has no tolerance


def validate(evidence):
    """Raise ValueError unless evidence has exactly the schema's fields, each with an allowed value."""
    if not isinstance(evidence, dict):
        raise ValueError("evidence must be an object")
    missing = set(ALLOWED) - set(evidence)
    extra = set(evidence) - set(ALLOWED)
    if missing or extra:
        raise ValueError(f"evidence fields wrong: missing {sorted(missing)}, unexpected {sorted(extra)}")
    for field, allowed in ALLOWED.items():
        if evidence[field] not in allowed:
            raise ValueError(f"evidence.{field} = {evidence[field]!r}; allowed: {sorted(allowed)}")


def age_on(dob, on):
    """Whole years of age on a given date."""
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def code_age_dob(profile_dob, published, stated_age=None, stated_dob=None, stated_birth_year=None):
    """Code evidence.age_dob from what the article states about the person.

    profile_dob, published, stated_dob: datetime.date; stated_age, stated_birth_year: int or None.
    - stated age: agrees if within AGE_TOLERANCE_YEARS of the profile's age on the publication date;
    - stated full date of birth: must equal the profile's exactly (no tolerance);
    - stated year of birth: must equal the profile's birth year exactly (no tolerance).
    Any conflicting statement makes the result 'conflict'; nothing stated gives 'absent'.
    """
    checks = []
    if stated_age is not None:
        checks.append(abs(stated_age - age_on(profile_dob, published)) <= AGE_TOLERANCE_YEARS)
    if stated_dob is not None:
        checks.append(stated_dob == profile_dob)
    if stated_birth_year is not None:
        checks.append(stated_birth_year == profile_dob.year)
    if not checks:
        return "absent"
    return "agree" if all(checks) else "conflict"


def explain(evidence):
    """Return (label, rule) for one case's evidence, following LABELING_RULES.md in order."""
    validate(evidence)
    e = evidence

    # Rule 1: the person bearing the customer's name is not accused -> NOT_ADVERSE (no identity check).
    if e["accused"] == "no":
        return "NOT_ADVERSE", "1"

    # Rule 2: the article contradicts itself about that person -> INSUFFICIENT_INFO.
    if e["self_contradiction"] == "yes":
        return "INSUFFICIENT_INFO", "2"

    # Rule 3: any clear conflict -> NO_MATCH.
    #   the name is different (neither exact nor a known variant; an alias stated in the article is a variant);
    #   a stated age more than 1 year off, or a stated DOB / birth year that differs (coded age_dob = conflict);
    #   a different employer at the same time (employer = conflict);
    #   a different city AND a different occupation.
    if (e["name"] == "different"
            or e["age_dob"] == "conflict"
            or e["employer"] == "conflict"
            or (e["city"] == "conflict" and e["occupation"] == "conflict")):
        return "NO_MATCH", "3"

    # Rule 4: mixed evidence is escalated: any detail that still conflicts (a different city alone, or a
    # different occupation alone) -> INSUFFICIENT_INFO.
    if any(e[f] == "conflict" for f in DETAIL_FIELDS):
        return "INSUFFICIENT_INFO", "4"

    # Rule 5: compatible name, nothing conflicts, and (a) or (b) -> MATCH.
    name_compatible = e["name"] in ("exact", "variant")
    nothing_conflicts = all(e[f] != "conflict" for f in DETAIL_FIELDS)  # guaranteed by rules 3-4; kept as written
    if name_compatible and nothing_conflicts:
        # (a) age/DOB agrees AND at least one of employer, city, occupation agrees
        if e["age_dob"] == "agree" and any(e[f] == "agree" for f in ("employer", "city", "occupation")):
            return "MATCH", "5a"
        # (b) no age/DOB AND employer agrees AND (city OR occupation) agrees
        if (e["age_dob"] == "absent" and e["employer"] == "agree"
                and (e["city"] == "agree" or e["occupation"] == "agree")):
            return "MATCH", "5b"

    # Rule 6: otherwise -> INSUFFICIENT_INFO.
    return "INSUFFICIENT_INFO", "6"


def derive_label(evidence):
    """The gold label for one case's evidence."""
    return explain(evidence)[0]
