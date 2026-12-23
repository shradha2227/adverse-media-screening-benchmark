"""Analyse the AMSB model runs: metrics, bootstrap confidence intervals, charts and a plain-English summary.

Reads data/cases_main.jsonl, data/cases_gemini.jsonl and every cached answer in results/raw/.
Uses only pandas, numpy and matplotlib; every metric is implemented here.

What it computes (parse failures always count as wrong answers, and are also reported separately):
- Per model: accuracy, macro-F1, recall on MATCH, false-positive rate on NO_MATCH-hard
  (share of NO_MATCH-hard answers predicted MATCH), parse-failure rate.
- The same metrics by difficulty (easy / hard) and by generator (claude / gemini cases).
- 95% bootstrap CIs: 1,000 resamples over cases (seed 42). A resampled case brings all 3 of its runs.
  The same resamples are used for every model, so model differences are paired.
- Paired bootstrap CI on the accuracy difference for each pair of models.
- Run-to-run variance: std (sample, ddof=1) of accuracy across the 3 runs, and flip rate
  (% of cases whose decision was not identical in all 3 runs).
- First-run view (run 1, Claude-written cases only) next to the full view (all runs, both generators).
- Median latency and median input / output / reasoning tokens per call. Free tiers only: no cost figures.
- ADDED AFTER SEEING THE RESULTS: exact Clopper-Pearson 95% intervals for per-case accuracy
  (run 1 only, and "correct in all 3 runs"), printed next to bootstrap CIs for the same quantities.
  Reason: two models made zero errors, and a bootstrap CI collapses to [100%, 100%] then,
  which understates the uncertainty. This was not in the original plan.

Outputs: results/metrics.csv and four charts in results/:
  accuracy_ci.png, nomatch_hard_fpr.png, accuracy_by_difficulty.png, flip_rate.png
Then prints a short summary in which every number is read back from results/metrics.csv.

Run (from the project folder):  python src/analyze.py
"""
import json
import math
import sys
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
OUT = ROOT / "results"
LABELS = ["MATCH", "NO_MATCH", "NOT_ADVERSE"]
MODELS = ["groq_120b", "groq_20b", "gemini_flash_lite"]
MODEL_NAMES = {"groq_120b": "gpt-oss-120b", "groq_20b": "gpt-oss-20b", "gemini_flash_lite": "gemini-3.5-flash-lite"}
RUNS = [1, 2, 3]
SEED = 42
N_BOOT = 1000

# Chart colours: reference categorical palette slots 1-3 (validated together in all pairings),
# fixed per model so a model keeps its colour in every chart.
COLORS = {"groq_120b": "#257de0", "groq_20b": "#f47230", "gemini_flash_lite": "#00b894"}
TEXT, TEXT2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"


# ---------------------------------------------------------------- loading

def load():
    cases = []
    for f in ("cases_main.jsonl", "cases_gemini.jsonl"):
        for line in (ROOT / "data" / f).read_text(encoding="utf-8").splitlines():
            if line.strip():
                cases.append(json.loads(line))
    cases.sort(key=lambda c: c["case_id"])
    case_ids = [c["case_id"] for c in cases]
    gold = np.array([c["gold_label"] for c in cases])
    info = pd.DataFrame({"case_id": case_ids, "gold": gold,
                         "difficulty": [c["difficulty"] for c in cases],
                         "generator": [c["generator"] for c in cases]})
    pred, calls = {}, []
    for m in MODELS:
        p = np.empty((len(cases), len(RUNS)), dtype=object)
        for j, r in enumerate(RUNS):
            for i, cid in enumerate(case_ids):
                path = RAW / m / f"run{r}" / f"{cid}.json"
                if not path.exists():
                    raise SystemExit(f"missing answer {path.relative_to(ROOT)}: finish the model runs first")
                rec = json.loads(path.read_text(encoding="utf-8"))
                p[i, j] = rec["decision"] if rec["parse_ok"] else "PARSE_FAIL"
                calls.append({"model": m, "latency_s": rec["latency_s"], "input_tokens": rec["input_tokens"],
                              "output_tokens": rec["output_tokens"], "reasoning_tokens": rec["reasoning_tokens"]})
        pred[m] = p
    return info, pred, pd.DataFrame(calls)


# ---------------------------------------------------------------- metrics (weighted by case counts)
# w[i] = how many times case i is in the (re)sample; the original sample is w = 1 for every case.
# Every case contributes all of its runs. Functions return NaN when the subset is empty.

