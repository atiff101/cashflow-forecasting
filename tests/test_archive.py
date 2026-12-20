"""Tests for chcash.archive: reading documents straight from a ZIP, including ZIPs inside it."""

import io
import zipfile

import pytest

from chcash.archive import list_members, parse_member

from .test_parser import MICRO, OLD, SMALL


def make_zip(files):
    """Build a ZIP in memory from {name: bytes}."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def monthly_zip(tmp_path, fixture_bytes):
    """A small fake monthly ZIP with every kind of member we've seen."""
    cic = make_zip({
        "CIC-87654321/accounts/accounts.html": fixture_bytes(MICRO),
        "CIC-87654321/cic34/cic34.html": b"<html><body>Community interest report</body></html>",
    })
    audit_exempt = make_zip({
        # the parent's consolidated accounts must NOT be used for the subsidiary
        "AUDITEXEMPT-11112222/consolidated-accounts/Parent Group Limited.html": fixture_bytes(SMALL),
        "AUDITEXEMPT-11112222/subsidiary-accounts/Subsidiary Limited.html": fixture_bytes(OLD),
        "AUDITEXEMPT-11112222/guarantee/guarantee.html": b"<html><body>Guarantee</body></html>",
    })
    path = tmp_path / "Accounts_Monthly_Data-Test2026.zip"
    path.write_bytes(make_zip({
        SMALL: fixture_bytes(SMALL),
        "Prod224_2608_87654321_20260331_CIC.zip": cic,
        "Prod224_2608_11112222_20161231_AUDIT_EXEMPT.zip": audit_exempt,
        "Prod224_2608_99999999_20251231.pdf": b"%PDF-1.4 not parsed",
    }))
    return path


def test_list_members_skips_pdfs(monthly_zip):
    with zipfile.ZipFile(monthly_zip) as zf:
        members, skipped = list_members(zf)
    assert len(members) == 3
    assert skipped == {".pdf": 1}


def test_plain_member(monthly_zip):
    with zipfile.ZipFile(monthly_zip) as zf:
        result = parse_member(zf, SMALL, monthly_zip.name)
    assert result["filing"]["source_zip"] == monthly_zip.name
    assert result["figures"][0]["cash"] == 45678


def test_cic_zip_uses_the_accounts_not_the_cic34_report(monthly_zip):
    with zipfile.ZipFile(monthly_zip) as zf:
        result = parse_member(zf, "Prod224_2608_87654321_20260331_CIC.zip", monthly_zip.name)
    assert result["filing"]["document_name"].endswith("accounts/accounts.html")
    assert result["filing"]["company_number"] == "87654321"   # from the outer file name
    assert result["figures"][0]["net_assets"] == -2700


def test_audit_exempt_zip_uses_the_subsidiary_accounts(monthly_zip):
    with zipfile.ZipFile(monthly_zip) as zf:
        result = parse_member(zf, "Prod224_2608_11112222_20161231_AUDIT_EXEMPT.zip", monthly_zip.name)
    assert "subsidiary-accounts" in result["filing"]["document_name"]
    assert result["figures"][0]["cash"] == 7000