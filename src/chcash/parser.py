"""Read one Companies House accounts document and pull out the figures.

Most documents are inline XBRL

each number
on the page is wrapped in a tag such as

    <ix:nonFraction name="core:CashBankOnHand" contextRef="cy_i" ...>45,678</ix:nonFraction>

The tag name says WHAT the number is, and the context ("cy_i") says WHEN it
applies (a date) and whether it has dimensions (for example "due within one
year"). A few older documents are plain XBRL (.xml), where the facts are
ordinary XML elements; this module reads both.

The main function is parse_filing(), which returns:

    {"filing":  {one dict describing the document},
     "figures": [one dict per balance sheet date: the current year and,
                 if present, the prior year comparatives]}
"""

import math
import re
from collections import Counter, defaultdict
from datetime import date

from lxml import etree

from .tags import (BALANCE_SHEET_FIELDS, FIELD_TAGS, FIGURE_FIELDS,
                  FILING_DIMENSIONS, FIXED_ASSET_PARTS, TEXT_TAGS, dims_match)

# Companies House file names look like Prod224_2608_00009918_20260215.html:
# run number, sequence, company number (8 characters), accounts made-up date.
FILE_NAME_RE = re.compile(r"Prod\d+_\d+_([A-Z0-9]{8})_(\d{8})")

XML_PARSER = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False,
                             no_network=True)

# Formats meaning "this number is zero", whatever the text says
ZERO_FORMATS = {"zerodash", "fixed-zero", "fixedzero", "nocontent"}
DASHES = {"-", "\u2013", "\u2014", "\u2012", "\u2212"}


def local_name(name):
    """'{http://...}CashBankOnHand' or 'core:CashBankOnHand' -> 'CashBankOnHand'."""
    if not name:
        return ""
    if "}" in name:
        return name.rsplit("}", 1)[1]
    return name.rsplit(":", 1)[-1]


def parse_file_name(name):
    """Company number and made-up date from a Companies House file name.

    >>> parse_file_name("Prod224_2608_SC123456_20260331.html")
    ('SC123456', datetime.date(2026, 3, 31))
    """
    match = FILE_NAME_RE.search(name or "")
    if not match:
        return None, None
    digits = match.group(2)
    try:
        made_up = date(int(digits[:4]), int(digits[4:6]), int(digits[6:]))
    except ValueError:
        made_up = None
    return match.group(1), made_up


def parse_number(text, fmt=None, scale=None, sign=None):
    """Turn the text of an ix:nonFraction tag into a float.

    fmt   -- the tag's "format" attribute, e.g. "ixt:num-dot-decimal"
    scale -- power of ten the shown number is multiplied by ("3" = thousands)
    sign  -- "-" if the value is negative (brackets on the page are not part of the text)
    Returns None if the text isn't a number.
    """
    fmt = local_name((fmt or "").lower())
    text = (text or "").strip()
    if fmt in ZERO_FORMATS or text in DASHES:
        value = 0.0
    elif not text:
        return None
    else:
        if "comma-decimal" in fmt or "commadecimal" in fmt:
            # 1.234,56 -> 1234.56
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
        text = re.sub(r"[^0-9.]", "", text)  # drop spaces, currency signs, etc.
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
        if not math.isfinite(value):
            return None
    if scale:
        try:
            value *= 10 ** int(scale)
        except ValueError:
            pass
    if sign == "-":
        value = -value
    return value


def parse_boolean(text, fmt=None):
    """EntityDormantTruefalse -> True / False / None (unknown).

    The value can be given by the format ("ixt:booleanfalse", "ixt:fixed-true")
    or by the text itself ("true" / "false").
    """
    fmt = local_name((fmt or "").lower())
    if fmt in {"booleantrue", "fixed-true"}:
        return True
    if fmt in {"booleanfalse", "fixed-false"}:
        return False
    text = (text or "").strip().lower()
    if text.startswith("true"):
        return True
    if text.startswith("false"):
        return False
    return None


