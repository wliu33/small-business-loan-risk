"""Run the project from the command line.

python main.py build      clean the raw files (skips it if nothing changed)
python main.py model      test the model and write the results and dashboard data
python main.py all        both
"""

import argparse
import time

from loan_risk import dashboard, features, ingest


def build(force=False):
    start = time.perf_counter()
    info = ingest.build(force=force)
    if info["skipped"]:
        print("Nothing changed since the last build, skipping it.")
    else:
        set_aside = sum(info["quarantined"].values())
        print(f"Read {info['rows_read']:,} loans and set aside {set_aside} with problems ({time.perf_counter() - start:.1f}s)")
        for reason, count in info["quarantined"].items():
            print(f"  {count:>4}  {reason}")
    return info


def model():
    info = build()
    con = ingest.connect()
    raw, x = features.load(con)
    data = dashboard.write(con, raw, x, info)
    print("\nYear  Tested on     AUC   Predicted  Actual")
    for row in data["backtest"]:
        print(f"{row['year']}  {row['tested_on']:>9,}  {row['auc']:.3f}  {row['predicted_rate']:>8.1%}  {row['actual_rate']:>6.1%}")
    print("\nWrote results/ and docs/data.json")


def main():
    parser = argparse.ArgumentParser(description="Small business loan risk")
    parser.add_argument("step", choices=["build", "model", "all"])
    parser.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    args = parser.parse_args()
    if args.step in ("build", "all"):
        build(args.force)
    if args.step in ("model", "all"):
        model()


if __name__ == "__main__":
    main()
