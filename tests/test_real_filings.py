"""Compare the parser with numbers checked by hand in real filings.

The filings and expected values live in tests/fixtures/real/ (see the README there).
Each row of expected.csv becomes one test.
"""

import csv
from datetime import date
from pathlib import Path

import pytest

from chcash.parser import parse_filing

REAL = Path(__file__).parent / "fixtures" / "real"


def expected_rows():
    with open(REAL / "expected.csv", newline="") as f:
        return [row for row in csv.DictReader(f) if row.get("file")]


ROWS = expected_rows()


@pytest.mark.skipif(not ROWS, reason="no hand-checked filings in tests/fixtures/real/expected.csv yet")
@pytest.mark.parametrize("row", ROWS, ids=[f"{r['file'][:28]}-{r['field']}-{r['period_end']}" for r in ROWS])
def test_real_filing(row):
    result = parse_filing((REAL / row["file"]).read_bytes(), row["file"])
    period_end = date.fromisoformat(row["period_end"])
    figures = {f["period_end"]: f for f in result["figures"]}
    assert period_end in figures, f"no figures for {period_end}; found {sorted(figures)}"
    assert figures[period_end][row["field"]] == pytest.approx(float(row["expected"]))