r"""Parse the monthly ZIP files and load them into SQL Server.

How it works
1. Several worker processes each open the ZIP and parse documents in parallel.
2. Results are collected in batches of 5,000 documents.
3. Each batch goes to SQL Server as one piece of JSON text. SQL Server's
   OPENJSON turns it back into rows, so a whole batch is inserted with one
   statement and the column types are declared in SQL.
4. load_log records each ZIP once it is fully loaded, so running --all again
   skips the months already done. A ZIP that was only partly loaded (a crash,
   or --limit) is cleared and loaded again.
"""

import argparse
import json
import math
import os
import sys
import time
import zipfile
from collections import Counter
from datetime import date
from multiprocessing import Pool
from pathlib import Path

from . import config
from .archive import list_members, parse_member
from .tags import FIGURE_FIELDS

BATCH_SIZE = 5000
DEFAULT_WORKERS = max(1, (os.cpu_count() or 2) - 1) 

# Column -> SQL Server type. These must match sql/02_create_tables.sql.
FILING_COLUMNS = {
    "source_zip": "NVARCHAR(200)",
    "document_name": "NVARCHAR(400)",
    "company_number": "CHAR(8)",
    "made_up_date": "DATE",
    "period_start": "DATE",
    "company_name": "NVARCHAR(300)",
    "is_dormant": "BIT",
    "accounting_standard": "NVARCHAR(100)",
    "accounts_type": "NVARCHAR(100)",
    "audit_status": "NVARCHAR(100)",
    "legal_form": "NVARCHAR(100)",
    "taxonomy": "NVARCHAR(50)",
    "software": "NVARCHAR(300)",
    "n_facts": "INT",
    "n_conflicts": "INT",
    "parse_ok": "BIT",
    "parse_error": "NVARCHAR(300)",
}
FIGURE_COLUMNS = {
    "filing_id": "BIGINT",
    "period_end": "DATE",
    "period_role": "VARCHAR(7)",
    **{field: "FLOAT" for field in FIGURE_FIELDS},
}


def openjson_insert(table, columns, output=None):
    """Build an INSERT ... SELECT ... FROM OPENJSON(?) statement for a table."""
    names = ", ".join(columns)
    with_lines = ",\n        ".join(f"{name} {sql_type} '$.{name}'" for name, sql_type in columns.items())
    output_line = f"\nOUTPUT {output}" if output else ""
    return (f"INSERT INTO {table} ({names}){output_line}\n"
            f"SELECT {names}\n"
            f"FROM OPENJSON(?)\n"
            f"    WITH (\n        {with_lines}\n    );")


INSERT_FILINGS = openjson_insert("dbo.filings", FILING_COLUMNS,
                                 output="INSERTED.filing_id, INSERTED.document_name")
INSERT_FIGURES = openjson_insert("dbo.figures", FIGURE_COLUMNS)


def _json_default(value):
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"can't turn {type(value).__name__} into JSON")


def to_json(rows):
    """Rows (dicts) -> JSON text for OPENJSON. Dates become 'YYYY-MM-DD'."""
    for row in rows:
        for key, value in row.items():
            if isinstance(value, float) and not math.isfinite(value):
                row[key] = None
    return json.dumps(rows, default=_json_default)


def filing_rows(results):
    return [{column: r["filing"].get(column) for column in FILING_COLUMNS} for r in results]


def figure_rows(results, filing_ids):
    """Figure rows for a batch, using the filing_id SQL Server gave each document."""
    rows = []
    for r in results:
        filing_id = filing_ids.get(r["filing"]["document_name"])
        if filing_id is None:
            continue
        for figures in r["figures"]:
            row = {"filing_id": filing_id}
            row.update({column: figures.get(column) for column in list(FIGURE_COLUMNS)[1:]})
            rows.append(row)
    return rows


#parsing

_worker_zip = None
_worker_zip_name = None


def _init_worker(zip_path):
    """Runs once in each worker process: open the ZIP once, not once per document."""
    global _worker_zip, _worker_zip_name
    _worker_zip = zipfile.ZipFile(zip_path)
    _worker_zip_name = Path(zip_path).name


def _parse_in_worker(member):
    return parse_member(_worker_zip, member, _worker_zip_name)


def zip_members(zip_path, limit=None):
    """The members of a ZIP to parse (first `limit` only, if given)."""
    with zipfile.ZipFile(zip_path) as zf:
        members, skipped = list_members(zf)
    if skipped:
        print(f"  skipping {sum(skipped.values()):,} files that aren't accounts documents: {dict(skipped)}")
    return members[:limit] if limit else members


def parse_members(zip_path, members, workers=DEFAULT_WORKERS):
    """Yield one parse result per member, using several processes."""
    zip_path = Path(zip_path)
    if workers <= 1:
        with zipfile.ZipFile(zip_path) as zf:
            for member in members:
                yield parse_member(zf, member, zip_path.name)
        return
    with Pool(workers, initializer=_init_worker, initargs=(str(zip_path),)) as pool:
        yield from pool.imap_unordered(_parse_in_worker, members, chunksize=64)


# database

def _delete_zip(conn, zip_name):
    cur = conn.cursor()
    cur.execute("""
        DELETE fg FROM dbo.figures AS fg
        JOIN dbo.filings AS f ON f.filing_id = fg.filing_id
        WHERE f.source_zip = ?;""", zip_name)
    cur.execute("DELETE FROM dbo.filings WHERE source_zip = ?;", zip_name)
    cur.execute("DELETE FROM dbo.load_log WHERE zip_name = ?;", zip_name)
    conn.commit()