def _to_date(text):
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def _clean_text(element, limit=300):
    return " ".join("".join(element.itertext()).split())[:limit]


def _read_contexts(root):
    """context id -> (start date, end date, dimensions).

    An instant context has no start date. Dimensions are a frozenset of
    (dimension, member) pairs, empty for a plain total.
    """
    contexts = {}
    for ctx in root.iter("{*}context"):
        instant = ctx.find(".//{*}instant")
        end = ctx.find(".//{*}endDate")
        start = ctx.find(".//{*}startDate")
        end_date = _to_date((instant if instant is not None else end).text) \
            if (instant is not None or end is not None) else None
        start_date = _to_date(start.text) if (start is not None and instant is None) else None
        dims = set()
        for member in ctx.iter("{*}explicitMember"):
            dims.add((local_name(member.get("dimension")), local_name((member.text or "").strip())))
        for member in ctx.iter("{*}typedMember"):
            dims.add((local_name(member.get("dimension")), "typed:" + _clean_text(member, 50)))
        dims.discard(("OriginalRevisedDataDimension", "Original"))
        contexts[ctx.get("id")] = (start_date, end_date, frozenset(dims))
    return contexts


def _taxonomy_label(uri):
    """Namespace of a fact -> short taxonomy name, e.g. 'FRC 2025-01-01'."""
    match = re.search(r"xbrl\.frc\.org\.uk/fr/(\d{4}-\d{2}-\d{2})", uri)
    if match:
        return "FRC " + match.group(1)
    match = re.search(r"xbrl\.org/uk/gaap/core/(\d{4}-\d{2}-\d{2})", uri)
    if match:
        return "UK GAAP " + match.group(1)
    return None


def _empty_filing(document_name, file_name):
    company_number, made_up_date = parse_file_name(file_name)
    filing = {
        "document_name": document_name,
        "company_number": company_number,
        "made_up_date": made_up_date,
        "period_start": None,
        "is_dormant": None,
        "taxonomy": None,
        "n_facts": 0,
        "n_conflicts": 0,
        "parse_ok": False,
        "parse_error": None,
    }
    filing.update({column: None for column in TEXT_TAGS.values()})
    filing.update({column: None for column in FILING_DIMENSIONS.values()})
    return filing


