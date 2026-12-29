import duckdb
import pytest
from conftest import HEADER, bad_loan, loan, write_file

from loan_risk import ingest
from loan_risk.checks import DataProblem


def build(folders, rows, **kwargs):
    raw, clean = folders
    write_file(raw, rows, **kwargs)
    return ingest.build(raw, clean), ingest.connect(clean)


def test_status_and_types_are_cleaned(folders):
    info, con = build(folders, [loan()])
    assert info["rows_kept"] == 1
    assert con.execute("SELECT status, amount, sector, fiscal_year, collateral FROM loans").fetchone() == ("PIF", 100000.0, "72", 2015, True)


def test_only_losses_within_five_years_count_as_bad(folders):
    _, con = build(folders, [bad_loan(ChargeOffDate="2020-03-10"), bad_loan(ChargeOffDate="2020-03-11"), loan()])
    assert con.execute("SELECT bad FROM loans ORDER BY charged_off_on NULLS LAST").fetchall() == [(True,), (False,), (False,)]


def test_newer_and_unfunded_loans_are_marked(folders):
    _, con = build(folders, [
        loan(ApprovalDate="2023-01-05", ApprovalFY="2023", LoanStatus="EXEMPT", PaidInFullDate=""),
        loan(LoanStatus="CANCLD", PaidInFullDate=""),
    ])
    assert con.execute("SELECT funded, had_full_window FROM loans ORDER BY fiscal_year").fetchall() == [(False, True), (True, False)]


@pytest.mark.parametrize("row, reason", [
    (bad_loan(ChargeOffDate=""), "charged off with no date"),
    (bad_loan(ChargeOffDate="2014-01-01"), "charged off before approval"),
    (bad_loan(ChargeOffDate="2026-12-01"), "date after the file was made"),
    (loan(PaidInFullDate="2014-01-01"), "paid off before approval"),
    (loan(GrossApproval="0.0", SBAGuaranteedApproval="0.0"), "loan amount not positive"),
    (loan(SBAGuaranteedApproval="200000.0"), "guarantee bigger than loan"),
    (loan(GrossChargeOffAmount="500.0"), "loss on a loan that was not charged off"),
])
def test_impossible_loans_are_set_aside(folders, row, reason):
    info, con = build(folders, [loan()] * 1500 + [row])
    assert info["quarantined"] == {reason: 1}
    assert con.execute("SELECT count(*) FROM loans").fetchone()[0] == 1500
    kept = duckdb.sql(f"SELECT problem FROM read_parquet('{folders[1]}/quarantine.parquet')").fetchall()
    assert kept == [(reason,)]


def test_stops_when_too_many_rows_are_bad(folders):
    with pytest.raises(DataProblem, match="more than usual"):
        build(folders, [loan()] * 10 + [bad_loan(ChargeOffDate="")])


def test_stops_on_a_new_status(folders):
    with pytest.raises(DataProblem, match="New loan status"):
        build(folders, [loan(LoanStatus="PAUSED")])


def test_stops_on_a_missing_column(folders):
    with pytest.raises(DataProblem, match="CollateralInd"):
        build(folders, [loan()], header=[h for h in HEADER if h != "CollateralInd"])


def test_stops_when_files_are_from_different_quarters(folders):
    write_file(folders[0], [loan(AsOfDate="2026-06-30")], name="FOIA_7a_FY2020_Present_asof_260630.csv")
    with pytest.raises(DataProblem, match="different quarters"):
        build(folders, [loan()])


def test_a_failed_build_leaves_the_old_table_alone(folders):
    build(folders, [loan()])
    with pytest.raises(DataProblem):
        build(folders, [loan(LoanStatus="PAUSED")])
    assert ingest.connect(folders[1]).execute("SELECT count(*) FROM loans").fetchone()[0] == 1


def test_skips_the_build_when_nothing_changed(folders):
    info, _ = build(folders, [loan()])
    assert not info["skipped"]
    assert ingest.build(*folders)["skipped"]
    write_file(folders[0], [loan(), loan()])
    assert not ingest.build(*folders)["skipped"]


def test_missing_files_give_a_helpful_error(folders):
    folders[0].mkdir()
    with pytest.raises(FileNotFoundError, match="README"):
        ingest.build(*folders)