def _insert_batch(conn, results):
    """Insert one batch of filings and their figures. Returns the number of figure rows."""
    cur = conn.cursor()
    cur.execute(INSERT_FILINGS, to_json(filing_rows(results)))
    filing_ids = {name: filing_id for filing_id, name in cur.fetchall()}
    rows = figure_rows(results, filing_ids)
    if rows:
        cur.execute(INSERT_FIGURES, to_json(rows))
    conn.commit()
    return len(rows)


def _add_new_companies(conn, zip_name):
    conn.cursor().execute("""
        INSERT INTO dbo.companies (company_number, company_name)
        SELECT f.company_number, MAX(f.company_name)
        FROM dbo.filings AS f
        WHERE f.source_zip = ?
          AND f.company_number IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM dbo.companies AS c
                          WHERE c.company_number = f.company_number)
        GROUP BY f.company_number;""", zip_name)
    conn.commit()


def load_zip(conn, zip_path, limit=None, reload=False, workers=DEFAULT_WORKERS):
    """Parse one monthly ZIP and load it into SQL Server."""
    zip_path = Path(zip_path)
    zip_name = zip_path.name
    row = conn.cursor().execute(
        "SELECT is_complete FROM dbo.load_log WHERE zip_name = ?;", zip_name).fetchone()
    if row and row[0] and not reload:
        print(f"{zip_name}: already loaded, skipping (use --reload to load it again)")
        return
    _delete_zip(conn, zip_name)  # clears a partial or earlier load

    print(f"{zip_name}: loading")
    members = zip_members(zip_path, limit)
    started = time.time()
    done = parsed = n_figures = 0
    batch = []
    for result in parse_members(zip_path, members, workers):
        batch.append(result)
        done += 1
        parsed += result["filing"]["parse_ok"]
        if len(batch) >= BATCH_SIZE:
            n_figures += _insert_batch(conn, batch)
            batch = []
            rate = done / (time.time() - started)
            print(f"  {done:,} / {len(members):,} documents  ({rate:,.0f} a second)")
    if batch:
        n_figures += _insert_batch(conn, batch)
    _add_new_companies(conn, zip_name)

    seconds = int(time.time() - started)
    conn.cursor().execute("""
        INSERT INTO dbo.load_log (zip_name, n_documents, n_parsed, n_figure_rows, seconds, is_complete)
        VALUES (?, ?, ?, ?, ?, ?);""",
        zip_name, done, parsed, n_figures, seconds, limit is None)
    conn.commit()
    print(f"  done: {done:,} documents, {parsed:,} parsed, {n_figures:,} figure rows, {seconds:,} s")


def summarise_zip(zip_path, limit=None, workers=DEFAULT_WORKERS):
    """Parse a ZIP without touching the database and print what was found."""
    zip_path = Path(zip_path)
    print(f"{zip_path.name}: dry run (nothing is written to the database)")
    members = zip_members(zip_path, limit)
    started = time.time()
    counts, taxonomies = Counter(), Counter()
    for r in parse_members(zip_path, members, workers):
        filing, figures = r["filing"], r["figures"]
        current = figures[0] if figures else {}
        counts["documents"] += 1
        counts["parsed"] += filing["parse_ok"]
        counts["with balance sheet figures"] += bool(figures)
        counts["with prior year figures"] += any(f["period_role"] == "prior" for f in figures)
        counts["with cash"] += current.get("cash") is not None
        counts["with net current assets"] += current.get("net_current_assets") is not None
        counts["marked dormant"] += bool(filing["is_dormant"])
        taxonomies[filing["taxonomy"] or "unknown"] += 1
    seconds = time.time() - started
    total = max(counts["documents"], 1)
    for label, n in counts.items():
        print(f"  {label:<28} {n:>9,}  ({100 * n / total:5.1f}%)")
    print("  taxonomies: " + ", ".join(f"{t} {n:,}" for t, n in taxonomies.most_common(5)))
    print(f"  {seconds:,.1f} s ({counts['documents'] / max(seconds, 0.001):,.0f} documents a second)")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m chcash.load",
        description="Parse Companies House monthly accounts ZIPs and load them into SQL Server.")
    parser.add_argument("zips", nargs="*", help="ZIP file(s) to load")
    parser.add_argument("--all", action="store_true", help=f"every ZIP in {config.DATA_DIR}")
    parser.add_argument("--limit", type=int, help="only the first N documents of each ZIP (for testing)")
    parser.add_argument("--dry-run", action="store_true", help="parse only and print a summary")
    parser.add_argument("--reload", action="store_true", help="load a ZIP again even if it's done")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"processes to parse with (default {DEFAULT_WORKERS})")
    args = parser.parse_args(argv)

    zips = [Path(z) for z in args.zips]
    if args.all:
        zips += sorted(config.DATA_DIR.glob("*.zip"))
    if not zips:
        parser.error(f"give at least one ZIP file, or --all to use every ZIP in {config.DATA_DIR}")
    missing = [z for z in zips if not z.exists()]
    if missing:
        parser.error("not found: " + ", ".join(str(z) for z in missing))

    if args.dry_run:
        for zip_path in zips:
            summarise_zip(zip_path, args.limit, args.workers)
        return 0

    from .db import get_connection
    conn = get_connection()
    try:
        for zip_path in zips:
            load_zip(conn, zip_path, args.limit, args.reload, args.workers)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())