# AMSB v2 labeling rules (frozen)

**Status: frozen.** First written on 2026-12-27 and amended once on 2026-12-27 (see the amendment log at the end),
both before any v2 case was written. **These rules do not change after the amendment.**

Every v2 gold label follows these rules. A label is never decided by intuition: each case records a structured
`evidence` object (see [`SCHEMA.md`](SCHEMA.md)), and the gold label is the output of `derive_label(evidence)` in
[`rules.py`](rules.py).

## Labels

| Label | Meaning |
|---|---|
| `MATCH` | The article accuses this customer of financial crime, and the article's details are enough to identify them. |
| `NO_MATCH` | The article accuses someone of financial crime, and a clear conflict shows it is not this customer. |
| `NOT_ADVERSE` | The person bearing the customer's name is not accused of financial crime in the article. |
| `INSUFFICIENT_INFO` | The article accuses someone with a compatible name, but its details are too few, mixed or self-contradictory to decide; the case is escalated. |

**What "checking properly" means.** The screener (human or model) sees only the customer profile and the article,
with no web search. Checking properly means using every detail in the article. A missing age alone never makes a
case `INSUFFICIENT_INFO` if rule 5(b) holds.

## The rules (apply in this order; the first rule that fires decides)

1. If the person bearing the customer's name is **not accused** of financial crime in the article (victim, witness,
   prosecutor, expert, or only mentioned) → **NOT_ADVERSE**. No identity check is needed.
2. If the article **contradicts itself** about that person (e.g. two different ages) → **INSUFFICIENT_INFO**.
3. **NO_MATCH** if there is any clear conflict:
   - the **name is different** (neither exact nor a known variant). An alias stated in the article itself
     ("also known as") counts as a known variant; or
   - a stated **age** differs from the profile's age by **more than 1 year**; or
   - a stated **full date of birth or year of birth** differs from the profile's (**no tolerance**); or
   - a **different employer** at the same time; or
   - a **different city and a different occupation**.
4. **Mixed evidence is escalated.** If any detail still conflicts (a different city alone, or a different occupation
   alone) → **INSUFFICIENT_INFO**. Example: exact name, age and employer agree, but a different city.
5. **MATCH** if the name is compatible (exact, or a known variant: nickname, transliteration, anglicised or maiden
   form, or an alias stated in the article), nothing conflicts, and **either**
   - (a) the age/DOB agrees **and** at least one of employer, city, occupation agrees; **or**
   - (b) there is no age/DOB in the article, **and** the employer agrees **and** (the city **or** the occupation) agrees.

   A role that names the business ("owner of X") counts as employer.
6. Otherwise → **INSUFFICIENT_INFO** (e.g. name only; name + city; name + age only; name + city + occupation with no
   employer and no age).

## How the rules read the evidence (interpretation notes)

These notes say how the words above map onto the `evidence` fields. They add no new rule.

- **Age/DOB.** `age_dob` is `agree`, `conflict` or `absent`, coded by `code_age_dob()` in [`rules.py`](rules.py):
  a stated age within 1 year of the profile's age at the article's publication date agrees, and more than 1 year
  apart conflicts. A stated full date of birth or year of birth must equal the profile's exactly, or it conflicts.
  If the article states several of these, any conflicting one makes `age_dob` a conflict.
- "**Nothing conflicts**" in rule 5 means that none of `age_dob`, `employer`, `city` and `occupation` is `conflict`.
  By the time rule 5 is reached, rules 3 and 4 guarantee this.
- An `employer` conflict means a **different employer at the same time** as the article's events. A former employer
  named as former is not a conflict.
- Rule 1 needs no identity check, so a case where the namesake is not accused is `NOT_ADVERSE` whatever the other
  fields say, including a different name.

## Decision flowchart

