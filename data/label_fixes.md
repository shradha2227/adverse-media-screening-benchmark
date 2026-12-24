# Label check and fixes log

## Step 2 hand-label check (2026-12-17)

**Sample:** 30 cases chosen with seed 42 by `src/label_cli.py`: 20 from `cases_main.jsonl` (generator "claude")
and 10 from `cases_gemini.jsonl` (generator "gemini"). The labeller did not see the gold label, difficulty,
evidence or case_id. Answers are in `data/hand_labels.csv`.

**Agreement with the gold labels** (output of `python src/label_cli.py --report`):

| Group  | Agree | Total | Agreement |
|--------|------:|------:|----------:|
| Overall | 25 | 30 | 83.3% |
| claude  | 15 | 20 | 75.0% |
| gemini  | 10 | 10 | 100.0% |

**Caveat on independence (made precise 2026-12-24; replaces an earlier, vaguer note):** the first 4 cases
labelled, by `labelled_at` in `data/hand_labels.csv`, were confirmed with AI assistance:

| Order | case_id | labelled_at | Human | Gold |
|---:|---|---|---|---|
| 1 | CL-055 | 2026-12-17T16:15:40 | MATCH | MATCH |
| 2 | GM-023 | 2026-12-17T16:22:00 | NO_MATCH | NO_MATCH |
| 3 | CL-005 | 2026-12-17T16:23:57 | NO_MATCH | NO_MATCH |
| 4 | CL-070 | 2026-12-17T16:25:57 | MATCH | MATCH |

All 4 agree with the gold label. Agreement on the remaining 26 independent labels, computed from
`data/hand_labels.csv` and the case files:

| Group  | Agree | Total | Agreement |
|--------|------:|------:|----------:|
| Overall | 21 | 26 | 80.8% |
| claude  | 12 | 17 | 70.6% |
| gemini  |  9 |  9 | 100.0% |

All 5 disagreements below are among the 26 independent labels.

### Disagreements (5): all gold labels upheld

All 5 disagreements are MATCH-hard cases where the article names the customer by a nickname,
short form or transliteration. In each case the human labeller answered NO_MATCH, treating the name
variant as a different person. Every other identifier in the article matches the customer profile,
and none conflicts with it, so the gold label MATCH was upheld.

| case_id | Gold | Human | Name variant | Other identifiers that match | Decision |
|---------|------|-------|--------------|------------------------------|----------|
| CL-036 | MATCH | NO_MATCH | "Paco Ruiz" for Francisco Javier Ruiz Ortega (Paco = Francisco) | age 48, Seville, business development director at Bética Solar | upheld |
| CL-115 | MATCH | NO_MATCH | "Sasha Ilieva" for Alexandra Petrova Ilieva (Sasha = Alexandra) | born 1974, Sofia, runs a private notary office, female | upheld (thinnest evidence of the five: birth year only, office not named; nothing conflicts) |
| CL-082 | MATCH | NO_MATCH | "Khalid Al Mansoori" for Khalid bin Saeed Al-Mansoori (patronymic dropped, hyphen spelling) | age 52, Dubai, managing partner of Creek Lumen Bullion | upheld |
| CL-014 | MATCH | NO_MATCH | "Mo Rashidi" for Mohammed Tariq Al-Rashidi (Mo = Mohammed; "Al-" dropped) | age 40, Manchester, director of Irwell Motors | upheld |
| CL-065 | MATCH | NO_MATCH | "Evgeny Kuznetsov" for Yevgeniy Kuznetsov (transliteration variant) | exact DOB 19 May 1981, Almaty, branch manager at Steppe Commercial Bank | upheld |

**Result: no gold labels changed.** No case text was changed. `cases_main.jsonl` and `cases_gemini.jsonl`
are unchanged by this step.

**Takeaway for the benchmark:** name variants (nicknames, short forms, transliterations) are where a human
labeller disagreed with the gold label. That is the difficulty the MATCH-hard category is designed to test.

### Extra check (not counted in agreement)

GM-009 (Gemini, MATCH-hard, "Jarkki P." for Jarkko Tapani Peltola) was not in the 30-case sample.
It is checked separately with `python src/label_cli.py --case GM-009`; the answer is saved to
`data/hand_labels_extra.csv` and is not part of the agreement figures above.
Result: **agree**. Human label MATCH, gold label MATCH (saved 2026-12-17T17:05:39). "Jarkki" is an unusual
diminutive of Jarkko, but the article's age (43 on 2024-10-15, matching DOB 1981-04-12), city (Helsinki),
employer (Aallokko Logistics Oy) and role (senior procurement director) corroborate the identity. Gold label kept.
This check is not counted in the 25/30.
