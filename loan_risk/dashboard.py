"""Writes docs/data.json, the only data file the web page loads."""

import json

import pandas as pd

from . import decision, model, summaries
from .config import DOCS, RESULTS


def _records(df: pd.DataFrame, digits: int = 5) -> list[dict]:
    return json.loads(df.round(digits).to_json(orient="records"))


def write(con, raw, x, build_info: dict) -> dict:
    tables = summaries.make(con)
    summaries.save(tables)

    scored, years = model.backtest(raw, x)
    groups = model.risk_groups(scored)
    odds = model.odds_ratios(raw, x)
    choices = decision.table(scored)
    for name, table in {"backtest": years, "risk_groups": groups, "odds_ratios": odds, "decisions": choices}.items():
        table.to_csv(RESULTS / f"{name}.csv", index=False)

    term = con.execute(
        """SELECT term_months % 12 <> 0 AS odd, count(*) AS loans, avg(bad::INT) AS bad_rate
           FROM loans WHERE funded AND had_full_window AND fiscal_year >= 2010 GROUP BY 1 ORDER BY 1"""
    ).df()
    term.to_csv(RESULTS / "term_check.csv", index=False)

    data = {
        "as_of": build_info["as_of"],
        "rows": build_info["rows_kept"],
        "scored": len(scored),
        **{name: _records(t, 0) for name, t in tables.items()},
        "backtest": _records(years), "groups": _records(groups), "odds": _records(odds),
        "decisions": _records(choices), "term": _records(term),
        "scorecard": model.export_scorecard(raw, x),
        "loss_share": _loss_share(raw, x),
    }
    DOCS.mkdir(exist_ok=True)
    (DOCS / "data.json").write_text(json.dumps(data, separators=(",", ":")))
    return data


def _loss_share(raw, x) -> dict:
    lost = raw[raw.bad].groupby(x["size"])[["charged_off", "amount"]].sum()
    return (lost.charged_off / lost.amount).round(4).to_dict()
