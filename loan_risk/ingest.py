"""Turns the raw SBA files into a small, typed Parquet table.

The raw files are about 760 MB with 42 columns, all text. We only need 21 of them,
so DuckDB reads just those, fixes the types, and writes one Parquet folder per fiscal year.
"""

import hashlib
import json
import shutil
from pathlib import Path

import duckdb

from . import checks
from .config import CLEAN, RAW, RAW_PATTERN, WINDOW_MONTHS

COLUMNS = {
    "AsOfDate": "DATE",
    "GrossApproval": "DOUBLE",
    "SBAGuaranteedApproval": "DOUBLE",
    "ApprovalDate": "DATE",
    "ApprovalFY": "INTEGER",
    "ProcessingMethod": "VARCHAR",
    "InitialInterestRate": "DOUBLE",
    "FixedorVariableInterestInd": "VARCHAR",
    "TermInMonths": "DOUBLE",
    "NaicsCode": "VARCHAR",
    "FranchiseCode": "VARCHAR",
    "ProjectState": "VARCHAR",
    "BusinessType": "VARCHAR",
    "BusinessAge": "VARCHAR",
    "LoanStatus": "VARCHAR",
    "PaidInFullDate": "DATE",
    "ChargeOffDate": "DATE",
    "GrossChargeOffAmount": "DOUBLE",
    "RevolverStatus": "VARCHAR",
    "JobsSupported": "DOUBLE",
    "CollateralInd": "VARCHAR",
}

CLEAN_SQL = f"""
CREATE OR REPLACE TEMP VIEW typed AS
SELECT
    AsOfDate AS as_of,
    ApprovalFY AS fiscal_year,
    ApprovalDate AS approved_on,
    GrossApproval AS amount,
    SBAGuaranteedApproval AS guaranteed,
    ProcessingMethod AS program,
    InitialInterestRate AS rate,
    FixedorVariableInterestInd AS rate_type,
    TermInMonths AS term_months,
    left(NaicsCode, 2) AS sector,
    FranchiseCode IS NOT NULL AS franchise,
    ProjectState AS state,
    BusinessType AS business_type,
    BusinessAge AS business_age,
    -- the data dictionary says PIF, but the files say "P I F"
    replace(LoanStatus, ' ', '') AS status,
    PaidInFullDate AS paid_on,
    ChargeOffDate AS charged_off_on,
    GrossChargeOffAmount AS charged_off,
    RevolverStatus = 'Y' AS revolver,
    JobsSupported AS jobs,
    CollateralInd = 'Y' AS collateral
FROM raw_loans;

CREATE OR REPLACE TEMP VIEW labeled AS
SELECT *,
    status NOT IN ('CANCLD', 'COMMIT') AS funded,
    approved_on + INTERVAL {WINDOW_MONTHS} MONTH <= as_of AS had_full_window,
    status = 'CHGOFF'
        AND charged_off_on <= approved_on + INTERVAL {WINDOW_MONTHS} MONTH AS bad
FROM typed;
"""


def fingerprint(files: list[Path]) -> str:
    """Changes when a raw file or this script changes, so we know when to rebuild."""
    parts = [f"{f.name}:{f.stat().st_size}:{f.stat().st_mtime_ns}" for f in files]
    parts.append(hashlib.md5(Path(__file__).read_bytes()).hexdigest())
    parts.append(hashlib.md5(Path(checks.__file__).read_bytes()).hexdigest())
    return hashlib.md5("|".join(parts).encode()).hexdigest()


def build(raw: Path = RAW, clean: Path = CLEAN, force: bool = False) -> dict:
    """Build the clean table. Does nothing if the inputs haven't changed."""
    files = sorted(raw.glob(RAW_PATTERN))
    if not files:
        raise FileNotFoundError(f"No {RAW_PATTERN} files in {raw}. The README says where to get them.")

    stamp = clean / "build.json"
    key = fingerprint(files)
    if stamp.exists() and not force:
        last = json.loads(stamp.read_text())
        if last["fingerprint"] == key:
            return {**last, "skipped": True}

    con = duckdb.connect()
    checks.check_columns(con, files, list(COLUMNS))

    names = [str(f) for f in files]
    types = {name: kind for name, kind in COLUMNS.items()}
    con.execute(
        f"CREATE TEMP VIEW raw_loans AS SELECT {', '.join(COLUMNS)} "
        f"FROM read_csv({names!r}, header=true, quote='\"', escape='\"', types={types!r})"
    )
    con.execute(CLEAN_SQL)
    con.execute(f"CREATE TEMP TABLE loans AS SELECT *, {checks.PROBLEM_SQL} AS problem FROM labeled")
    report = checks.check_table(con)

    # Build next to the old table and swap at the end, so a crash can't leave half a table behind.
    fresh = clean.with_name(clean.name + "_new")
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    con.execute(
        f"COPY (SELECT * EXCLUDE (problem) FROM loans WHERE problem IS NULL ORDER BY fiscal_year, approved_on) "
        f"TO '{fresh / 'loans'}' (FORMAT parquet, PARTITION_BY (fiscal_year), COMPRESSION zstd)"
    )
    con.execute(f"COPY (SELECT * FROM loans WHERE problem IS NOT NULL) TO '{fresh / 'quarantine.parquet'}' (FORMAT parquet)")
    result = {"fingerprint": key, **report}
    (fresh / "build.json").write_text(json.dumps(result, indent=2))
    shutil.rmtree(clean, ignore_errors=True)
    fresh.rename(clean)
    return {**result, "skipped": False}


def connect(clean: Path = CLEAN) -> duckdb.DuckDBPyConnection:
    """A connection with the clean table ready to query as `loans`."""
    con = duckdb.connect()
    con.execute(f"CREATE VIEW loans AS SELECT * FROM read_parquet('{clean}/loans/*/*.parquet', hive_partitioning=true)")
    return con
