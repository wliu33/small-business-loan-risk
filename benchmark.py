"""Times the plain pandas version against the DuckDB one and checks that they give the same answers.

Each run gets its own process, so memory from one doesn't count against the other.
"""

import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path

from loan_risk.config import CLEAN, RAW, RAW_PATTERN, RESULTS

RUNS = 5

SLOW = """
import slow_version
tables = slow_version.summarize(slow_version.load_and_clean())
"""
FAST = """
from loan_risk import ingest, summaries
ingest.build(force=True)
tables = summaries.make(ingest.connect())
"""
FAST_RERUN = """
from loan_risk import ingest, summaries
ingest.build()
tables = summaries.make(ingest.connect())
"""
TIMER = """
import json, resource, sys, time
start = time.perf_counter()
{code}
seconds = time.perf_counter() - start
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
if sys.platform == "darwin":
    peak /= 1024
for name, t in tables.items():
    t.to_csv(f"{out}_{{name}}.csv", index=False)
print(json.dumps({{"seconds": seconds, "peak_mb": peak / 1024}}))
"""


def run(code: str, out: str) -> dict:
    script = TIMER.format(code=code, out=out)
    results = []
    for _ in range(RUNS):
        done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
        results.append(json.loads(done.stdout.strip().splitlines()[-1]))
    return {
        "seconds": round(statistics.median(r["seconds"] for r in results), 2),
        "fastest": round(min(r["seconds"] for r in results), 2),
        "slowest": round(max(r["seconds"] for r in results), 2),
        "peak_mb": round(statistics.median(r["peak_mb"] for r in results)),
    }


def same_answers(a: str, b: str) -> bool:
    import pandas as pd

    for name in ["by_year", "by_sector", "by_size", "by_state"]:
        left, right = (pd.read_csv(f"{p}_{name}.csv") for p in (a, b))
        keys = [c for c in left if c not in ("loans", "dollars", "bad_loans", "bad_dollars")]
        left, right = (t.sort_values(keys).reset_index(drop=True).fillna(0) for t in (left, right))
        pd.testing.assert_frame_equal(left, right[left.columns], check_dtype=False, rtol=1e-9)
    return True


def main() -> dict:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        report = {
            "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, median of {RUNS} runs",
            "full_build": {"before": run(SLOW, f"{tmp}/slow"), "after": run(FAST, f"{tmp}/fast")},
            "rerun": {"before": run(SLOW, f"{tmp}/slow2"), "after": run(FAST_RERUN, f"{tmp}/fast2")},
            "same_answers": same_answers(f"{tmp}/slow", f"{tmp}/fast") and same_answers(f"{tmp}/slow", f"{tmp}/fast2"),
        }
    raw_mb = sum(f.stat().st_size for f in RAW.glob(RAW_PATTERN)) / 1e6
    clean_mb = sum(f.stat().st_size for f in Path(CLEAN / "loans").rglob("*.parquet")) / 1e6
    report["storage_mb"] = {"before": round(raw_mb), "after": round(clean_mb, 1)}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "benchmark.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
