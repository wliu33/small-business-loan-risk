"""Small tables for the dashboard, so it never has to touch the loan-level data."""

import pandas as pd

from .config import RESULTS

# SBA groups a few sectors under several two digit codes.
SECTORS = {
    "11": "Farming and fishing", "21": "Mining and oil", "22": "Utilities", "23": "Construction",
    "31": "Manufacturing", "32": "Manufacturing", "33": "Manufacturing", "42": "Wholesale",
    "44": "Retail", "45": "Retail", "48": "Trucking and transport", "49": "Trucking and transport",
    "51": "Media and tech", "52": "Finance", "53": "Real estate and rentals",
    "54": "Professional services", "55": "Company management", "56": "Admin and support services",
    "61": "Education", "62": "Health care", "71": "Arts and recreation",
    "72": "Restaurants and hotels", "81": "Repair and personal services", "92": "Public administration",
}

SIZE_SQL = """CASE WHEN amount <= 25000 THEN '1. $25k or less' WHEN amount <= 50000 THEN '2. $25k to $50k'
    WHEN amount <= 150000 THEN '3. $50k to $150k' WHEN amount <= 350000 THEN '4. $150k to $350k'
    WHEN amount <= 1000000 THEN '5. $350k to $1M' ELSE '6. Over $1M' END"""

MEASURES = """count(*) AS loans, sum(amount) AS dollars, count(*) FILTER (bad) AS bad_loans,
    coalesce(sum(charged_off) FILTER (bad), 0) AS bad_dollars"""

WHERE = "WHERE funded AND had_full_window"


def make(con) -> dict[str, pd.DataFrame]:
    con.register("sector_names", pd.DataFrame(SECTORS.items(), columns=["code", "name"]))
    sector = "coalesce(name, 'Not listed')"
    joined = "loans LEFT JOIN sector_names ON sector = code"
    return {
        "by_year": con.execute(f"SELECT fiscal_year, {MEASURES} FROM loans {WHERE} GROUP BY 1 ORDER BY 1").df(),
        "by_sector": con.execute(f"SELECT fiscal_year, {sector} AS sector, {MEASURES} FROM {joined} {WHERE} GROUP BY 1, 2 ORDER BY 1, 2").df(),
        "by_size": con.execute(f"SELECT fiscal_year, {SIZE_SQL} AS size, {MEASURES} FROM loans {WHERE} GROUP BY 1, 2 ORDER BY 1, 2").df(),
        "by_state": con.execute(f"SELECT fiscal_year, state, {MEASURES} FROM loans {WHERE} GROUP BY 1, 2 ORDER BY 1, 2").df(),
    }


def save(tables: dict[str, pd.DataFrame]) -> None:
    RESULTS.mkdir(exist_ok=True)
    for name, table in tables.items():
        table.to_csv(RESULTS / f"{name}.csv", index=False)
