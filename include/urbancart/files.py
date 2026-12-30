"""T1-T2: find the POS files of a business day and decide whether enough stores have arrived."""
from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path

# S03.csv or S03_v2.csv
FILE_NAME = re.compile(r"([A-Z]+[0-9]+)(?:_V([0-9]+))?\.CSV", re.IGNORECASE)


def list_sales_files(landing_dir, business_date: dt.date) -> dict[str, Path]:

    folder = Path(landing_dir) / "sales" / business_date.isoformat()
    if not folder.is_dir():
        return {}

    files = {}
    versions = {}
    for path in folder.iterdir():
        match = FILE_NAME.fullmatch(path.name)
        if not match or not path.is_file() or path.stat().st_size == 0:
            continue
        store_id = match.group(1).upper()
        version = int(match.group(2) or 1)
        if version > versions.get(store_id, 0):
            versions[store_id] = version
            files[store_id] = path
    return files


def expected_stores(landing_dir, business_date: dt.date) -> list[str]:

    expected = []
    with open(Path(landing_dir) / "stores.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            opened = dt.date.fromisoformat(row["opened_on"].strip())
            closed_text = (row["closed_on"] or "").strip()
            closed = dt.date.fromisoformat(closed_text) if closed_text else None
            if opened <= business_date and (closed is None or business_date < closed):
                expected.append(row["store_id"].strip().upper())
    return sorted(expected)


def sales_ready(landing_dir, business_date: dt.date, min_share: float) -> bool:

    expected = expected_stores(landing_dir, business_date)
    if not expected:
        return True
    arrived = set(expected) & set(list_sales_files(landing_dir, business_date))
    return len(arrived) / len(expected) >= min_share
