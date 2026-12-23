"""Download the missing months of accounts and make one ZIP for each month.

Companies House stopped offering older accounts files in December 2026. The
missing months (January to June and October 2026) come from an unofficial copy
of its daily files, run by Companies Catalogue:
https://www.companiescatalogue.co.uk/ftp/browser/prod223
"""

import argparse
import copy
import json
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

SITE = "https://s3.companiescatalogue.co.uk"
MONTHS = {  
    "January2026": ("2026-01-02", "2026-02-01"),
    "February2026": ("2026-02-02", "2026-03-01"),
    "March2026": ("2026-03-02", "2026-04-01"),
    "April2026": ("2026-04-02", "2026-05-01"),
    "May2026": ("2026-05-02", "2026-06-01"),
    "June2026": ("2026-06-02", "2026-07-01"),
    "October2026": ("2026-10-02", "2026-11-01"),
}
DATA = Path(__file__).resolve().parents[1] / "data"
RAW, DAILY = DATA / "raw", DATA / "daily"


def fetch(url, target, resume=False):
    """Download one file with curl, which is built into Windows 11."""
    command = [shutil.which("curl") or "curl", "-f", "-L", "--retry", "5", "-o", str(target), url]
    if resume:
        command[1:1] = ["-C", "-"]
    return subprocess.run(command).returncode == 0


def get_index():
    """The site's list of files, as a list of {path, size_bytes, ...}."""
    index_file = DATA / "all-files.json"
    if not fetch(f"{SITE}/all-files.json", index_file):
        sys.exit("Couldn't download the list of files. Try again later.")
    try:
        return json.loads(index_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        sys.exit("The list of files didn't download properly. Run the script again.")


def daily_files(index):
    """Month -> list of (date, file name, path, size) for the daily files that make it up."""
    months = {month: [] for month in MONTHS}
    for entry in index:
        parts = entry["path"].strip("/").split("/")  
        if len(parts) == 6 and parts[1] == "prod223" and parts[5].lower().endswith(".zip"):
            day = "-".join(parts[2:5])
            for month, (first, last) in MONTHS.items():
                if first <= day <= last:
                    months[month].append((day, parts[5], entry["path"], entry["size_bytes"]))
    return {month: sorted(files) for month, files in months.items()}


def monthly_zip(month):
    return RAW / f"Accounts_Monthly_Data-{month}.zip"


def move_daily_files_out_of_raw():
    """Keep daily files out of data/raw, or the loader would load those filings twice."""
    for path in RAW.glob("*Prod223_*.*"):
        name = re.search(r"Prod223_\d+\.(zip|part)$", path.name)
        if name and not (DAILY / name[0]).exists():
            path.replace(DAILY / name[0])
            print(f"Moved {path.name} from data/raw to data/daily")


def download(files):
    """Download the daily files we don't have yet. Returns the names that didn't finish."""
    failed = []
    for number, (day, name, path, size) in enumerate(files, start=1):
        target = DAILY / name
        if target.exists() and target.stat().st_size == size:
            continue
        print(f"\n[{number}/{len(files)}] {day} {name} ({size / 1024 ** 2:,.0f} MB)")
        part = target.with_suffix(".part")
        if part.exists() and part.stat().st_size >= size:
            part.unlink()
        if fetch(SITE + path, part, resume=True) and part.stat().st_size == size:
            part.replace(target)
        else:
            failed.append(name)
    return failed


def copy_member(source, info, target):
    """Copy one file between ZIPs as it is, without unpacking it, which is much faster."""
    source.fp.seek(info.header_offset)
    header = source.fp.read(30)
    name_length, extra_length = struct.unpack("<HH", header[26:30])
    source.fp.seek(name_length + extra_length, 1)
    data = source.fp.read(info.compress_size)

    new = copy.copy(info)
    new.extra = b""
    new.flag_bits &= ~0x08        
    target.fp.seek(target.start_dir)
    new.header_offset = target.fp.tell()
    target.fp.write(new.FileHeader())
    target.fp.write(data)
    target.start_dir = target.fp.tell()
    target.filelist.append(new)
    target.NameToInfo[new.filename] = new
    target._didModify = True


def combine(month, files):
    """Put every filing from the month's daily ZIPs into one monthly ZIP."""
    target = monthly_zip(month)
    part = target.with_suffix(".part")              
    expected = 0
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as out:
        for _, name, _, _ in files:
            with zipfile.ZipFile(DAILY / name) as daily:
                for info in daily.infolist():
                    if info.is_dir():
                        continue
                    if info.filename in out.NameToInfo:
                        raise ValueError(f"{info.filename} is in more than one daily file")
                    copy_member(daily, info, out)
                    expected += 1
    with zipfile.ZipFile(part) as check:
        names = check.namelist()
        if len(names) != expected:
            raise ValueError(f"{target.name} has {len(names):,} filings, expected {expected:,}")
        for name in names[::max(1, len(names) // 200)]:
            check.read(name)
    part.replace(target)
    print(f"Made {target.name} from {len(files)} daily files: {expected:,} filings")


def main():
    parser = argparse.ArgumentParser(description="Download the missing months and make monthly ZIPs.")
    parser.add_argument("--download", action="store_true", help="download the files (default: only check)")
    args = parser.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    DAILY.mkdir(parents=True, exist_ok=True)
    months = daily_files(get_index())

    print("\nMonth          Files      Size")
    for month, files in months.items():
        size = sum(f[3] for f in files) / 1024 ** 3
        note = "already made" if monthly_zip(month).exists() else "" if files else "MISSING"
        print(f"{month:<13} {len(files):>6}   {size:.1f} GiB   {note}")
    if not args.download:
        print("\nNothing downloaded yet. Add --download to download these files.")
        return

    move_daily_files_out_of_raw()
    unfinished = []
    for month, files in months.items():
        if monthly_zip(month).exists() or not files:
            continue
        print(f"\n--- {month} ---")
        failed = download(files)
        if failed:
            unfinished.append(month)
            print(f"{month} isn't finished. Still needed: {', '.join(failed)}")
        else:
            combine(month, files)
    if unfinished:
        print(f"\nRun the script again to finish: {', '.join(unfinished)}")
    else:
        print("\nAll done. The monthly ZIPs are in data/raw.")


if __name__ == "__main__":
    main()