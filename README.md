# Adverse Media Screening Benchmark (AMSB)

> **Status: model runs in progress (started 2026-12-17, expected to finish ~2026-12-22); results and analysis pending.**
> This README describes the dataset, models and method. It contains no accuracy figures yet.

AMSB is a small, free benchmark that tests whether large language models can do one step of bank
adverse media screening: deciding whether a news article is about a given customer and whether it
accuses them of financial crime.

## Task

Each case is a bank customer profile (name, date of birth, nationality, city, occupation, employer) and
one news article. The model must choose one label:

| Label | Meaning |
|---|---|
| `MATCH` | The article is about this customer and describes financial crime (fraud, money laundering, sanctions evasion, bribery). |
| `NO_MATCH` | The article is adverse, but about a different person. |
| `NOT_ADVERSE` | The article is about this customer, but is not adverse. |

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

| Group | Agreement |
|---|---|
| Overall | 25 / 30 = 83.3% |
| Claude-written | 15 / 20 = 75.0% |
| Gemini-written | 10 / 10 = 100.0% |

- **Disagreements:** all 5 were MATCH-hard name-variant cases (nickname or transliteration).
  The labeller first treated the name variant as a different person.
- **Review:** each disagreement was reviewed. Every other identifier matched the customer, so all gold labels were upheld.
  **No gold labels were changed.**
- **Not fully independent:** some hand labels from case 3 onward were checked with AI assistance, so the agreement is not a fully independent human check.
- **Extra check:** a separate check of GM-009 (an unusual diminutive, "Jarkki" for Jarkko) agreed with the gold label MATCH. It is not counted in the 25/30.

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
tools/build_main_cases/     master source files for the 120 Claude cases
results/raw/                every model answer, one JSON file per case x model x run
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
   - **Pacing:** `groq_120b` is paced at 80% of its per-minute limits (`pacing_safety_margin` in `config.yaml`).
     This was added after it hit the requests-per-minute limit on day 1.
5. **Analysis:** `src/analyze.py` is pending.

Because the provider models may change over time, a rerun may not give identical answers. The cached
answers in `results/raw/` are the record of this run.

## Known caveats so far

- **Synthetic data:** the cases are synthetic, small in number (150) and English-only.
- **Gemini-family overlap:** Gemini 3.8 Flash wrote 30 cases, and Gemini 3.5 Flash Lite, from the same model family, is being tested.
  The Gemini-written cases also differ in style: Title Case headlines and more formal wording.
- **Name check:** customer names were checked by hand against well-known people, not with a search. Any resemblance to a real person is unintended.

## License

- **Code:** MIT. See [LICENSE](LICENSE).
- **Data:** everything in `data/` is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), © 2026 shradha2227.
