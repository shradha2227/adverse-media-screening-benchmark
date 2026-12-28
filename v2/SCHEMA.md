# AMSB v2 case schema

One case per line in a JSONL file. Every field is required. The gold label is not chosen by hand: it must equal
`derive_label(evidence)` from [`rules.py`](rules.py), following the frozen rules in
[`LABELING_RULES.md`](LABELING_RULES.md).

## Fields

| Field | Type | Meaning |
|---|---|---|
| `case_id` | string | Unique id: `<family_id>-<variant>`, e.g. `F0001-base`, `F0001-no_age`. |
| `family_id` | string | Groups the versions of one story, e.g. `F0001`. Every version in a family shares the customer and the core story. |
| `variant` | string | `base` for the full version. Other versions name the evidence removed or changed: `no_age`, `no_employer`, `no_city`, `no_occupation`, or several joined with `+` (e.g. `no_age+no_employer`). |
| `generator` | string | Who wrote the case: `claude`, `gemini` or `human`. |
| `name_origin` | string | Language or cultural origin of the customer's name, e.g. `Irish`, `Arabic`, `Russian`, `Chinese`, `Spanish`. Used only for analysis. |
| `customer` | object | `full_name`, `date_of_birth` (`YYYY-MM-DD`), `nationality`, `city`, `occupation`, `employer` (as in v1). |
| `article` | object | `outlet`, `published_date` (`YYYY-MM-DD`), `headline`, `body` (as in v1). |
| `gold_label` | string | `MATCH`, `NO_MATCH`, `NOT_ADVERSE` or `INSUFFICIENT_INFO`. |
| `case_type` | string | Short description of the scenario, e.g. `variant_name_no_age`, `same_name_same_age_only`, `victim`. Descriptive only: it never decides the label. |
| `evidence` | object | The structured coding of the article against the profile, defined below. |

## The `evidence` object

Each field is coded from the article alone, compared with the profile. The model under test never sees it.

| Field | Values | How to code it |
|---|---|---|
| `accused` | `yes` / `no` | `yes` if the person bearing the customer's name (exactly or as a variant) is accused of financial crime. `no` if they are a victim, witness, prosecutor, expert or only mentioned. |
| `self_contradiction` | `yes` / `no` | `yes` if the article gives that person two incompatible details (e.g. two different ages, or two different employers at the same time). |
| `name` | `exact` / `variant` / `different` | `exact`: the same name, ignoring accents, case and hyphens. `variant`: a known nickname, transliteration, anglicised or maiden form, or a recognised short form of the full name, or an alias that the article itself links to the person ("also known as"). `different`: neither. |
| `age_dob` | `agree` / `conflict` / `absent` | Coded by `code_age_dob()` in [`rules.py`](rules.py). A stated **age** is compared with the profile's age at the article's publication date: within 1 year `agree`, more than 1 year apart `conflict`. A stated **full date of birth** or **year of birth** must equal the profile's exactly (no tolerance), else `conflict`. If several are stated, any conflict gives `conflict`. Nothing stated: `absent`. |
| `employer` | `agree` / `conflict` / `absent` | `agree`: the same employer. A role that names the business ("owner of X", "founder of X") counts as employer. `conflict`: a different employer at the same time. A former employer described as former is not a conflict. `absent`: none stated. |
| `city` | `agree` / `conflict` / `absent` | `agree`: the same city. `conflict`: a different city given as where the person lives or works. `absent`: none stated. |
| `occupation` | `agree` / `conflict` / `absent` | `agree`: the same or an equivalent occupation. `conflict`: a clearly different occupation. `absent`: none stated. |

## Example

```json
{
  "case_id": "F0001-no_age",
  "family_id": "F0001",
  "variant": "no_age",
  "generator": "claude",
  "name_origin": "Ukrainian",
  "customer": {"full_name": "Aleksandr Vadimovich Petrenko", "date_of_birth": "1983-02-14", "nationality": "Ukrainian",
               "city": "Odesa", "occupation": "Logistics manager", "employer": "Chornomor Freight LLC"},
  "article": {"outlet": "Black Sea Business Courier", "published_date": "2026-05-20",
              "headline": "Freight manager accused of laundering customs bribes", "body": "..."},
  "gold_label": "MATCH",
  "case_type": "variant_name_no_age",
  "evidence": {"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "absent",
               "employer": "agree", "city": "absent", "occupation": "agree"}
}
```

## Checks every v2 file must pass

- All fields present, with allowed values.
- `case_id` unique, and equal to `family_id` + `-` + `variant`.
- `gold_label == derive_label(evidence)` for every case.
- Within a family, the customer is identical across variants.
