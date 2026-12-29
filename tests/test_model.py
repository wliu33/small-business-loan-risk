import numpy as np
import pandas as pd
import pytest
from conftest import random_loans, write_file

import slow_version
from loan_risk import decision, features, ingest, model, summaries


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("loans")
    write_file(folder / "raw", random_loans())
    ingest.build(folder / "raw", folder / "clean")
    con = ingest.connect(folder / "clean")
    raw, x = features.load(con)
    scored, years = model.backtest(raw, x)
    return {"folder": folder, "con": con, "raw": raw, "x": x, "scored": scored, "years": years}


def test_model_inputs_skip_things_nobody_knew_yet(data):
    for column in data["x"]:
        assert not any(word in column for word in ("term", "bank", "paid", "charged", "status"))
    assert not data["x"].isna().any().any()


def test_rate_is_compared_with_the_month_before(data):
    con = data["con"].cursor()
    in_march = "approved_on BETWEEN DATE '2015-03-01' AND DATE '2015-03-31'"
    march = con.execute(f"SELECT median(rate) FROM loans WHERE {in_march}").fetchall()[0][0]
    april = con.execute("SELECT rate FROM loans WHERE approved_on = DATE '2015-04-15' ORDER BY rate").df().rate
    raw = data["raw"]
    gaps = raw[raw.fiscal_year == 2015].rate_gap
    for rate in april:
        assert np.isclose(gaps, rate - march).any()


def test_backtest_only_learns_from_the_past(data):
    raw, years = data["raw"], data["years"]
    for row in years.itertuples():
        assert row.trained_on == (raw.fiscal_year <= row.year - 6).sum()


def test_model_beats_guessing(data):
    assert data["years"].auc.mean() > 0.6


def test_risk_groups_cover_every_loan_once(data):
    groups = model.risk_groups(data["scored"])
    assert len(groups) == 10
    assert groups.loans.sum() == len(data["scored"])
    assert groups.bad_loans.sum() == data["scored"].bad.sum()


def test_scorecard_matches_the_real_model(data):
    raw, x = data["raw"], data["x"]
    card = model.export_scorecard(raw, x)
    total = np.full(len(x), card["intercept"])
    for name, weight in card["weights"].items():
        if name in x:
            total += weight * x[name].to_numpy()
        else:
            column = next(c for c in features.CATEGORIES if name.startswith(c + "_"))
            total += weight * (x[column] == name[len(column) + 1:]).to_numpy()
    expected = model.make_model().fit(x, raw.bad.astype(int)).predict_proba(x)[:, 1]
    np.testing.assert_allclose(1 / (1 + np.exp(-total)), expected, atol=1e-4)


def test_odds_ratios_find_that_small_loans_are_riskier(data):
    table = model.odds_ratios(data["raw"], data["x"]).set_index("feature")
    assert table.odds_ratio["size|$25k or less"] > 2
    assert (table.low <= table.odds_ratio).all() and (table.odds_ratio <= table.high).all()


def test_decision_math_on_a_tiny_example():
    scored = pd.DataFrame({
        "amount": [100.0, 100.0, 100.0], "bad": [False, True, False], "charged_off": [0.0, 60.0, 0.0],
        "risk": [0.01, 0.50, 0.40], "loss_share": [0.6, 0.6, 0.6],
    })
    result = decision.outcome(scored, 0.10)
    assert result["net_approve_all"] == pytest.approx(10 - 60 + 10)
    assert result["net_with_model"] == pytest.approx(10)
    assert result["gain"] == pytest.approx(50)
    assert result["bad_caught"] == 1.0


def test_both_pipelines_agree(data):
    fast = summaries.make(data["con"])
    slow = slow_version.summarize(slow_version.load_and_clean(data["folder"] / "raw"))
    for name, table in fast.items():
        pd.testing.assert_frame_equal(
            table.reset_index(drop=True), slow[name][table.columns].reset_index(drop=True), check_dtype=False
        )
