"""Logistic regression for the chance a loan goes bad within 5 years."""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.compose import make_column_transformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder

from .config import FIRST_MODEL_YEAR
from .features import CATEGORIES, COLUMNS

# It takes 5 years to find out how a loan went. So to score loans from 2021, the newest
# loans you could've learned from are from 2015.
GAP = 6
TEST_YEARS = range(FIRST_MODEL_YEAR + GAP, 2022)

MIN_GROUP = 200

# What each group is compared against in the odds ratios
BASELINES = {
    "size": "$150k to $350k", "program": "Preferred lender", "age": "Over 2 years",
    "sector": "Professional services", "business_type": "Corporation",
    "guarantee": "About 75%", "jobs": "6 to 10",
}


def make_model(columns=COLUMNS) -> Pipeline:
    text = [c for c in columns if c in CATEGORIES]
    encode = OneHotEncoder(handle_unknown="ignore", min_frequency=200)
    return make_pipeline(
        make_column_transformer((encode, text), remainder="passthrough", verbose_feature_names_out=False),
        LogisticRegression(max_iter=1000),
    )


def backtest(raw: pd.DataFrame, x: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Score each test year with a model that only knows what was known back then.

    Returns (one row per scored loan, one row per test year).
    """
    y = raw.bad.astype(int)
    # Only here to show how much the changed loan terms would inflate the score
    with_term = x.assign(odd_term=(raw.term_months % 12 != 0).astype(int))
    as_category = x.assign(**{c: x[c].astype("category") for c in CATEGORIES})
    scored, years = [], []

    for year in TEST_YEARS:
        train, test = raw.fiscal_year <= year - GAP, raw.fiscal_year == year
        risk = make_model().fit(x[train], y[train]).predict_proba(x[test])[:, 1]
        leaky = make_model([*COLUMNS, "odd_term"]).fit(with_term[train], y[train]).predict_proba(with_term[test])[:, 1]
        trees = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200, categorical_features=CATEGORIES, random_state=0)
        tree_risk = trees.fit(as_category[train], y[train]).predict_proba(as_category[test])[:, 1]

        # When a loan goes bad, how much of it is usually lost? Also learned from the past only.
        lost = raw[train & raw.bad].groupby(x["size"])[["charged_off", "amount"]].sum()
        loss_share = x["size"][test].map(lost.charged_off / lost.amount)

        scored.append(raw.loc[test, ["fiscal_year", "amount", "bad", "charged_off"]].assign(risk=risk, loss_share=loss_share))
        years.append({
            "year": year, "trained_on": int(train.sum()), "tested_on": int(test.sum()),
            "auc": roc_auc_score(y[test], risk),
            "auc_trees": roc_auc_score(y[test], tree_risk),
            "auc_with_leaky_term": roc_auc_score(y[test], leaky),
            "predicted_rate": risk.mean(), "actual_rate": y[test].mean(),
        })
    return pd.concat(scored), pd.DataFrame(years)


def risk_groups(scored: pd.DataFrame, groups: int = 10) -> pd.DataFrame:
    """Split each year into equal groups from safest to riskiest, then see how they did."""
    rank = scored.groupby("fiscal_year").risk.rank(pct=True, method="first")
    group = np.ceil(rank * groups).astype(int).rename("group")
    return scored.groupby(group).agg(
        loans=("bad", "size"), predicted=("risk", "mean"), actual=("bad", "mean"),
        bad_loans=("bad", "sum"), typical_amount=("amount", "median"),
    ).reset_index()


def odds_ratios(raw: pd.DataFrame, x: pd.DataFrame) -> pd.DataFrame:
    """How much each thing changes the odds of a bad loan, holding the others fixed.

    Includes approval year, so good and bad economies don't get mixed up with the rest.
    """
    # Skip loans in tiny groups (one sector has 2 loans), there's nothing to learn from those
    common = pd.concat([x.groupby(c)[c].transform("size") >= MIN_GROUP for c in BASELINES], axis=1).all(axis=1)
    raw, x = raw[common], x[common]

    parts = []
    for col, base in BASELINES.items():
        if x[col].nunique() < 2:
            continue
        dummies = pd.get_dummies(x[col], prefix=col, prefix_sep="|", dtype=float)
        parts.append(dummies.drop(columns=f"{col}|{base}"))
    years = pd.get_dummies(raw.fiscal_year, prefix="year", prefix_sep="|", dtype=float).iloc[:, 1:]
    design = sm.add_constant(pd.concat([*parts, x[["revolver", "collateral", "franchise", "fixed_rate", "rate_gap"]], years], axis=1))
    fit = sm.Logit(raw.bad.astype(int), design.astype(float)).fit(disp=0, maxiter=100)
    ci = np.exp(fit.conf_int())
    table = pd.DataFrame({"odds_ratio": np.exp(fit.params), "low": ci[0], "high": ci[1]})
    table = table[~table.index.str.startswith(("const", "year|"))].rename_axis("feature").reset_index()
    counts = {f"{c}|{v}": n for c in BASELINES for v, n in x[c].value_counts().items()}
    table["loans"] = table.feature.map(counts)
    return table


def export_scorecard(raw: pd.DataFrame, x: pd.DataFrame) -> dict:
    """Final model on every loan we have, saved as plain numbers so the web page can use it."""
    model = make_model().fit(x, raw.bad.astype(int))
    encode, logit = model[0], model[-1]
    weights = dict(zip(encode.get_feature_names_out(), logit.coef_[0].round(5).tolist(), strict=True))
    return {"intercept": round(float(logit.intercept_[0]), 5), "weights": weights}
