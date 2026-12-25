# Adverse Media Screening Benchmark (AMSB)

> **Status: complete.** Model runs finished on 2026-12-23 (UTC); analysis in `results/`.
> **Headline:** the benchmark is saturated. Across 1,350 answers (3 models × 150 cases × 3 runs) there was
> exactly one wrong answer, so these cases cannot tell the three models apart.

AMSB is a small, free benchmark that tests whether large language models can do one step of bank
adverse media screening: deciding whether a news article is about a given customer and whether it
accuses them of financial crime.

The dataset is also published on Hugging Face as
[`Shradha2227/adverse-media-screening-benchmark`](https://huggingface.co/datasets/Shradha2227/adverse-media-screening-benchmark)
(card: [`hf_dataset_card.md`](hf_dataset_card.md)), and there is a
plain-language write-up for compliance readers in [`blog_post.md`](blog_post.md).

## Task

Each case is a bank customer profile (name, date of birth, nationality, city, occupation, employer) and
one news article. The model must choose one label:

| Label | Meaning |
|---|---|
| `MATCH` | The article is about this customer and describes financial crime (fraud, money laundering, sanctions evasion, bribery). |
| `NO_MATCH` | The article is adverse, but about a different person. |
| `NOT_ADVERSE` | The article is about this customer, but is not adverse. |

## Results

All numbers below come from `results/metrics.csv`, written by `python src/analyze.py`. Parse failures count as
wrong answers (there were none). Bootstrap CIs use 1,000 resamples over cases with seed 42; a resampled case
brings all 3 of its runs.

**Overall** (150 cases × 3 runs per model)

| Model | Accuracy, all runs (95% bootstrap CI) | Cases correct in all 3 runs (95% Clopper-Pearson) | Same, 95% bootstrap CI | Macro-F1 | MATCH recall | Hard NO_MATCH flagged as MATCH | Parse failures |
|---|---|---|---|---|---|---|---|
| gpt-oss-120b | 99.8% (99.3–100.0%) | 99.3% (96.3–99.98%) | 98.0–100.0% | 0.998 (0.994–1.000) | 99.4% (98.0–100.0%) | 0.0% | 0.0% |
| gpt-oss-20b | 100.0% (100.0–100.0%) | 100.0% (97.6–100.0%) | 100.0–100.0% | 1.000 | 100.0% | 0.0% | 0.0% |
| gemini-3.5-flash-lite | 100.0% (100.0–100.0%) | 100.0% (97.6–100.0%) | 100.0–100.0% | 1.000 | 100.0% | 0.0% | 0.0% |

*Why two kinds of interval:* when a model makes no errors, every bootstrap resample is also perfect, so the bootstrap
interval collapses to 100–100% and understates the uncertainty. The exact Clopper-Pearson interval (computed per case,
n = 150) does not: a perfect score on 150 cases is consistent with a true accuracy as low as 97.6%. The Clopper-Pearson
intervals were **added after seeing the results** (see Limitations). For run 1 alone the figures are the same as for
"correct in all 3 runs", because gpt-oss-120b's only error was in run 1.

![Accuracy by model, with 95% bootstrap CIs](results/accuracy_ci.png)

**By difficulty and by who wrote the case** (accuracy, all runs)

| Model | Easy (82 cases) | Hard (68 cases) | Claude-written (120) | Gemini-written (30) |
|---|---|---|---|---|
| gpt-oss-120b | 100.0% | 99.5% (98.3–100.0%) | 99.7% (99.1–100.0%) | 100.0% |
| gpt-oss-20b | 100.0% | 100.0% | 100.0% | 100.0% |
| gemini-3.5-flash-lite | 100.0% | 100.0% | 100.0% | 100.0% |

![Accuracy by difficulty](results/accuracy_by_difficulty.png)

**Hard NO_MATCH false positives.** On the 37 hard NO_MATCH cases (same or near-identical name, different person),
no model ever answered MATCH.

![False positives on hard NO_MATCH cases](results/nomatch_hard_fpr.png)

**Paired comparisons** (accuracy difference, same bootstrap resamples for both models)

| Comparison | Difference | 95% CI |
|---|---|---|
| gpt-oss-120b − gpt-oss-20b | −0.2 points | −0.7 to 0.0 |
| gpt-oss-120b − gemini-3.5-flash-lite | −0.2 points | −0.7 to 0.0 |
| gpt-oss-20b − gemini-3.5-flash-lite | 0.0 points | 0.0 to 0.0 |

Every interval includes zero: no model is shown to be better than another.

**Run-to-run stability** (temperature 0, seed 42 on every call)

| Model | Flip rate (cases whose decision changed across runs) | Std of accuracy across the 3 runs |
|---|---|---|
| gpt-oss-120b | 0.7% (0.0–2.0%) | 0.38 points |
| gpt-oss-20b | 0.0% | 0.00 points |
| gemini-3.5-flash-lite | 0.0% | 0.00 points |

![Flip rate](results/flip_rate.png)

**First-run view vs full view.** The "first-run view" uses only run 1 on the 120 Claude-written cases; the "full view"
uses all 3 runs on all 150 cases.

| Model | First-run view | Full view |
|---|---|---|
| gpt-oss-120b | 99.2% (97.3–100.0%) | 99.8% (99.3–100.0%) |
| gpt-oss-20b | 100.0% | 100.0% |
| gemini-3.5-flash-lite | 100.0% | 100.0% |

The ranking is the same in both views (gpt-oss-20b = gemini-3.5-flash-lite > gpt-oss-120b), so formally the
first-run ranking holds. But the 95% CIs of every pair of models overlap in both views, and the whole gap is one
answer, so the ranking does not separate the models.

**Latency and tokens per call** (medians; free tiers, so no cost figures)

| Model | Latency | Input tokens | Output tokens | Reasoning tokens |
|---|---|---|---|---|
| gpt-oss-120b | 0.85 s | 526 | 240 | 142 |
| gpt-oss-20b | 0.50 s | 526 | 236.5 | 142 |
| gemini-3.5-flash-lite | 0.87 s | 443 | 102 | not reported |

## Key findings

1. **Ceiling effect.** Of 1,350 answers, one was wrong (gpt-oss-120b, run 1, case CL-072). Two models scored 100%
   in every run. The benchmark is too easy for these models to rank them; see Limitations for the likely reason.
2. **Models got the name variants that the human checker missed.** In the hand-label check, the human labeller's
   only 5 disagreements were MATCH-hard name variants (CL-036, CL-115, CL-082, CL-014, CL-065), each answered
   NO_MATCH. All three models answered MATCH on all 5, in every run: 45 of 45 answers correct. (The human was
   checking labels, not working under screening conditions, so this is a contrast, not a human-vs-model benchmark.)
3. **Non-determinism at temperature 0 with a fixed seed: the CL-072 case.** The customer is *Siobhán Ní Bhriain*,
   a pharmacy owner in Cork born in 1984; the article accuses *Siobhan O'Brien*, 42, owner of the same named pharmacy
   in Cork, of defrauding the health service. Age, city, occupation and employer all match; the name is the anglicised
   form of the Irish name. gpt-oss-120b received the identical input three times. In run 1 it answered **NO_MATCH**
   (confidence 0.85), reasoning that O'Brien and Ní Bhriain are "different surnames". In runs 2 and 3 it answered
   **MATCH** (confidences 0.95 and 0.96), correctly noting that Ní Bhriain is the Irish form of O'Brien. So a fixed
   temperature and seed did not make this provider's model fully deterministic, and its run-1 error came from
   letting a surname mismatch outweigh four matching identifiers.

## Dataset

**150 synthetic cases.** All people, companies and news outlets are fictional; real cities and countries are used.

| File | Written by | Cases | case_id prefix |
|---|---|---:|---|
| `data/cases_main.jsonl` | Claude (`generator: "claude"`) | 120 | `CL-` |
| `data/cases_gemini.jsonl` | Gemini 3.8 Flash (`generator: "gemini"`) | 30 | `GM-` |

**Label × difficulty mix**

| Label | Difficulty | Main (Claude) | Gemini | What makes it hard |
|---|---|---:|---:|---|
| MATCH | easy | 30 | 8 | |
| MATCH | hard | 15 | 4 | nickname, short form, initials, transliteration or partial name; other details still confirm identity |
| NO_MATCH | easy | 25 | 6 | |
| NO_MATCH | hard | 30 | 7 | same or near-identical name; date of birth/age, city or employer proves a different person |
| NOT_ADVERSE | easy | 10 | 3 | |
| NOT_ADVERSE | hard | 10 | 2 | crime words appear, but the customer is a victim, investigator, prosecutor, whistleblower, expert or was cleared |
| **Total** | | **120** | **30** | |

*Design choice:* the original brief fixed only the NOT_ADVERSE total. We split it into easy (purely
positive stories) and hard (financial-crime vocabulary in which the customer is not accused).

In 10 of the main NO_MATCH-hard cases, the person in the article has the same name **and the same age**
as the customer. Each of these articles states a full date of birth that differs from the customer's.

**Fields:** `case_id`, `generator`, `customer {full_name, date_of_birth, nationality, city, occupation, employer}`,
`article {outlet, published_date, headline, body}`, `gold_label`, `difficulty`, `discriminating_evidence`.

**How the cases were made**
- **Main cases (Claude):** the 120 main cases are kept as source files in `tools/build_main_cases/part_*.py`.
  `tools/build_main_cases/build.py` builds `cases_main.jsonl` from them. It works out every age from the
  date of birth and article date, and checks every "same age" claim and every conflicting date of birth.
- **Gemini cases:** the 30 Gemini cases were made by `src/generate_gemini.py`. It used 12 API calls (3 were HTTP 503s that were retried), 0 cases were dropped.
  A Gemini case was rejected if its customer name duplicated any existing name.

**Validation** (`python src/validate.py`): both files pass. It checks that every line is valid JSON, all fields are present,
labels and difficulties are allowed values, the article body is 80–120 words, case_ids are unique, and the counts match the table above.

**Hand-label check** (`src/label_cli.py`, log in `data/label_fixes.md`)

A human labelled a fixed random sample of 30 cases (seed 42: 20 main, 10 Gemini) without seeing the gold label.
The first 4 cases labelled (by `labelled_at` in `data/hand_labels.csv`: CL-055, GM-023, CL-005, CL-070) were
confirmed with AI assistance, so agreement is reported both for all 30 and for the 26 labelled independently after them.

| Group | All 30 | 26 independent |
|---|---|---|
| Overall | 25 / 30 = 83.3% | 21 / 26 = 80.8% |
| Claude-written | 15 / 20 = 75.0% | 12 / 17 = 70.6% |
| Gemini-written | 10 / 10 = 100.0% | 9 / 9 = 100.0% |

- **Disagreements:** all 5 were MATCH-hard name-variant cases (nickname, short form or transliteration), all among
  the 26 independent labels. The labeller treated the name variant as a different person.
- **Review:** each disagreement was reviewed. Every other identifier matched the customer, so all gold labels were upheld.
  **No gold labels were changed.**
- **Extra check:** a separate check of GM-009 (an unusual diminutive, "Jarkki" for Jarkko) agreed with the gold label MATCH. It is not counted above.

## Models

**Models under test** (free tiers only):

| Key | Provider | Model ID |
|---|---|---|
| `groq_120b` | Groq | `openai/gpt-oss-120b` |
| `groq_20b` | Groq | `openai/gpt-oss-20b` |
| `gemini_flash_lite` | Google AI Studio | `models/gemini-3.5-flash-lite` |

**Case generator only (not evaluated):** `models/gemini-3.8-flash` wrote the 30 Gemini cases.

**Why these models**
- **Groq models:** the original plan used Groq's Llama models (`llama-3.3-70b-versatile`, `llama-3.1-8b-instant`).
  They were not available on our Groq account and did not appear in its models list (checked 2026-12-17).
  The two GPT-OSS models were used instead.
- **Gemini model under test:** Gemini 3.8 Flash's free tier allows only 20 requests per day, so 450 evaluation calls
  (150 cases × 3 runs) would take about 23 days. Gemini 3.5 Flash Lite allows 500 requests per day, so it is the Gemini model under test.
  3.8 Flash was used only to generate cases.

**Free-tier limits used (2026-12-17)**

| Model | Requests/min | Requests/day | Tokens/min | Tokens/day |
|---|---:|---:|---:|---:|
| gpt-oss-120b | 10 | 100 | 8,000 | 200,000 |
| gpt-oss-20b | 10 | 100 | 8,000 | 200,000 |
| gemini-3.5-flash-lite | 15 | 500 | 250,000 | not shown |
| gemini-3.8-flash (generator) | 5 | 20 | 250,000 | not shown |

**Free tiers only.** No billing was enabled on either provider, so this benchmark reports **no cost figures**.
Tokens (including reasoning/thinking tokens) and latency are logged for every call.

**Generation settings:** temperature 0, max_tokens 2048 (this includes reasoning/thinking tokens), seed 42, 3 runs per case.
Both providers are asked for JSON-only output.

## Prompt (frozen, version `eb0e5edfbad6`)

Every call uses this exact prompt from `src/prompt.py`, with the case's fields filled in. The model sees only the
customer profile and the article: never the case_id, gold label, difficulty, evidence or generator.
`run_models.py` refuses to reuse any cached answer made with a different prompt version or settings.

```text
You are an adverse media screening analyst at a bank. Decide whether the news article below is adverse media about the bank customer described in the profile.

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
{{"decision": "MATCH" or "NO_MATCH" or "NOT_ADVERSE", "confidence": a number from 0 to 1, "evidence": "the facts in the article that decide your answer", "rationale": "one or two sentences explaining your decision"}}
```

**Parsing is strict.** A reply counts only if it is a JSON object whose `decision` is exactly `MATCH`, `NO_MATCH`
or `NOT_ADVERSE`. Anything else is recorded as a parse failure. Decisions are never guessed or repaired.

## Limitations

- **Synthetic, clean data with explicit identifiers.** Every article states a name plus age or date of birth, city,
  occupation and employer, in short, well-formed English. Real adverse media is messier. This is the likely reason
  the benchmark saturates.
- **Small n.** 150 cases. Even a perfect score is consistent with a true accuracy as low as 97.6% (Clopper-Pearson),
  and the hard subsets are smaller still (for example 19 MATCH-hard cases).
- **English only**, and every article is 80–120 words.
- **Free models only:** two GPT-OSS models on Groq and Gemini 3.5 Flash Lite. No paid or frontier models were tested.
- **One prompt.** A single frozen prompt was used; results may differ with other prompts.
- **Gemini-family overlap.** Gemini 3.8 Flash wrote 30 cases, and Gemini 3.5 Flash Lite, from the same family, is tested.
  The Gemini-written cases also differ in style (Title Case headlines, more formal wording). With every model at or near
  100% on both case sources, any same-family advantage cannot be assessed.
- **Claude wrote 120 cases** and is not tested.
- **Clopper-Pearson intervals were added after seeing the results**, because the bootstrap collapses at 100%. The other
  metrics followed the analysis plan.
- **Hand check is small and partly AI-assisted:** 30 cases, of which the first 4 had AI confirmation (see above).
- **Runs were spread over about 5 days** (first answer 2026-12-17 22:09 UTC, last 2026-12-23 02:03 UTC) because of
  free-tier daily limits. Provider-side model updates during that window cannot be ruled out.
- **Provider non-determinism.** Temperature 0 and a fixed seed did not make gpt-oss-120b fully deterministic (CL-072),
  and a rerun may not give identical answers. The cached answers in `results/raw/` are the record of this run.
- **Name check:** customer names were checked by hand against well-known people, not with a search. Any resemblance to a real person is unintended.

## Next version

To make the benchmark discriminate between models, the next version should add harder, more realistic cases:
- **Missing date of birth or age**, so identity must rest on weaker identifiers.
- **Multiple people per article**, where only one of several named people could be the customer.
- **Transliteration without other identifiers**, for example a transliterated name with only a city.
- **Non-English sources**, and articles quoting translated names.
- **Longer articles**, where the identifying details are spread out or buried.

## Repository layout

```
config.yaml                 models, free-tier limits, generation settings, paths
data/                       the dataset, hand labels and label log (CC BY 4.0)
src/common.py               .env loader, config loader, error rules, log redaction
src/validate.py             dataset checks
src/generate_gemini.py      writes the 30 Gemini cases
src/label_cli.py            hand-label check
src/prompt.py               the frozen prompt
src/run_models.py           runs the benchmark with caching and rate limiting
src/analyze.py              metrics, intervals, charts and summary
src/upload_hf.py            uploads the dataset and card to Hugging Face (--dry-run first)
tools/build_main_cases/     master source files for the 120 Claude cases
results/raw/                every model answer, one JSON file per case x model x run
results/metrics.csv         every metric, with CIs
results/*.png               the four charts
hf_dataset_card.md          Hugging Face dataset card
blog_post.md                plain-language write-up
```

## How to reproduce

1. **Install.** We used Python 3.14.4. Install the packages:
   ```
   pip install pyyaml==6.0.5 pandas==3.1.2 numpy==2.5.5 matplotlib==3.11.2 groq==1.7.0 google-genai==3.11.1 huggingface_hub==2.8.0
   ```
2. **Add your keys.** Put free-tier keys in a `.env` file in the project folder. It is git-ignored, and keys are never printed or logged.
   ```
   GROQ_API_KEY=...
   GEMINI_API_KEY=...
   ```
3. **Check the dataset:** `python src/validate.py`
4. **Run the models.** First try `python src/run_models.py --dry-run`. It makes no calls and prints how many calls are left and how long they will take.
   Then run `python src/run_models.py`.
   - **Resuming:** answers are cached in `results/raw/`, so you can stop and resume at any time.
   - **Daily limits:** when a model reaches its daily limit, that model stops for the day while the others continue. The script prints when to run it again.
   - **Errors:** a billing or payment error stops the run and is never retried.
   - **Pacing:** both Groq models are paced at 80% of their per-minute limits (`pacing_safety_margin` in `config.yaml`),
     added after each hit the requests-per-minute limit.
5. **Analyse:** `python src/analyze.py`. It reads `results/raw/`, writes `results/metrics.csv` and the four charts, and
   prints a summary in which every number is read back from `metrics.csv`. It makes no API calls.

## License

- **Code:** MIT. See [LICENSE](LICENSE).
- **Data:** everything in `data/` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), © 2026 shradha2227.
