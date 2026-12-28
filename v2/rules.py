"""AMSB v2 frozen labeling rules: derive a case's gold label from its structured evidence.

This implements v2/LABELING_RULES.md exactly, rule by rule, in the documented order (the first rule that fires
decides). The evidence fields and their allowed values are defined in v2/SCHEMA.md.

Use:
    from rules import derive_label, explain
    derive_label(evidence)  -> "MATCH" | "NO_MATCH" | "NOT_ADVERSE" | "INSUFFICIENT_INFO"
    explain(evidence)       -> (label, rule)   where rule is "1", "2", "3", "4a", "4b" or "5"
"""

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
    #   age/DOB differs by more than 1 year (coded age_dob = conflict); or
    #   a different employer at the same time (employer = conflict); or
    #   a different city AND a different occupation.
    if (e["age_dob"] == "conflict"
            or e["employer"] == "conflict"
            or (e["city"] == "conflict" and e["occupation"] == "conflict")):
        return "NO_MATCH", "3"

    # Rule 4: compatible name, nothing conflicts, and (a) or (b) -> MATCH.
    name_compatible = e["name"] in ("exact", "variant")
    nothing_conflicts = all(e[f] != "conflict" for f in DETAIL_FIELDS)
    if name_compatible and nothing_conflicts:
        # (a) age/DOB agrees AND at least one of employer, city, occupation agrees
        if e["age_dob"] == "agree" and any(e[f] == "agree" for f in ("employer", "city", "occupation")):
            return "MATCH", "4a"
        # (b) no age/DOB AND employer agrees AND (city OR occupation) agrees
        if (e["age_dob"] == "absent" and e["employer"] == "agree"
                and (e["city"] == "agree" or e["occupation"] == "agree")):
            return "MATCH", "4b"

    # Rule 5: otherwise -> INSUFFICIENT_INFO.
    return "INSUFFICIENT_INFO", "5"


def derive_label(evidence):
    """The gold label for one case's evidence."""
    return explain(evidence)[0]