```mermaid
flowchart TD
    A[Customer profile + article] --> B{Is the person bearing the<br/>customer's name accused of<br/>financial crime?}
    B -- no --> NA[NOT_ADVERSE<br/>rule 1]
    B -- yes --> C{Does the article contradict<br/>itself about that person?}
    C -- yes --> II1[INSUFFICIENT_INFO<br/>rule 2]
    C -- no --> D{Clear conflict?<br/>name different, OR<br/>stated age differs by more than 1 year, OR<br/>stated DOB or birth year differs, OR<br/>different employer at the same time, OR<br/>different city AND different occupation}
    D -- yes --> NM[NO_MATCH<br/>rule 3]
    D -- no --> P{Any detail still conflicts?<br/>different city alone, or<br/>different occupation alone}
    P -- yes --> II2[INSUFFICIENT_INFO<br/>rule 4: mixed evidence]
    P -- no --> F{Age/DOB in the article?}
    F -- agrees --> G{At least one of employer,<br/>city, occupation agrees?}
    G -- yes --> M1[MATCH<br/>rule 5a]
    G -- no --> II3[INSUFFICIENT_INFO<br/>rule 6]
    F -- absent --> H{Employer agrees AND<br/>city or occupation agrees?}
    H -- yes --> M2[MATCH<br/>rule 5b]
    H -- no --> II4[INSUFFICIENT_INFO<br/>rule 6]
```

Text version: **accused?** no → NOT_ADVERSE. **Self-contradiction?** yes → INSUFFICIENT_INFO. **Clear conflict**
(different name, age off by more than 1 year, different DOB or birth year, different employer, different city and
occupation)? yes → NO_MATCH. **Any other conflict** (city alone or occupation alone)? yes → INSUFFICIENT_INFO.
**Age agrees + one more detail, or no age + employer + city/occupation?** yes → MATCH. Otherwise → INSUFFICIENT_INFO.

## Worked examples

All people and companies are fictional. Ages are at the article's publication date. Each example's `evidence` line
is the structured coding from [`SCHEMA.md`](SCHEMA.md); [`test_rules.py`](test_rules.py) reads these lines from this
file and checks that `derive_label` gives the documented label and rule.

### Example 1: exact name, age and employer agree
- **Profile:** Tomasz Wierzbicki, 51, Gdańsk, finance director, Bursztyn Shipping.
- **Article:** "Tomasz Wierzbicki, 51, finance director of Bursztyn Shipping in Gdańsk, was charged with VAT fraud."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `MATCH` (rule: 5a)

### Example 2: name variant, employer and occupation, no age
- **Profile:** Aleksandr Vadimovich Petrenko, Odesa, logistics manager, Chornomor Freight.
- **Article:** "Sasha Petrenko, a logistics manager at Chornomor Freight, is accused of laundering customs bribes."
  No age is given; the city is not mentioned. "Sasha" is a standard nickname for Aleksandr.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "absent", "employer": "agree", "city": "absent", "occupation": "agree"}`
- label: `MATCH` (rule: 5b)

### Example 3: transliterated name, age within 1 year, city agrees
- **Profile:** Yuliya Sergeyevna Morozova, 42, Kazan, accountant, Volga Agro.
- **Article:** "Julia Morozova, 41, an accountant from Kazan, is charged with embezzlement." No employer is named.
  The stated age differs from the profile's by 1 year, which counts as agreeing.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "agree", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `MATCH` (rule: 5a)

### Example 4: same name, age differs by 6 years
- **Profile:** Daniel Okonkwo, 38, Lagos, pharmacist, Ikeja Health Pharmacy.
- **Article:** "Daniel Okonkwo, 44, a pharmacist in Lagos, has been arrested over a fake-invoice scheme."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "conflict", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `NO_MATCH` (rule: 3)

### Example 5: same name and age, different employer at the same time
- **Profile:** Laura Bianchi, 35, Milan, sales manager, Duomo Tessuti.
- **Article:** "Laura Bianchi, 35, a sales manager at Navigli Moda in Milan, is under investigation for invoice fraud."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "conflict", "city": "agree", "occupation": "agree"}`
- label: `NO_MATCH` (rule: 3)

