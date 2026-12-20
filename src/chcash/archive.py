"""Read accounts documents straight from the monthly ZIP files, without extracting them.

Reading from the ZIP takes about 5 minutes a month, compared with about 80 minutes
from an extracted folder of 260,000+ small files. """

import io
import zipfile
from collections import Counter
from pathlib import PurePosixPath

from .parser import parse_filing
from .tags import BALANCE_SHEET_FIELDS

TOP_LEVEL_SUFFIXES = (".html", ".xhtml", ".htm", ".xml")
NESTED_SUFFIXES = (".html", ".xhtml", ".htm")
# Folders inside nested ZIPs that hold another company's accounts or no accounts at all
NESTED_SKIP_FOLDERS = {"agreement", "guarantee", "consolidated-accounts", "cic34", "meta-inf"}


def list_members(zf):
    """Names of the documents (and nested ZIPs) to parse in a monthly ZIP.

    Returns (names, skipped) where skipped counts the other files by extension.
    """
    names, skipped = [], Counter()
    for info in zf.infolist():
        if info.is_dir():
            continue
        lower = info.filename.lower()
        if lower.endswith(TOP_LEVEL_SUFFIXES) or lower.endswith(".zip"):
            names.append(info.filename)
        else:
            skipped[PurePosixPath(lower).suffix or "(none)"] += 1
    return names, skipped


def read_documents(zf, member):
    """The document(s) stored under one member, as a list of (document_name, bytes)."""
    if not member.lower().endswith(".zip"):
        return [(member, zf.read(member))]
    documents = []
    with zipfile.ZipFile(io.BytesIO(zf.read(member))) as inner:
        for info in inner.infolist():
            path = PurePosixPath(info.filename)
            if info.is_dir() or not info.filename.lower().endswith(NESTED_SUFFIXES):
                continue
            if any(part.lower() in NESTED_SKIP_FOLDERS for part in path.parts[:-1]):
                continue
            documents.append((f"{member}/{info.filename}", inner.read(info)))
    return documents


def _score(result):
    """How many balance sheet figures the current year has (to pick the real accounts)."""
    if not result["figures"]:
        return (result["filing"]["parse_ok"], 0)
    current = result["figures"][0]
    return (result["filing"]["parse_ok"], sum(current[f] is not None for f in BALANCE_SHEET_FIELDS))


def parse_member(zf, member, source_zip):
    """Parse one member of a monthly ZIP. Always returns exactly one result.

    For a nested ZIP every candidate document is parsed and the one with the
    most balance sheet figures is kept. The company number and made-up date
    always come from the member's own Companies House file name.
    """
    try:
        documents = read_documents(zf, member)
    except (zipfile.BadZipFile, KeyError, OSError) as error:
        documents, problem = [], f"could not read from ZIP: {error}"
    else:
        problem = "no accounts document inside nested ZIP"

    if documents:
        results = [parse_filing(content, name, file_name=member) for name, content in documents]
        best = max(results, key=_score)
    else:
        best = parse_filing(b"", member, file_name=member)
        best["filing"]["parse_error"] = problem
    best["filing"]["source_zip"] = source_zip
    return best