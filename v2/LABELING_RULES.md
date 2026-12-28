# AMSB v2 labeling rules (frozen)

**Status: frozen on 2026-12-27, before any v2 case was written.** Every v2 gold label must follow these rules.
A label is never decided by intuition: each case records a structured `evidence` object (see
[`SCHEMA.md`](SCHEMA.md)), and the gold label is the output of `derive_label(evidence)` in
[`rules.py`](rules.py). Changing a rule after cases exist would require relabelling every case and saying so.

## Labels

| Label | Meaning |
|---|---|
| `MATCH` | The article accuses this customer of financial crime, and the article's details are enough to identify them. |
| `NO_MATCH` | The article accuses someone of financial crime, and a clear conflict shows it is not this customer. |
| `NOT_ADVERSE` | The person bearing the customer's name is not accused of financial crime in the article. |
| `INSUFFICIENT_INFO` | The article accuses someone with a compatible name, but it does not give enough consistent detail to decide either way. |

**What "checking properly" means.** The screener (human or model) sees only the customer profile and the article,
with no web search. Checking properly means using every detail in the article. A missing age alone never makes a
case `INSUFFICIENT_INFO` if rule 4(b) holds.

## The rules (apply in this order; the first rule that fires decides)

1. If the person bearing the customer's name is **not accused** of financial crime in the article (victim, witness,
   prosecutor, expert, or only mentioned) → **NOT_ADVERSE**. No identity check is needed.
2. If the article **contradicts itself** about that person (e.g. two different ages) → **INSUFFICIENT_INFO**.
3. **NO_MATCH** if there is any clear conflict:
   - the age or date of birth differs by more than 1 year; or
   - a different employer at the same time; or
   - a different city **and** a different occupation.
4. **MATCH** if the name is compatible (exact, or a known variant: nickname, transliteration, anglicised or maiden
   form), nothing conflicts, and **either**
   - (a) the age/DOB agrees **and** at least one of employer, city, occupation agrees; **or**
   - (b) there is no age/DOB in the article, **and** the employer agrees **and** (the city **or** the occupation) agrees.

   A role that names the business ("owner of X") counts as employer.
5. Otherwise → **INSUFFICIENT_INFO** (e.g. name only; name + city; name + age only; name + city + occupation with no
   employer and no age).

## How the rules read the evidence (interpretation notes)

These notes say how the words above map onto the `evidence` fields. They interpret the rules literally and add no
new rule.

