"""Paths and settings that more than one file needs."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
RESULTS = ROOT / "results"
DOCS = ROOT / "docs"

RAW_PATTERN = "FOIA_7a_*.csv"

# A loan counts as "bad" if it was charged off within 5 years of approval.
# Newer loans haven't had 5 years to go wrong yet, so they stay out of the model.
WINDOW_MONTHS = 60

# Loans that were cancelled or never paid out can't default.
NEVER_FUNDED = ("CANCLD", "COMMIT")

KNOWN_STATUSES = ("PIF", "CHGOFF", "EXEMPT", "CANCLD", "COMMIT")

# First year where the interest rate is always filled in and the collateral flag is
# recorded the same way for good and bad loans. See the README for what goes wrong before that.
FIRST_MODEL_YEAR = 2010