def accuracy(p, gold, w):
    correct = (p == gold[:, None]).sum(axis=1)               # correct runs per case
    total = w.sum() * p.shape[1]
    return (w * correct).sum() / total if total else np.nan


def per_class(p, gold, w, k):
    tp = (w * ((p == k) & (gold[:, None] == k)).sum(axis=1)).sum()
    predicted = (w * (p == k).sum(axis=1)).sum()
    actual = (w * (gold == k)).sum() * p.shape[1]
    return tp, predicted, actual


def macro_f1(p, gold, w):
    f1s = []
    for k in LABELS:
        tp, predicted, actual = per_class(p, gold, w, k)
        if actual == 0:
            continue                                          # class absent from this subset
        prec = tp / predicted if predicted else 0.0
        rec = tp / actual
        f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
    return float(np.mean(f1s)) if f1s else np.nan


def match_recall(p, gold, w):
    tp, _, actual = per_class(p, gold, w, "MATCH")
    return tp / actual if actual else np.nan


def fpr_nomatch_hard(p, gold, w, hard_nomatch):
    ww = w * hard_nomatch
    total = ww.sum() * p.shape[1]
    return (ww * (p == "MATCH").sum(axis=1)).sum() / total if total else np.nan


def parse_fail_rate(p, gold, w):
    total = w.sum() * p.shape[1]
    return (w * (p == "PARSE_FAIL").sum(axis=1)).sum() / total if total else np.nan


def flip_rate(p, gold, w):
    flipped = np.array([len(set(row)) > 1 for row in p], dtype=float)
    return (w * flipped).sum() / w.sum() if w.sum() else np.nan


# ---------------------------------------------------------------- bootstrap

def boot_weights(n_cases):
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, n_cases, size=(N_BOOT, n_cases))
    return np.stack([np.bincount(row, minlength=n_cases) for row in idx]).astype(float)


def with_ci(fn, p, gold, mask, W):
    """Point estimate on the subset (mask) and 95% percentile CI over the shared bootstrap weights."""
    point = fn(p, gold, mask.astype(float))
    boots = np.array([fn(p, gold, wb * mask) for wb in W])
    boots = boots[~np.isnan(boots)]
    lo, hi = (np.percentile(boots, [2.5, 97.5]) if len(boots) else (np.nan, np.nan))
    return point, lo, hi, boots


# ---------------------------------------------------------------- exact binomial interval
# ADDED AFTER SEEING THE RESULTS (not in the original plan): when a model makes zero errors, every
# bootstrap resample is also 100% correct, so the bootstrap CI is [100%, 100%] and understates the
# uncertainty. The Clopper-Pearson interval is exact for a binomial count and stays honest at 0 or n.
# Computed by hand (no scipy): exact binomial tail sums, solved for p by bisection.

def binom_cdf(k, n, p):
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(x, n, alpha=0.05):
    """Exact two-sided (1 - alpha) interval for x successes in n trials."""
    def solve(f):                                     # f is increasing in p; find p with f(p) = 0
        lo, hi = 0.0, 1.0
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
        return (lo + hi) / 2
    lower = 0.0 if x == 0 else solve(lambda p: (1 - binom_cdf(x - 1, n, p)) - alpha / 2)   # P(X >= x) = a/2
    upper = 1.0 if x == n else solve(lambda p: alpha / 2 - binom_cdf(x, n, p))             # P(X <= x) = a/2
    return lower, upper


