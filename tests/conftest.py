"""Small made-up SBA files, so the tests run in seconds without the real download."""

import csv

import numpy as np
import pytest

HEADER = [
    "AsOfDate", "Program", "BorrName", "GrossApproval", "SBAGuaranteedApproval", "ApprovalDate", "ApprovalFY",
    "ProcessingMethod", "InitialInterestRate", "FixedorVariableInterestInd", "TermInMonths", "NaicsCode",
    "FranchiseCode", "ProjectState", "BusinessType", "BusinessAge", "LoanStatus", "PaidInFullDate",
    "ChargeOffDate", "GrossChargeOffAmount", "RevolverStatus", "JobsSupported", "CollateralInd",
]


def loan(**changes) -> dict:
    row = {
        "AsOfDate": "2026-09-30", "Program": " 7A", "BorrName": 'Joe\'s "Best" Tacos, LLC', "GrossApproval": "100000.0",
        "SBAGuaranteedApproval": "75000.0", "ApprovalDate": "2015-03-10", "ApprovalFY": "2015",
        "ProcessingMethod": "7a General", "InitialInterestRate": "6.0", "FixedorVariableInterestInd": "V",
        "TermInMonths": "120.0", "NaicsCode": "722511", "FranchiseCode": "", "ProjectState": "CA",
        "BusinessType": "CORPORATION", "BusinessAge": "Existing, 5 or more years", "LoanStatus": "P I F",
        "PaidInFullDate": "2019-01-31", "ChargeOffDate": "", "GrossChargeOffAmount": "0.0",
        "RevolverStatus": "N", "JobsSupported": "4.0", "CollateralInd": "Y",
    }
    return {**row, **changes}


def bad_loan(**changes) -> dict:
    return loan(**{"LoanStatus": "CHGOFF", "PaidInFullDate": "", "ChargeOffDate": "2017-06-01", "GrossChargeOffAmount": "80000.0", **changes})


def write_file(folder, rows, name="FOIA_7a_FY2010_FY2019_asof_260930.csv", header=HEADER):
    folder.mkdir(exist_ok=True)
    with open(folder / name, "w", newline="") as f:
        writer = csv.DictWriter(f, header, quoting=csv.QUOTE_ALL, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def random_loans(n=9000, seed=3) -> list[dict]:
    """Loans from 2010 to 2021 where small loans really do fail more often."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n):
        year = int(rng.integers(2010, 2022))
        amount = float(rng.choice([20_000, 40_000, 100_000, 300_000, 800_000, 2_000_000]))
        date = f"{year}-0{rng.integers(1, 9)}-15"
        facts = {
            "ApprovalFY": str(year), "ApprovalDate": date, "GrossApproval": str(amount), "SBAGuaranteedApproval": str(amount * 0.75),
            "NaicsCode": str(rng.choice(["722511", "541110", "236118"])), "InitialInterestRate": f"{rng.normal(6, 1):.2f}",
            "JobsSupported": str(rng.choice([0, 2, 8, 30])), "RevolverStatus": str(rng.choice(["Y", "N"])),
            "PaidInFullDate": f"{year + 4}-01-31",
            "ProcessingMethod": str(rng.choice(["Preferred Lenders Program", "SBA Express Program"])), "CollateralInd": str(rng.choice(["Y", "N"])),
            "FixedorVariableInterestInd": str(rng.choice(["F", "V"])), "FranchiseCode": str(rng.choice(["", "78760"])),
        }
        if rng.random() < (0.25 if amount < 50_000 else 0.04):
            rows.append(bad_loan(**{**facts, "PaidInFullDate": "", "ChargeOffDate": f"{year + 2}-06-01", "GrossChargeOffAmount": str(amount * 0.8)}))
        else:
            rows.append(loan(**facts))
    return rows


@pytest.fixture
def folders(tmp_path):
    return tmp_path / "raw", tmp_path / "clean"
