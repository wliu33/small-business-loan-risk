"""A plain pandas version of the pipeline, so there's something to compare against.

Read all the CSVs, clean them, group them, like you would in a notebook. Nothing is slowed
down on purpose, and it makes the same tables as loan_risk/.
"""

import numpy as np
import pandas as pd

from loan_risk.config import RAW, RAW_PATTERN
from loan_risk.summaries import SECTORS


def load_and_clean(raw=RAW):
    files = sorted(raw.glob(RAW_PATTERN))
    df = pd.concat([pd.read_csv(f, low_memory=False, dtype={"NaicsCode": str}) for f in files], ignore_index=True)
    for col in ["AsOfDate", "ApprovalDate", "PaidInFullDate", "ChargeOffDate"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    df["status"] = df.LoanStatus.str.replace(" ", "")

    charged = df.status == "CHGOFF"
    latest = df[["ApprovalDate", "ChargeOffDate", "PaidInFullDate"]].max(axis=1)
    problem = (
        (charged & df.ChargeOffDate.isna())
        | (df.ChargeOffDate < df.ApprovalDate)
        | (df.PaidInFullDate < df.ApprovalDate)
        | (latest > df.AsOfDate)
        | (~charged & (df.GrossChargeOffAmount > 0))
        | (df.GrossApproval <= 0)
        | (df.SBAGuaranteedApproval > df.GrossApproval)
    )
    df = df[~problem].copy()

    window_end = df.ApprovalDate + pd.DateOffset(months=60)
    df["bad"] = (df.status == "CHGOFF") & (df.ChargeOffDate <= window_end)
    df["funded"] = ~df.status.isin(["CANCLD", "COMMIT"])
    df["had_full_window"] = window_end <= df.AsOfDate
    return df


def summarize(df):
    d = df[df.funded & df.had_full_window].copy()
    d["sector"] = d.NaicsCode.str[:2].map(SECTORS).fillna("Not listed")
    d["size"] = np.select(
        [d.GrossApproval <= 25_000, d.GrossApproval <= 50_000, d.GrossApproval <= 150_000, d.GrossApproval <= 350_000, d.GrossApproval <= 1_000_000],
        ["1. $25k or less", "2. $25k to $50k", "3. $50k to $150k", "4. $150k to $350k", "5. $350k to $1M"],
        "6. Over $1M",
    )
    d["bad_dollars"] = d.GrossChargeOffAmount.where(d.bad, 0)
    d = d.rename(columns={"ApprovalFY": "fiscal_year", "ProjectState": "state"})

    def group(keys):
        return d.groupby(keys).agg(
            loans=("bad", "size"), dollars=("GrossApproval", "sum"), bad_loans=("bad", "sum"), bad_dollars=("bad_dollars", "sum")
        ).reset_index()

    return {
        "by_year": group(["fiscal_year"]),
        "by_sector": group(["fiscal_year", "sector"]),
        "by_size": group(["fiscal_year", "size"]),
        "by_state": group(["fiscal_year", "state"]),
    }


if __name__ == "__main__":
    print(summarize(load_and_clean())["by_year"])