# ---------------------------------------------------------------- main

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    info, pred, calls = load()
    gold = info["gold"].to_numpy()
    n = len(info)
    W = boot_weights(n)
    allc = np.ones(n, dtype=bool)
    hard_nm = ((info["gold"] == "NO_MATCH") & (info["difficulty"] == "hard")).to_numpy()
    subsets = {"all": allc,
               "easy": (info["difficulty"] == "easy").to_numpy(),
               "hard": (info["difficulty"] == "hard").to_numpy(),
               "claude": (info["generator"] == "claude").to_numpy(),
               "gemini": (info["generator"] == "gemini").to_numpy()}
    rows = []

    def add(section, model, subset, metric, value, lo=np.nan, hi=np.nan, n_cases=np.nan, n_answers=np.nan):
        rows.append({"section": section, "model": model, "subset": subset, "metric": metric,
                     "value": value, "ci_low": lo, "ci_high": hi, "n_cases": n_cases, "n_answers": n_answers})

    print(f"Cases: {n} ({int(subsets['claude'].sum())} claude, {int(subsets['gemini'].sum())} gemini) x {len(RUNS)} runs "
          f"x {len(MODELS)} models = {n * len(RUNS) * len(MODELS)} answers.  Bootstrap: {N_BOOT} resamples over cases, seed {SEED}.")

    # ---- per model, overall and by subset
    for m in MODELS:
        p = pred[m]
        for sname, mask in subsets.items():
            section = "overall" if sname == "all" else ("by_difficulty" if sname in ("easy", "hard") else "by_generator")
            k = int(mask.sum())
            metrics = {"accuracy": accuracy, "macro_f1": macro_f1, "match_recall": match_recall,
                       "nomatch_hard_fpr": lambda pp, gg, ww: fpr_nomatch_hard(pp, gg, ww, hard_nm),
                       "parse_fail_rate": parse_fail_rate}
            for metric, fn in metrics.items():
                if metric == "nomatch_hard_fpr":
                    kk = int((mask & hard_nm).sum())
                    if kk == 0:
                        continue
                    pt, lo, hi, _ = with_ci(fn, p, gold, mask, W)
                    add(section, m, sname, metric, pt, lo, hi, kk, kk * len(RUNS))
                elif metric == "match_recall":
                    kk = int((mask & (gold == "MATCH")).sum())
                    pt, lo, hi, _ = with_ci(fn, p, gold, mask, W)
                    add(section, m, sname, metric, pt, lo, hi, kk, kk * len(RUNS))
                else:
                    pt, lo, hi, _ = with_ci(fn, p, gold, mask, W)
                    add(section, m, sname, metric, pt, lo, hi, k, k * len(RUNS))

    # ---- paired bootstrap: accuracy differences (full view)
    for a, b in combinations(MODELS, 2):
        diff = accuracy(pred[a], gold, allc.astype(float)) - accuracy(pred[b], gold, allc.astype(float))
        boots = np.array([accuracy(pred[a], gold, wb) - accuracy(pred[b], gold, wb) for wb in W])
        lo, hi = np.percentile(boots, [2.5, 97.5])
        add("pairwise", f"{a} - {b}", "all", "accuracy_diff", diff, lo, hi, n, n * len(RUNS))

    # ---- run-to-run variance
    for m in MODELS:
        p = pred[m]
        per_run = [float((p[:, j] == gold).mean()) for j in range(len(RUNS))]
        for j, acc in enumerate(per_run):
            add("variance", m, f"run{RUNS[j]}", "accuracy", acc, n_cases=n, n_answers=n)
        add("variance", m, "all", "accuracy_std_runs", float(np.std(per_run, ddof=1)), n_cases=n, n_answers=n * len(RUNS))
        pt, lo, hi, _ = with_ci(flip_rate, p, gold, allc, W)
        add("variance", m, "all", "flip_rate", pt, lo, hi, n, n * len(RUNS))

    # ---- ADDED AFTER SEEING THE RESULTS: exact Clopper-Pearson vs bootstrap, per case (150 cases)
    # "run1": the case was answered correctly in run 1. "all3": the case was answered correctly in all 3 runs.
    for m in MODELS:
        correct = pred[m] == gold[:, None]
        for name, ok in (("run1", correct[:, 0]), ("all3", correct.all(axis=1))):
            x = int(ok.sum())
            lo, hi = clopper_pearson(x, n)
            add("exact_ci", m, name, "accuracy_clopper_pearson", x / n, lo, hi, n, n)
            boots = W @ ok.astype(float) / W.sum(axis=1)
            blo, bhi = np.percentile(boots, [2.5, 97.5])
            add("exact_ci", m, name, "accuracy_bootstrap", x / n, blo, bhi, n, n)

    # ---- first-run view (run 1, claude cases) vs full view (all runs, both generators)
    claude = subsets["claude"]
    for m in MODELS:
        p1 = pred[m][:, :1]
        pt, lo, hi, _ = with_ci(accuracy, p1, gold, claude, W)
        add("first_run_view", m, "run1_claude", "accuracy", pt, lo, hi, int(claude.sum()), int(claude.sum()))
        pt, lo, hi, _ = with_ci(accuracy, pred[m], gold, allc, W)
        add("full_view", m, "all", "accuracy", pt, lo, hi, n, n * len(RUNS))
        for d in ("easy", "hard"):
            pt, lo, hi, _ = with_ci(accuracy, pred[m], gold, subsets[d], W)
            add("full_view", m, d, "accuracy", pt, lo, hi, int(subsets[d].sum()), int(subsets[d].sum()) * len(RUNS))

    # ---- efficiency (free tiers: no cost)
    for m in MODELS:
        c = calls[calls["model"] == m]
        add("efficiency", m, "all", "median_latency_s", float(c["latency_s"].median()), n_answers=len(c))
        for t in ("input_tokens", "output_tokens", "reasoning_tokens"):
            vals = c[t].dropna()
            add("efficiency", m, "all", f"median_{t}", float(vals.median()) if len(vals) else np.nan, n_answers=len(vals))

    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "metrics.csv", index=False, float_format="%.6f")
    print_tables(df)
    make_charts(df)
    summary(pd.read_csv(OUT / "metrics.csv"))


