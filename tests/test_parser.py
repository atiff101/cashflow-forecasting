"""Tests for chcash.parser, using the small made-up filings in tests/fixtures.

Run all tests from the project folder with:   pytest
Run just this file:                           pytest tests/test_parser.py -v
"""

from datetime import date

import pytest

from chcash.parser import parse_boolean, parse_file_name, parse_filing, parse_number

SMALL = "Prod224_2608_12345678_20251231.html"
MICRO = "Prod224_2608_SC123456_20260331.html"
OLD = "Prod224_0046_01234567_20161231.html"
PLAIN_XBRL = "Prod224_0046_07654321_20161130.xml"


def by_role(result):
    """{'current': {...}, 'prior': {...}} from a parse result."""
    return {row["period_role"]: row for row in result["figures"]}


# ---------------------------------------------------------------- small helpers

@pytest.mark.parametrize("text, fmt, scale, sign, expected", [
    ("12,500", "ixt:num-dot-decimal", None, None, 12500.0),
    ("1.234,56", "ixt:num-comma-decimal", None, None, 1234.56),
    ("1 234", "ixt:numspacedot", None, None, 1234.0),
    ("-", "ixt:zerodash", None, None, 0.0),
    ("\u2014", None, None, None, 0.0),              # an em dash on its own means zero
    ("nil", "ixt:fixed-zero", None, None, 0.0),
    ("250", None, "3", None, 250000.0),             # shown in thousands
    ("1,234", None, None, "-", -1234.0),            # sign="-" makes it negative
    ("", None, None, None, None),
    ("n/a", None, None, None, None),
])
def test_parse_number(text, fmt, scale, sign, expected):
    assert parse_number(text, fmt, scale, sign) == expected


@pytest.mark.parametrize("text, fmt, expected", [
    ("false", "", False),
    ("true", None, True),
    ("", "ixt:booleanfalse", False),
    ("The company was dormant", "ixt:booleantrue", True),
    ("anything", "ixt:fixed-false", False),
    ("", None, None),
])
def test_parse_boolean(text, fmt, expected):
    assert parse_boolean(text, fmt) is expected


@pytest.mark.parametrize("name, expected", [
    ("Prod224_2608_00009918_20260215.html", ("00009918", date(2026, 2, 15))),
    ("Prod224_2608_SC123456_20260331.html", ("SC123456", date(2026, 3, 31))),
    ("Prod224_2608_06434412_20251130_CIC.zip/CIC-06434412/accounts/accounts.html",
     ("06434412", date(2025, 11, 30))),
    ("something_else.html", (None, None)),
])
def test_parse_file_name(name, expected):
    assert parse_file_name(name) == expected


# ---------------------------------------------------------------- whole filings

def test_small_company_current_year(fixture_bytes):
    result = parse_filing(fixture_bytes(SMALL), SMALL)
    current = by_role(result)["current"]
    assert current["period_end"] == date(2025, 12, 31)
    assert current["cash"] == 45678
    assert current["debtors"] == 20000
    assert current["stocks"] == 3000
    assert current["current_assets"] == 68678
    assert current["fixed_assets"] == 12500
    assert current["creditors_within_one_year"] == 25000
    assert current["creditors_after_one_year"] == 10000
    assert current["creditors_unsplit"] is None
    assert current["net_current_assets"] == 43678
    assert current["total_assets_less_current_liabilities"] == 56178
    assert current["provisions"] == 2178
    assert current["net_assets"] == 44000
    assert current["equity"] == 44000


def test_small_company_prior_year(fixture_bytes):
    """The prior year is 31 Dec 2024, not the equity-only date 1 Jan 2025."""
    prior = by_role(parse_filing(fixture_bytes(SMALL), SMALL))["prior"]
    assert prior["period_end"] == date(2024, 12, 31)
    assert prior["cash"] == 30100
    assert prior["stocks"] == 0            # shown as a dash
    assert prior["creditors_within_one_year"] == 22000
    assert prior["net_assets"] == 28000


def test_figures_add_up(fixture_bytes):
    """Current assets minus creditors due within one year = net current assets."""
    for row in parse_filing(fixture_bytes(SMALL), SMALL)["figures"]:
        assert row["current_assets"] - row["creditors_within_one_year"] == row["net_current_assets"]


