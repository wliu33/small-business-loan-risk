"""Data checks that run on every build.

Two kinds:
- Row problems: the loan contradicts itself, so it goes to quarantine.parquet instead of the clean table.
- Table problems: something is wrong with the whole file, so the build stops.
"""

from .config import KNOWN_STATUSES

# First match wins. NULL means the row is fine.
PROBLEM_SQL = """
CASE
    WHEN approved_on IS NULL OR amount IS NULL OR status IS NULL THEN 'missing basics'
    WHEN amount <= 0 THEN 'loan amount not positive'
    WHEN guaranteed > amount THEN 'guarantee bigger than loan'
    WHEN status = 'CHGOFF' AND charged_off_on IS NULL THEN 'charged off with no date'
    WHEN charged_off_on < approved_on THEN 'charged off before approval'
    WHEN paid_on < approved_on THEN 'paid off before approval'
    WHEN greatest(approved_on, charged_off_on, paid_on) > as_of THEN 'date after the file was made'
    WHEN status <> 'CHGOFF' AND charged_off > 0 THEN 'loss on a loan that was not charged off'
END
"""

MAX_BAD_SHARE = 0.001


class DataProblem(Exception):
    """Raised when a build shouldn't continue."""


def check_columns(con, files, wanted):
    """Catch renamed or dropped columns before doing any real work."""
    for f in files:
        rows = con.execute(f"DESCRIBE SELECT * FROM read_csv('{f}', header=true, all_varchar=true)").fetchall()
        missing = set(wanted) - {r[0] for r in rows}
        if missing:
            raise DataProblem(f"{f.name} is missing columns: {', '.join(sorted(missing))}")


def check_table(con) -> dict:
    """Checks on the whole table. Returns the counts so they can be saved with the build."""
    total, dates = con.execute("SELECT count(*), count(DISTINCT as_of) FROM loans").fetchone()
    if total == 0:
        raise DataProblem("The files have no loans in them")
    if dates > 1:
        raise DataProblem("The files are from different quarters. Download them all again so they match.")

    marks = ", ".join("?" for _ in KNOWN_STATUSES)
    new = con.execute(f"SELECT DISTINCT status FROM loans WHERE status NOT IN ({marks})", KNOWN_STATUSES).fetchall()
    if new:
        raise DataProblem(f"New loan status, decide how to handle it first: {[r[0] for r in new]}")

    problems = dict(con.execute("SELECT problem, count(*) FROM loans WHERE problem IS NOT NULL GROUP BY 1 ORDER BY 2 DESC").fetchall())
    bad = sum(problems.values())
    if bad / total > MAX_BAD_SHARE:
        raise DataProblem(f"{bad:,} of {total:,} rows have problems, which is more than usual: {problems}")
    as_of = con.execute("SELECT max(as_of) FROM loans").fetchone()[0]
    return {"as_of": str(as_of), "rows_read": total, "rows_kept": total - bad, "quarantined": problems}