def parse_filing(content, document_name, file_name=None):
    """Parse one accounts document.

    content       -- the file's bytes
    document_name -- name to store (for a file inside a nested ZIP, the full path)
    file_name     -- the Companies House file name to take the company number
                     and made-up date from (defaults to document_name)
    """
    filing = _empty_filing(document_name, file_name or document_name)
    result = {"filing": filing, "figures": []}

    try:
        root = etree.fromstring(content, XML_PARSER)
    except (etree.XMLSyntaxError, ValueError) as error:
        filing["parse_error"] = f"not readable as XML: {error}"[:300]
        return result
    if root is None:
        filing["parse_error"] = "not readable as XML"
        return result

    contexts = _read_contexts(root)

    # numbers[tag][end date] -> list of (dimensions, value)
    numbers = defaultdict(lambda: defaultdict(list))
    seen = {}
    namespaces = Counter()
    filing_members = defaultdict(set)

    for element in root.iter():
        if not isinstance(element.tag, str):
            continue  # comments, processing instructions
        context_id = element.get("contextRef")
        if context_id is None:
            continue
        kind = local_name(element.tag)

        if kind in ("nonFraction", "nonNumeric"):          # inline XBRL
            qname = element.get("name") or ""
            prefix = qname.split(":", 1)[0] if ":" in qname else None
            namespace = element.nsmap.get(prefix, "")
            name = local_name(qname)
            is_number = kind == "nonFraction"
            if is_number:
                if element.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true":
                    continue
                value = parse_number("".join(element.itertext()), element.get("format"),
                                     element.get("scale"), element.get("sign"))
        elif element.tag.startswith("{http://www.xbrl.org/") and "inlineXBRL" in element.tag:
            continue                                         # other ix: elements
        else:                                                # plain XBRL fact
            namespace = element.tag[1:].split("}", 1)[0] if element.tag.startswith("{") else ""
            name = kind
            is_number = element.get("unitRef") is not None
            if is_number:
                try:
                    value = float((element.text or "").strip())
                except ValueError:
                    value = None

        start, end, dims = contexts.get(context_id, (None, None, frozenset()))

        # Dimension members that describe the whole filing (accounting standard, etc.)
        for dimension, member in dims:
            if dimension in FILING_DIMENSIONS:
                filing_members[FILING_DIMENSIONS[dimension]].add(member)

        if is_number:
            if value is None or end is None:
                continue
            filing["n_facts"] += 1
            namespaces[namespace] += 1
            key = (name, end, dims)
            if key in seen:
                if abs(seen[key] - value) > 0.5:
                    filing["n_conflicts"] += 1  # same fact, different value: keep the first
                continue
            seen[key] = value
            numbers[name][end].append((dims, value))
        else:
            if name == "EntityDormantTruefalse" and filing["is_dormant"] is None:
                filing["is_dormant"] = parse_boolean("".join(element.itertext()), element.get("format"))
            elif name in TEXT_TAGS and not filing[TEXT_TAGS[name]]:
                filing[TEXT_TAGS[name]] = _clean_text(element) or None

    for column, members in filing_members.items():
        filing[column] = "|".join(sorted(members))[:100]
    for namespace, _ in namespaces.most_common():
        label = _taxonomy_label(namespace)
        if label:
            filing["taxonomy"] = label
            break

    filing["parse_ok"] = True
    result["figures"] = _build_figures(numbers, filing["made_up_date"])

    # Period start: the most common start date of plain contexts ending on the balance sheet date
    if result["figures"]:
        current = result["figures"][0]["period_end"]
        starts = Counter(s for s, e, d in contexts.values() if e == current and s and not d)
        if starts:
            filing["period_start"] = starts.most_common(1)[0][0]
    return result


def _field_value(numbers, field, end):
    """The value of one field on one date, trying each tag in priority order."""
    for tag, rule in FIELD_TAGS[field]:
        for dims, value in numbers.get(tag, {}).get(end, []):
            if dims_match(dims, rule):
                return value
    return None


def _fixed_assets_from_parts(numbers, end):
    """Add up the fixed asset lines, for filings that don't tag a fixed assets total."""
    parts = [value for tag in FIXED_ASSET_PARTS
             for dims, value in numbers.get(tag, {}).get(end, []) if not dims]
    return sum(parts) if parts else None

def _build_figures(numbers, made_up_date):
    """One row per balance sheet date: the current year, then the prior year."""
    candidate_dates = {end for tag_dates in numbers.values() for end in tag_dates}
    rows = {}
    for end in candidate_dates:
        row = {field: _field_value(numbers, field, end) for field in FIGURE_FIELDS}
        if row["fixed_assets"] is None:
            row["fixed_assets"] = _fixed_assets_from_parts(numbers, end)
        n_balance_sheet = sum(row[field] is not None for field in BALANCE_SHEET_FIELDS)
        if n_balance_sheet:
            rows[end] = (n_balance_sheet, row)
    if not rows:
        return []

    # Current year: the made-up date in the file name, if it has figures
    current = made_up_date if made_up_date in rows else max(rows)
    # Prior year: the earlier date with the most balance sheet figures (latest if tied).
    # This skips odd dates such as the start of an equity reconciliation.
    earlier = [end for end in rows if end < current]
    prior = max(earlier, key=lambda end: (rows[end][0], end)) if earlier else None

    figures = []
    for role, end in (("current", current), ("prior", prior)):
        if end is None:
            continue
        row = rows[end][1]
        figures.append({"period_end": end, "period_role": role, **row})
    return figures