# ---------------------------------------------------------------- printing

def fmt(v, lo=None, hi=None, pct=True):
    if pd.isna(v):
        return "n/a"
    f = (lambda x: f"{100 * x:.1f}%") if pct else (lambda x: f"{x:.3f}")
    return f"{f(v)} [{f(lo)}, {f(hi)}]" if lo is not None and not pd.isna(lo) else f(v)


def print_tables(df):
    def table(section, subset, metrics, title, pct=True):
        print(f"\n=== {title} ===")
        d = df[(df.section == section) & (df.subset == subset)]
        out = pd.DataFrame(index=[MODEL_NAMES[m] for m in MODELS])
        for metric in metrics:
            col = []
            for m in MODELS:
                r = d[(d.model == m) & (d.metric == metric)]
                col.append(fmt(r.value.iloc[0], r.ci_low.iloc[0], r.ci_high.iloc[0], pct and metric != "macro_f1")
                           if len(r) else "n/a")
            out[metric] = col
        print(out.to_string())

    print("\nValues are point estimates with 95% bootstrap CIs in brackets. Parse failures count as wrong.")
    table("overall", "all", ["accuracy", "macro_f1", "match_recall", "nomatch_hard_fpr", "parse_fail_rate"],
          "Overall (all 150 cases x 3 runs)")
    for s in ("easy", "hard"):
        table("by_difficulty", s, ["accuracy", "macro_f1", "match_recall", "nomatch_hard_fpr"], f"Difficulty: {s}")
    for s in ("claude", "gemini"):
        table("by_generator", s, ["accuracy", "macro_f1", "match_recall", "nomatch_hard_fpr"],
              f"Generator: {s}-written cases")

    print("\n=== Paired bootstrap: accuracy difference (A - B), full view ===")
    for _, r in df[df.section == "pairwise"].iterrows():
        a, b = r.model.split(" - ")
        excl = "excludes 0" if (r.ci_low > 0 or r.ci_high < 0) else "includes 0"
        print(f"  {MODEL_NAMES[a]:>22} - {MODEL_NAMES[b]:<22} {100 * r.value:+.1f} pts  "
              f"[{100 * r.ci_low:+.1f}, {100 * r.ci_high:+.1f}]  ({excl})")

    print("\n=== Run-to-run variance ===")
    v = df[df.section == "variance"]
    for m in MODELS:
        runs = [v[(v.model == m) & (v.subset == f"run{r}")].value.iloc[0] for r in RUNS]
        std = v[(v.model == m) & (v.metric == "accuracy_std_runs")].value.iloc[0]
        fr = v[(v.model == m) & (v.metric == "flip_rate")].iloc[0]
        print(f"  {MODEL_NAMES[m]:<22} run accuracies {', '.join(f'{100 * x:.1f}%' for x in runs)} | "
              f"std {100 * std:.2f} pts | flip rate {fmt(fr.value, fr.ci_low, fr.ci_high)}")

    print("\n=== First-run view vs full view (accuracy) ===")
    fv = df[df.section == "first_run_view"].set_index("model")
    full = df[(df.section == "full_view")]
    print(f"  {'model':<22} {'first-run (run 1, claude cases)':<34} {'full (all runs, both generators)':<34} {'easy':<26} hard")
    for m in MODELS:
        g = lambda s: full[(full.model == m) & (full.subset == s)].iloc[0]
        f1 = fv.loc[m]
        print(f"  {MODEL_NAMES[m]:<22} {fmt(f1.value, f1.ci_low, f1.ci_high):<34} "
              f"{fmt(g('all').value, g('all').ci_low, g('all').ci_high):<34} "
              f"{fmt(g('easy').value, g('easy').ci_low, g('easy').ci_high):<26} "
              f"{fmt(g('hard').value, g('hard').ci_low, g('hard').ci_high)}")
    print(ranking_statement(df))

    print("\n=== Exact vs bootstrap 95% intervals, per case (n = 150) "
          "[ADDED AFTER SEEING THE RESULTS: the bootstrap understates uncertainty at 100%] ===")
    x = df[df.section == "exact_ci"]
    print(f"  {'model':<22} {'view':<22} {'accuracy':>9}   {'Clopper-Pearson (exact)':<26} bootstrap")
    for m in MODELS:
        for s, label in (("run1", "run 1"), ("all3", "correct in all 3 runs")):
            cp = x[(x.model == m) & (x.subset == s) & (x.metric == "accuracy_clopper_pearson")].iloc[0]
            bs = x[(x.model == m) & (x.subset == s) & (x.metric == "accuracy_bootstrap")].iloc[0]
            print(f"  {MODEL_NAMES[m]:<22} {label:<22} {100 * cp.value:>8.1f}%   "
                  f"[{100 * cp.ci_low:.1f}%, {100 * cp.ci_high:.1f}%]{'':<10} [{100 * bs.ci_low:.1f}%, {100 * bs.ci_high:.1f}%]")

    print("\n=== Latency and tokens per call (medians) ===")
    e = df[df.section == "efficiency"]
    for m in MODELS:
        g = lambda k: e[(e.model == m) & (e.metric == k)].value.iloc[0]
        rt = g("median_reasoning_tokens")
        print(f"  {MODEL_NAMES[m]:<22} latency {g('median_latency_s'):.2f}s | input {g('median_input_tokens'):.0f} | "
              f"output {g('median_output_tokens'):.0f} | reasoning {'not reported' if pd.isna(rt) else f'{rt:.0f}'}")


