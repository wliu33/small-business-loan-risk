"""What the model gets to see. Everything here was known on the day the loan was approved.

Left out on purpose:
- term_months: SBA changes it after the fact. See the README, this one is a trap.
- bank name: the files list the bank that has the loan now, not the one that made it.
- sold on the secondary market, first payout date: both happen after approval.
"""

import pandas as pd

from .config import FIRST_MODEL_YEAR
from .summaries import SECTORS

SQL = f"""
WITH usual AS (  -- the typical rate in each month
    SELECT date_trunc('month', approved_on) AS month, median(rate) AS usual_rate
    FROM loans GROUP BY 1
)
SELECT l.fiscal_year, l.amount, l.guaranteed / l.amount AS guarantee_share, l.program,
       l.rate - u.usual_rate AS rate_gap, l.rate_type, l.sector, l.franchise,
       l.business_type, l.business_age, l.revolver, l.jobs, l.collateral,
       l.term_months, l.bad, l.charged_off
FROM loans l
-- compare with the month before, since that's what a lender would've had at the time
LEFT JOIN usual u ON u.month = date_trunc('month', l.approved_on) - INTERVAL 1 MONTH
WHERE l.funded AND l.had_full_window AND l.fiscal_year >= {FIRST_MODEL_YEAR}
ORDER BY l.approved_on, l.amount, l.guaranteed, l.rate, l.sector, l.state, l.jobs
"""

PROGRAMS = {
    "SBA Express Program": "Express",
    "Preferred Lenders Program": "Preferred lender",
    "Certified Lenders Program": "Preferred lender",
    "7a General": "Standard",
    "Small Loan Advantage Initiative": "Small loan and community",
    "Community Advantage Initiative": "Small loan and community",
    "Community Express": "Small loan and community",
    "Patriot Express Loans": "Small loan and community",
    "Rural Loan Initiative": "Small loan and community",
}

# SBA reworded these in 2018, so the old and new labels get merged here.
AGES = {
    "Existing, 5 or more years": "Over 2 years",
    "Existing or more than 2 years old": "Over 2 years",
    "Less than 5 years old but at least 4": "Over 2 years",
    "Less than 4 years old but at least 3": "Over 2 years",
    "Less than 3 years old but at least 2": "Over 2 years",
    "New, Less than 1 Year old": "2 years or less",
    "New Business or 2 years or less": "2 years or less",
    "Startup, Loan Funds will Open Business": "Startup",
    "Change of Ownership": "Change of ownership",
}

SIZE_EDGES = [0, 25_000, 50_000, 150_000, 350_000, 1_000_000, float("inf")]
SIZE_NAMES = ["$25k or less", "$25k to $50k", "$50k to $150k", "$150k to $350k", "$350k to $1M", "Over $1M"]
JOB_EDGES = [-1, 0, 2, 5, 10, 50, float("inf")]
JOB_NAMES = ["None listed", "1 to 2", "3 to 5", "6 to 10", "11 to 50", "Over 50"]

CATEGORIES = ["size", "program", "age", "sector", "business_type", "guarantee", "jobs"]
FLAGS = ["revolver", "collateral", "franchise", "fixed_rate"]
NUMBERS = ["rate_gap"]
COLUMNS = CATEGORIES + FLAGS + NUMBERS


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    """Turn the query result into model inputs."""
    x = pd.DataFrame(index=raw.index)
    x["size"] = pd.cut(raw.amount, SIZE_EDGES, labels=SIZE_NAMES).astype(str)
    x["program"] = raw.program.map(PROGRAMS).fillna("Credit lines and other")
    x["age"] = raw.business_age.map(AGES).fillna("Not answered")
    x["sector"] = raw.sector.map(SECTORS).fillna("Not listed")
    x["business_type"] = raw.business_type.fillna("Not listed").str.capitalize()
    x["guarantee"] = pd.cut(raw.guarantee_share, [0, 0.55, 0.8, 1], labels=["About 50%", "About 75%", "85% or more"]).astype(str)
    x["jobs"] = pd.cut(raw.jobs.fillna(0), JOB_EDGES, labels=JOB_NAMES).astype(str)
    x["revolver"] = raw.revolver.astype(int)
    x["collateral"] = raw.collateral.astype(int)
    x["franchise"] = raw.franchise.astype(int)
    x["fixed_rate"] = (raw.rate_type == "F").astype(int)
    # A handful of rates are typos like 56%, so cap the gap
    x["rate_gap"] = raw.rate_gap.fillna(0).clip(-5, 6)
    return x


def load(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (raw columns, model inputs)."""
    raw = con.execute(SQL).df()
    return raw, prepare(raw)
