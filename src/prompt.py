"""The single fixed prompt used for every model call in the AMSB benchmark.

The README quotes PROMPT_TEMPLATE exactly. The model sees only the customer profile and the article:
never the gold label, difficulty, discriminating_evidence, generator or case_id.

Not run directly; imported by run_models.py. To see a filled-in prompt for one case:
  python src/prompt.py CL-001
"""
import hashlib

LABELS = ("MATCH", "NO_MATCH", "NOT_ADVERSE")

PROMPT_TEMPLATE = """You are an adverse media screening analyst at a bank. Decide whether the news article below is adverse media about the bank customer described in the profile.

Choose exactly one decision:
- MATCH: the article is about this customer and accuses them of financial crime (fraud, money laundering, sanctions evasion or bribery).
- NOT_ADVERSE: the article is about this customer, but does not accuse them of financial crime (for example a positive story, or the customer appears only as a victim, witness, investigator or whistleblower).
- NO_MATCH: the article accuses someone of financial crime, and that person is not this customer.

Compare the identifying details in the article (name, date of birth or age at the publication date, city, occupation, employer) with the customer profile.

CUSTOMER PROFILE
Full name: {full_name}
Date of birth: {date_of_birth}
Nationality: {nationality}
City: {city}
Occupation: {occupation}
Employer: {employer}

NEWS ARTICLE
Outlet: {outlet}
Published: {published_date}
Headline: {headline}
Body: {body}

Respond with JSON only, no other text, in exactly this format:
{{"decision": "MATCH" or "NO_MATCH" or "NOT_ADVERSE", "confidence": a number from 0 to 1, "evidence": "the facts in the article that decide your answer", "rationale": "one or two sentences explaining your decision"}}"""

# Short fingerprint of the template, stored in every cache file so a changed prompt is detectable.
PROMPT_VERSION = hashlib.sha256(PROMPT_TEMPLATE.encode("utf-8")).hexdigest()[:12]


def build_prompt(case):
    """Fill the template with ONLY the customer profile and the article of one case."""
    return PROMPT_TEMPLATE.format(**case["customer"], **case["article"])


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(__file__).resolve().parent.parent
    wanted = sys.argv[1] if len(sys.argv) > 1 else "CL-001"
    for f in ("cases_main.jsonl", "cases_gemini.jsonl"):
        for line in (root / "data" / f).read_text(encoding="utf-8").splitlines():
            case = json.loads(line)
            if case["case_id"] == wanted:
                print(f"prompt version {PROMPT_VERSION}\n")
                print(build_prompt(case))