- "Age/DOB **agrees**" means the article's age or date of birth is within 1 year of the profile's (age at the
  article's publication date). A difference of more than 1 year is `conflict` (rule 3).
- A **different city alone**, or a **different occupation alone**, is not a rule-3 conflict. But it is still coded
  `conflict` in its field, so rule 4's "nothing conflicts" fails, and the case falls to rule 5 (`INSUFFICIENT_INFO`).
- "**Nothing conflicts**" in rule 4 means that none of `age_dob`, `employer`, `city` and `occupation` is `conflict`.
- An `employer` conflict means a **different employer at the same time** as the article's events. A former employer
  named as former is not a conflict.
- Rule 1 needs no identity check, so a case where the namesake is not accused is `NOT_ADVERSE` whatever the other
  fields say.

## Decision flowchart

```mermaid
flowchart TD
    A[Customer profile + article] --> B{Is the person bearing the<br/>customer's name accused of<br/>financial crime?}
    B -- no --> NA[NOT_ADVERSE]
    B -- yes --> C{Does the article contradict<br/>itself about that person?}
    C -- yes --> II1[INSUFFICIENT_INFO]
    C -- no --> D{Clear conflict?<br/>age/DOB differs by > 1 year, OR<br/>different employer at the same time, OR<br/>different city AND different occupation}
    D -- yes --> NM[NO_MATCH]
    D -- no --> E{Name compatible?<br/>exact or known variant<br/>AND nothing conflicts}
    E -- no --> II2[INSUFFICIENT_INFO]
    E -- yes --> F{Age/DOB in the article?}
    F -- agrees --> G{At least one of employer,<br/>city, occupation agrees?}
    G -- yes --> M1[MATCH]
    G -- no --> II3[INSUFFICIENT_INFO]
    F -- absent --> H{Employer agrees AND<br/>city or occupation agrees?}
    H -- yes --> M2[MATCH]
    H -- no --> II4[INSUFFICIENT_INFO]
```

Text version: **accused?** no → NOT_ADVERSE. **Self-contradiction?** yes → INSUFFICIENT_INFO. **Clear conflict?**
yes → NO_MATCH. **Compatible name, no conflict, and (age agrees + one more) or (no age + employer + city/occupation)?**
yes → MATCH. Otherwise → INSUFFICIENT_INFO.

## Worked examples

All people and companies are fictional. Ages are at the article's publication date. Each example's `evidence` line
is the structured coding from [`SCHEMA.md`](SCHEMA.md); [`test_rules.py`](test_rules.py) reads these lines from this
file and checks that `derive_label` gives the documented label and rule.

### Example 1: exact name, age and employer agree
- **Profile:** Tomasz Wierzbicki, 51, Gdańsk, finance director, Bursztyn Shipping.
- **Article:** "Tomasz Wierzbicki, 51, finance director of Bursztyn Shipping in Gdańsk, was charged with VAT fraud."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `MATCH` (rule: 4a)

### Example 2: name variant, employer and occupation, no age
- **Profile:** Aleksandr Vadimovich Petrenko, Odesa, logistics manager, Chornomor Freight.
- **Article:** "Sasha Petrenko, a logistics manager at Chornomor Freight, is accused of laundering customs bribes."
  No age is given; the city is not mentioned. "Sasha" is a standard nickname for Aleksandr.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "absent", "employer": "agree", "city": "absent", "occupation": "agree"}`
- label: `MATCH` (rule: 4b)

### Example 3: transliterated name, age within 1 year, city agrees
- **Profile:** Yuliya Sergeyevna Morozova, 42, Kazan, accountant, Volga Agro.
- **Article:** "Julia Morozova, 41, an accountant from Kazan, is charged with embezzlement." No employer is named.
  The article's age differs from the profile's by 1 year, which counts as agreeing.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "variant", "age_dob": "agree", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `MATCH` (rule: 4a)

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
- label: `INSUFFICIENT_INFO` (rule: 5)

### Example 10: name and city only
- **Profile:** Fiona McAllister, 47, Glasgow, solicitor, Clyde Legal.
- **Article:** "A Glasgow woman, Fiona McAllister, has been charged with mortgage fraud." No age, job or employer.
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "agree", "occupation": "absent"}`
- label: `INSUFFICIENT_INFO` (rule: 5)

### Example 11: the article gives two different ages
- **Profile:** Pedro Almeida Costa, 44, Porto, wine exporter, Douro Vinhos.
- **Article:** "Pedro Almeida Costa, 44, owner of Douro Vinhos in Porto, ... The 49-year-old denies the tax-fraud charges."
- evidence: `{"accused": "yes", "self_contradiction": "yes", "name": "exact", "age_dob": "agree", "employer": "agree", "city": "agree", "occupation": "agree"}`
- label: `INSUFFICIENT_INFO` (rule: 2)

### Example 12: name, city and occupation, with no employer and no age
- **Profile:** Hana Novak, 33, Ljubljana, architect, Studio Krog.
- **Article:** "Hana Novak, an architect in Ljubljana, is accused of taking kickbacks on public contracts."
- evidence: `{"accused": "yes", "self_contradiction": "no", "name": "exact", "age_dob": "absent", "employer": "absent", "city": "agree", "occupation": "agree"}`
- label: `INSUFFICIENT_INFO` (rule: 5)