def test_profit_and_loss_items(fixture_bytes):
    current = by_role(parse_filing(fixture_bytes(SMALL), SMALL))["current"]
    assert current["turnover"] == 250000   # "250" shown in thousands
    assert current["profit_loss"] == -1234  # a loss
    assert current["employees"] == 4        # the first value wins ...


def test_conflicting_duplicate_is_counted(fixture_bytes):
    # ... and the second, different value for employees is counted as a conflict
    assert parse_filing(fixture_bytes(SMALL), SMALL)["filing"]["n_conflicts"] == 1


def test_dimensioned_facts_are_ignored(fixture_bytes):
    """Motor vehicles (9,999) carry a dimension, so they must not become fixed assets."""
    current = by_role(parse_filing(fixture_bytes(SMALL), SMALL))["current"]
    assert current["fixed_assets"] == 12500


def test_small_company_details(fixture_bytes):
    filing = parse_filing(fixture_bytes(SMALL), SMALL)["filing"]
    assert filing["parse_ok"] is True
    assert filing["company_number"] == "12345678"
    assert filing["made_up_date"] == date(2025, 12, 31)
    assert filing["period_start"] == date(2025, 1, 1)
    assert filing["company_name"] == "EXAMPLE TRADING LIMITED"
    assert filing["is_dormant"] is False
    assert filing["accounting_standard"] == "FRS102|SmallEntities"
    assert filing["accounts_type"] == "FullAccounts"
    assert filing["taxonomy"] == "FRC 2025-01-01"
    assert filing["software"] == "Example Accounts Software"


def test_micro_entity(fixture_bytes):
    result = parse_filing(fixture_bytes(MICRO), MICRO)
    rows = by_role(result)
    assert result["filing"]["company_number"] == "SC123456"
    assert result["filing"]["accounting_standard"] == "Micro-entities"
    assert result["filing"]["is_dormant"] is False
    assert rows["current"]["creditors_within_one_year"] == 6900   # both dimensions at once
    assert rows["current"]["net_current_assets"] == -1500          # sign="-"
    assert rows["current"]["accruals_not_in_creditors"] == 1200
    assert rows["current"]["net_assets"] == -2700
    assert rows["current"]["cash"] is None                         # micro-entities rarely show cash
    assert rows["prior"]["period_end"] == date(2025, 3, 31)
    assert rows["prior"]["net_assets"] == -100


def test_old_uk_gaap_2009_names(fixture_bytes):
    result = parse_filing(fixture_bytes(OLD), OLD)
    rows = by_role(result)
    current = rows["current"]
    assert result["filing"]["taxonomy"] == "UK GAAP 2009-09-01"
    assert result["filing"]["is_dormant"] is None                  # old filings have no flag
    assert current["cash"] == 7000                                 # CashBankInHand
    assert current["stocks"] == 1000                               # StocksInventory
    assert current["creditors_within_one_year"] == 4000            # CreditorsDueWithinOneYear
    assert current["creditors_after_one_year"] == 2000             # CreditorsDueAfterOneYear
    assert current["provisions"] == 500                            # ProvisionsForLiabilitiesCharges
    assert current["net_assets"] == 7000                           # ...IncludingPensionAssetLiability
    assert current["equity"] == 7000                               # ShareholderFunds
    assert rows["prior"]["cash"] == 5500


def test_plain_xbrl(fixture_bytes):
    result = parse_filing(fixture_bytes(PLAIN_XBRL), PLAIN_XBRL)
    current = by_role(result)["current"]
    assert result["filing"]["company_name"] == "PLAIN XBRL LIMITED"
    assert current["cash"] == 1500
    assert current["net_current_assets"] == -250
    assert "prior" not in by_role(result)


@pytest.mark.parametrize("content", [b"", b"this is not a web page", b"<html><body>No XBRL here</body></html>"])
def test_documents_without_figures_dont_crash(content):
    result = parse_filing(content, "Prod224_2608_99999999_20251231.html")
    assert result["figures"] == []
    assert result["filing"]["company_number"] == "99999999"