def ranking_statement(df):
    fv = df[df.section == "first_run_view"].set_index("model")
    full = df[(df.section == "full_view") & (df.subset == "all")].set_index("model")
    def order(t):
        """Ranking text, best first; models with exactly equal accuracy are joined with ' = ' (a tie)."""
        levels = sorted({round(t.loc[m, "value"], 9) for m in MODELS}, reverse=True)
        return " > ".join(" = ".join(MODEL_NAMES[m] for m in MODELS if round(t.loc[m, "value"], 9) == v)
                          for v in levels)
    o1, o2 = order(fv), order(full)
    def overlaps(t):
        pairs = []
        for a, b in combinations(MODELS, 2):
            if t.loc[a, "ci_low"] <= t.loc[b, "ci_high"] and t.loc[b, "ci_low"] <= t.loc[a, "ci_high"]:
                pairs.append(f"{MODEL_NAMES[a]} / {MODEL_NAMES[b]}")
        return pairs
    lines = [f"  First-run ranking: {o1}", f"  Full-view ranking: {o2}   ('=' means tied)"]
    lines.append("  The first-run ranking " + ("HOLDS in the full view." if o1 == o2 else "does NOT hold in the full view."))
    ov1, ov2 = overlaps(fv), overlaps(full)
    lines.append(f"  Overlapping 95% CIs - first-run view: {', '.join(ov1) or 'none'}; full view: {', '.join(ov2) or 'none'}.")
    return "\n".join(lines)


# ---------------------------------------------------------------- charts

def style(ax, title, ylabel):
    ax.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", fontsize=12, color=TEXT, pad=12)
    ax.set_ylabel(ylabel, color=TEXT2)
    ax.tick_params(colors=TEXT2, length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))


