"""Train and evaluate the supply-disruption model with repeated cross-validation.

Usage (after python -m src.pipeline):  python -m src.model
"""
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CORE = ["is_injectable", "eff_suppliers_21", "any_recall_21_22"]
WITH_PRICE = CORE + ["price_change_20_21"]
K, FOLDS, REPEATS = 50, 5, 10
REPORTS = Path("reports")


def load_features(path="data/processed/features.parquet"):
    f = pd.read_parquet(path)
    f["any_recall_21_22"] = (f["recalls_I_II_21_22"] > 0).astype(int)
    return f.reset_index(drop=True)


def make_model(C=1.0):
    """Median-fill (fitted on training folds only) -> standardize -> logistic regression."""
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=C, class_weight="balanced", max_iter=1000))


def oof_scores(f, cols, label, seed):
    """Out-of-fold scores: each drug group is scored by a model that never saw it."""
    X, y = f[cols], f[label].to_numpy()
    scores = np.zeros(len(f))
    for train, test in StratifiedKFold(FOLDS, shuffle=True, random_state=seed).split(X, y):
        model = make_model().fit(X.iloc[train], y[train])
        scores[test] = model.predict_proba(X.iloc[test])[:, 1]
    return scores


def rule_scores(f):
    """Baseline: injectables first, then bigger drug groups."""
    return (f["is_injectable"] * 100 + f["log_products"]).to_numpy()


def metrics(y, scores, k=K):
    top = np.argsort(-scores, kind="stable")[:k]
    hits = int(y[top].sum())
    return {"hits@50": hits,
            "lift@50": (hits / k) / y.mean(),
            "recall@50": hits / y.sum(),
            "pr_auc": average_precision_score(y, scores),
            "roc_auc": roc_auc_score(y, scores)}


def evaluate(f):
    y_dis, y_short = f["label_disruption"].to_numpy(), f["label_shortage"].to_numpy()
    rows = []
    for seed in range(REPEATS):
        candidates = {
            "1 rule: injectables first": rule_scores(f),
            "2 logreg: 3 core features": oof_scores(f, CORE, "label_disruption", seed),
            "3 logreg: core + price": oof_scores(f, WITH_PRICE, "label_disruption", seed),
        }
        for name, s in candidates.items():
            for label, y in (("disruption", y_dis), ("shortage only", y_short)):
                rows.append({"model": name, "label": label, "repeat": seed, **metrics(y, s)})
    return pd.DataFrame(rows)


def band(x):
    """Mean with the 10th-90th percentile across repeats."""
    return f"{x.mean():.2f} ({x.quantile(0.1):.2f}-{x.quantile(0.9):.2f})"


def odds_ratios(f, cols=CORE):
    """Fit on all data; odds ratio per 1 standard deviation of each feature."""
    model = make_model().fit(f[cols], f["label_disruption"])
    return pd.Series(np.exp(model[-1].coef_[0]), index=cols).round(2)


def main():
    f = load_features()
    for label in ("label_disruption", "label_shortage"):
        n, rate = f[label].sum(), f[label].mean()
        print(f"{label}: {n} positives of {len(f):,} ({rate:.1%}); "
              f"random top {K} would catch {K * rate:.2f}")

    results = evaluate(f)
    cols = ["hits@50", "lift@50", "recall@50", "pr_auc", "roc_auc"]
    summary = results.groupby(["label", "model"])[cols].agg(band)
    with pd.option_context("display.width", 200, "display.max_columns", 10):
        print("\nMean (10th-90th percentile) across", REPEATS, "repeats of", FOLDS, "-fold CV\n")
        print(summary)
        print("\nOdds ratio per 1 SD (3 core features, fit on all data):")
        print(odds_ratios(f))

    REPORTS.mkdir(exist_ok=True)
    results.to_csv(REPORTS / "cv_results.csv", index=False)
    summary.to_csv(REPORTS / "cv_summary.csv")
    print(f"\nsaved {REPORTS}/cv_results.csv and cv_summary.csv")


if __name__ == "__main__":
    main()