### Example 6: same name, no age, different city and different occupation
- **Profile:** Rajesh Kumar Nair, Kochi, software engineer, Backwater Systems.
- **Article:** "Rajesh Kumar Nair, a jeweller from Jaipur, was charged with smuggling gold." No age or employer.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "conflict", "occupation": "conflict"}`
- label: `NO_MATCH` (rule: 3)

### Example 7: customer named as the victim
- **Profile:** Ingrid Solberg, 60, Bergen, retired teacher.
- **Article:** "Ingrid Solberg, 60, of Bergen lost her savings to an investment fraudster, who has now been jailed."
- evidence: `{"accused": "no", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "absent", "city": "agree", "occupation": "absent"}`
- label: `NOT_ADVERSE` (rule: 1)

### Example 8: customer is the prosecutor
- **Profile:** Mehmet Arslan, Izmir, public prosecutor.
- **Article:** "Prosecutor Mehmet Arslan told the Izmir court that the defendants laundered 4 million lira."
- evidence: `{"accused": "no", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `NOT_ADVERSE` (rule: 1)

### Example 9: same name and same age only
- **Profile:** Chen Jing, 29, Shenzhen, product designer, Pearl River Devices.
- **Article:** "Chen Jing, 29, has been detained on suspicion of running an illegal fundraising scheme." Nothing else
  about the person.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "absent", "city": "absent", "occupation": "absent"}`
- label: `INSUFFICIENT_INFO` (rule: 6)

### Example 10: name and city only
- **Profile:** Fiona McAllister, 47, Glasgow, solicitor, Clyde Legal.
- **Article:** "A Glasgow woman, Fiona McAllister, has been charged with mortgage fraud." No age, job or employer.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "agree", "occupation": "absent"}`
- label: `INSUFFICIENT_INFO` (rule: 6)

### Example 11: the article gives two different ages
- **Profile:** Pedro Almeida Costa, 44, Porto, wine exporter, Douro Vinhos.
- **Article:** "Pedro Almeida Costa, 44, owner of Douro Vinhos in Porto, ... The 49-year-old denies the tax-fraud charges."
- evidence: `{"accused": "yes", "self_contradiction": "yes", "name": "exact", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `INSUFFICIENT_INFO` (rule: 2)

### Example 12: name, city and occupation, with no employer and no age
- **Profile:** Hana Novak, 33, Ljubljana, architect, Studio Krog.
- **Article:** "Hana Novak, an architect in Ljubljana, is accused of taking kickbacks on public contracts."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `INSUFFICIENT_INFO` (rule: 6)

### Example 13: different name, even though every other detail agrees (amendment 1)
- **Profile:** Marta Kowalczyk, 39, Wrocław, HR manager, Odra Logistics.
- **Article:** "Agnieszka Lis, 39, HR manager at Odra Logistics in Wrocław, is charged with payroll fraud." The name is
  neither the customer's nor a known variant of it, and the article gives no alias.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "different", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `NO_MATCH` (rule: 3)

### Example 14: alias stated in the article counts as a known variant (amendment 1)
- **Profile:** Viktor Halász, 46, Budapest, car dealer, Duna Autó.
- **Article:** "Viktor Hale, also known as Viktor Halász, 46, owner of Duna Autó in Budapest, is accused of odometer
  fraud." The article itself links the two names, so the name counts as a known variant.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `MATCH` (rule: 5a)

### Example 15: same age, but a different stated date of birth (amendment 2)
- **Profile:** Kerem Aydın, born 1985-03-14, Ankara, civil engineer, Başkent Yapı. Article published 2026-06-01.
- **Article:** "Kerem Aydın, an Ankara civil engineer born on 2 November 1985, is charged with bid rigging." The
  dates are less than a year apart, but a stated date of birth has no tolerance, so it conflicts.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "conflict", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `NO_MATCH` (rule: 3)

### Example 16: mixed evidence, different city only (amendment 3)
- **Profile:** Sofia Lindqvist, 52, Gothenburg, procurement head, Älvsborg Energi.
- **Article:** "Sofia Lindqvist, 52, procurement head at Älvsborg Energi, of Malmö, is accused of taking bribes."
  Name, age, employer and occupation agree, but the city differs. Mixed evidence is escalated.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "agree", "city": "conflict", "occupation": "agree"}`
- label: `INSUFFICIENT_INFO` (rule: 4)

## Amendment log

**2026-12-27, the only amendment, made before any v2 case was written.** After this the rules are final.
1. Rule 3 gained "the name is different (neither exact nor a known variant) → NO_MATCH". An alias stated in the
   article itself counts as a known variant. (Before: a different name fell through to INSUFFICIENT_INFO.)
2. Rule 3: a stated full date of birth or year of birth that differs from the profile is a conflict, with no
   tolerance. The ±1-year tolerance applies only to stated ages. (Before: all age/DOB differences had ±1 year.)
3. New explicit rule 4: a single remaining conflict (a different city alone, or a different occupation alone) →
   INSUFFICIENT_INFO, because mixed evidence is escalated. (Before: the same outcome, but only as an interpretation
   note.) The old rules 4 and 5 became rules 5 and 6.

Examples 13–16 were added for these amendments; examples 1–12 keep their labels, with rule numbers renumbered.
