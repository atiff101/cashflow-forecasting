"""Checks that the Python code and the SQL scripts agree with each other."""

import json
import re
from datetime import date
from pathlib import Path

from chcash.load import FIGURE_COLUMNS, FILING_COLUMNS, figure_rows, filing_rows, to_json
from chcash.tags import FIELD_TAGS, FIGURE_FIELDS

SCHEMA = (Path(__file__).parents[1] / "sql" / "02_create_tables.sql").read_text()


def table_columns(table):
    """Column names in a CREATE TABLE statement of 02_create_tables.sql."""
    body = re.search(rf"CREATE TABLE dbo\.{table} \((.*?)\n\);", SCHEMA, re.S).group(1)
    return {line.split()[0] for line in body.splitlines()
            if line.strip() and not line.strip().startswith(("CONSTRAINT", "--"))}


def test_every_figure_field_has_a_column():
    assert set(FIGURE_COLUMNS) == table_columns("figures")


def test_every_filing_field_has_a_column():
    assert set(FILING_COLUMNS) <= table_columns("filings")


def test_field_tags_are_listed_once():
    assert len(FIGURE_FIELDS) == len(set(FIGURE_FIELDS)) == len(FIELD_TAGS)


def test_json_for_sql_server():
    results = [{
        "filing": {"document_name": "a.html", "made_up_date": date(2025, 12, 31),
                   "parse_ok": True, "is_dormant": None},
        "figures": [{"period_end": date(2025, 12, 31), "period_role": "current",
                     "cash": 10.0, "debtors": float("inf")}],
    }]
    filings = json.loads(to_json(filing_rows(results)))
    assert filings[0]["made_up_date"] == "2025-12-31"
    assert filings[0]["is_dormant"] is None
    figures = json.loads(to_json(figure_rows(results, {"a.html": 7})))
    assert figures[0]["filing_id"] == 7
    assert figures[0]["cash"] == 10.0
    assert figures[0]["debtors"] is None          # infinity isn't valid JSON, so it becomes NULL