def bar_chart(values, path, title, ylabel, note, ylim=(0, 1.0)):
    """values: list of (model, value, lo, hi). One bar per model, CI whiskers, direct value labels."""
    fig, ax = plt.subplots(figsize=(7, 4.2), facecolor=SURFACE)
    xs = np.arange(len(values))
    for x, (m, v, lo, hi) in zip(xs, values):
        ax.bar(x, v, width=0.5, color=COLORS[m], edgecolor=SURFACE, linewidth=2, zorder=2)
        if not pd.isna(lo):
            ax.errorbar(x, v, yerr=[[v - lo], [hi - v]], fmt="none", ecolor=TEXT, elinewidth=1.2, capsize=5, zorder=3)
        top = hi if not pd.isna(hi) else v
        ax.text(x, top + 0.02 * (ylim[1] - ylim[0]), f"{100 * v:.1f}%", ha="center", va="bottom", color=TEXT, fontsize=10)
    ax.set_xticks(xs, [MODEL_NAMES[m] for m, *_ in values], color=TEXT)
    ax.set_ylim(*ylim)
    style(ax, title, ylabel)
    if ylim[1] > 1.0:                                    # headroom for labels, but no tick above 100%
        ax.set_yticks(np.linspace(0, 1, 6))
    fig.text(0.01, 0.01, note, fontsize=8, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150, facecolor=SURFACE)
    plt.close(fig)


def make_charts(df):
    def get(section, subset, metric):
        d = df[(df.section == section) & (df.subset == subset) & (df.metric == metric)].set_index("model")
        return [(m, d.loc[m, "value"], d.loc[m, "ci_low"], d.loc[m, "ci_high"]) for m in MODELS]

    note = "Whiskers: 95% bootstrap CI (1,000 resamples over cases, seed 42). 150 cases x 3 runs per model."
    bar_chart(get("overall", "all", "accuracy"), OUT / "accuracy_ci.png",
              "Accuracy by model", "Accuracy", note, ylim=(0, 1.1))
    fpr = get("overall", "all", "nomatch_hard_fpr")
    top = max(h for *_, h in fpr if not pd.isna(h))
    bar_chart(fpr, OUT / "nomatch_hard_fpr.png",
              "False positives on hard NO_MATCH cases (predicted MATCH)", "Share predicted MATCH",
              "Same or similar name, different person: "
              + str(int(df[(df.section == "overall") & (df.metric == "nomatch_hard_fpr")].n_cases.iloc[0]))
              + " cases x 3 runs. Whiskers: 95% bootstrap CI (1,000 resamples, seed 42).",
              ylim=(0, max(0.1, min(1.0, top * 1.35))))

    # accuracy by difficulty: grouped bars, colour = model, legend + direct labels
    fig, ax = plt.subplots(figsize=(7.5, 4.4), facecolor=SURFACE)
    groups = ["easy", "hard"]
    width = 0.24
    for i, m in enumerate(MODELS):
        for g_i, g in enumerate(groups):
            r = df[(df.section == "by_difficulty") & (df.subset == g) & (df.metric == "accuracy") & (df.model == m)].iloc[0]
            x = g_i + (i - 1) * (width + 0.03)
            ax.bar(x, r.value, width=width, color=COLORS[m], edgecolor=SURFACE, linewidth=2, zorder=2,
                   label=MODEL_NAMES[m] if g_i == 0 else None)
            ax.errorbar(x, r.value, yerr=[[r.value - r.ci_low], [r.ci_high - r.value]], fmt="none",
                        ecolor=TEXT, elinewidth=1.1, capsize=4, zorder=3)
            ax.text(x, r.ci_high + 0.02, f"{100 * r.value:.1f}%", ha="center", va="bottom", color=TEXT, fontsize=9)
    n_easy = int(df[(df.section == "by_difficulty") & (df.subset == "easy")].n_cases.iloc[0])
    n_hard = int(df[(df.section == "by_difficulty") & (df.subset == "hard")].n_cases.iloc[0])
    ax.set_xticks([0, 1], [f"Easy ({n_easy} cases)", f"Hard ({n_hard} cases)"], color=TEXT)
    ax.set_ylim(0, 1.1)
    style(ax, "Accuracy by difficulty", "Accuracy")
    ax.set_yticks(np.linspace(0, 1, 6))
    ax.legend(frameon=False, loc="upper center", ncol=3, fontsize=9, labelcolor=TEXT, bbox_to_anchor=(0.5, -0.1))
    fig.text(0.01, 0.01, note, fontsize=8, color=TEXT2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "accuracy_by_difficulty.png", dpi=150, facecolor=SURFACE)
    plt.close(fig)

    fr = get("variance", "all", "flip_rate")
    top = max(h for *_, h in fr if not pd.isna(h))
    bar_chart(fr, OUT / "flip_rate.png",
              "Flip rate: cases whose decision changed across the 3 runs", "Share of cases",
              "Temperature 0, seed 42. " + note.split(". ")[0] + ".", ylim=(0, max(0.1, min(1.0, top * 1.35))))


