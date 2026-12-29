"""Turns risk into a decision: which loans deserve a second look before approving?

A loan is worth making when what you'd earn beats what you'd expect to lose:

    (1 - risk) * earnings  >  risk * loss_share

`earnings` is what a repaid loan makes over its whole life, as a share of the loan.
The SBA data doesn't have that, so it's an assumption and the dashboard lets you change it.
"""

import numpy as np
import pandas as pd

DEFAULT_EARNINGS = 0.04
OPTIONS = np.arange(0.02, 0.1001, 0.005).round(3)


def flag(scored: pd.DataFrame, earnings: float) -> pd.Series:
    """True for loans where the expected loss is bigger than the expected earnings."""
    return scored.risk * scored.loss_share > (1 - scored.risk) * earnings


def outcome(scored: pd.DataFrame, earnings: float) -> dict:
    """What would've happened if every flagged loan had been turned down."""
    flagged = flag(scored, earnings)
    money = np.where(scored.bad, -scored.charged_off, scored.amount * earnings)
    return {
        "earnings": float(earnings),
        "flagged_share": flagged.mean(),
        "flagged_dollar_share": scored.amount[flagged].sum() / scored.amount.sum(),
        "bad_caught": flagged[scored.bad].mean(),
        "good_flagged": flagged[~scored.bad].mean(),
        "bad_rate_flagged": scored.bad[flagged].mean(),
        "bad_rate_rest": scored.bad[~flagged].mean(),
        "net_approve_all": money.sum(),
        "net_with_model": money[~flagged].sum(),
        "gain": -money[flagged].sum(),
    }


def table(scored: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame([outcome(scored, e) for e in OPTIONS])