# ---------------------------------------------------------------- summary (numbers read from metrics.csv)

def summary(m):
    def val(section, model, subset, metric):
        r = m[(m.section == section) & (m.model == model) & (m.subset == subset) & (m.metric == metric)]
        return r.iloc[0]
    p = lambda x: f"{100 * x:.1f}%"
    print("\n=== Summary (every number below is read from results/metrics.csv) ===")
    acc = {k: val("overall", k, "all", "accuracy") for k in MODELS}
    best = max(MODELS, key=lambda k: acc[k].value)
    worst = min(MODELS, key=lambda k: acc[k].value)
    print(f"- Accuracy over all 150 cases and 3 runs: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(acc[k].value)} (95% CI {p(acc[k].ci_low)}-{p(acc[k].ci_high)})" for k in MODELS) + ".")
    pair = m[(m.section == "pairwise")]
    sig = [r for _, r in pair.iterrows() if r.ci_low > 0 or r.ci_high < 0]
    if sig:
        print("- Accuracy differences whose paired 95% CI excludes zero: " + "; ".join(
            f"{MODEL_NAMES[r.model.split(' - ')[0]]} vs {MODEL_NAMES[r.model.split(' - ')[1]]} "
            f"{100 * r.value:+.1f} points ({100 * r.ci_low:+.1f} to {100 * r.ci_high:+.1f})" for r in sig) + ".")
    else:
        print("- No accuracy difference between any two models is clear of zero in the paired bootstrap.")
    print(f"- Highest point accuracy: {MODEL_NAMES[best]}; lowest: {MODEL_NAMES[worst]}.")
    cp = {k: val("exact_ci", k, "all3", "accuracy_clopper_pearson") for k in MODELS}
    print("- Added after seeing the results: exact Clopper-Pearson 95% intervals for cases correct in all 3 runs "
          "(n = 150), because a bootstrap CI collapses at 100%: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(cp[k].value)} ({p(cp[k].ci_low)}-{p(cp[k].ci_high)})" for k in MODELS) +
          ". Even a perfect score on 150 cases is compatible with a true accuracy as low as the lower bound.")
    print("- MATCH recall (share of true matches found): " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('overall', k, 'all', 'match_recall').value)}" for k in MODELS) + ".")
    print("- Hard NO_MATCH cases wrongly flagged as MATCH: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('overall', k, 'all', 'nomatch_hard_fpr').value)}" for k in MODELS) + ".")
    print("- Easy vs hard accuracy: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('by_difficulty', k, 'easy', 'accuracy').value)} vs "
        f"{p(val('by_difficulty', k, 'hard', 'accuracy').value)}" for k in MODELS) + ".")
    print("- Claude-written vs Gemini-written cases: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('by_generator', k, 'claude', 'accuracy').value)} vs "
        f"{p(val('by_generator', k, 'gemini', 'accuracy').value)}" for k in MODELS) + ".")
    print("- Flip rate across runs: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('variance', k, 'all', 'flip_rate').value)}" for k in MODELS) +
          "; parse failures: " + "; ".join(
        f"{MODEL_NAMES[k]} {p(val('overall', k, 'all', 'parse_fail_rate').value)}" for k in MODELS) + ".")
    print(ranking_statement(m).replace("  ", "- ", 1).replace("\n  ", "\n- "))
    g_lite_gem = val("by_generator", "gemini_flash_lite", "gemini", "accuracy").value
    g_lite_cl = val("by_generator", "gemini_flash_lite", "claude", "accuracy").value
    others_gem = [val("by_generator", k, "gemini", "accuracy").value for k in MODELS if k != "gemini_flash_lite"]
    others_cl = [val("by_generator", k, "claude", "accuracy").value for k in MODELS if k != "gemini_flash_lite"]
    print(f"- Possible bias: Gemini 3.8 Flash wrote 30 cases, and Gemini 3.5 Flash Lite (same family) is tested. "
          f"Flash Lite scores {p(g_lite_gem)} on Gemini-written cases vs {p(g_lite_cl)} on Claude-written cases; "
          f"the GPT-OSS models score {', '.join(p(x) for x in others_gem)} vs {', '.join(p(x) for x in others_cl)}. "
          f"With only 30 Gemini-written cases, treat any gap as indicative, not proven. Claude wrote the other "
          f"120 cases and is not tested.")


if __name__ == "__main__":
    main()
