"""T4: read one POS file into valid rows and rejects."""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import parsing


@dataclass
class Batch:
    file_name: str
    rows: list[dict] = field(default_factory=list)       # valid, de-duplicated lines
    rejects: list[tuple[int, str]] = field(default_factory=list)   # (line_number, reason)
    rows_read: int = 0
    duplicates: int = 0


def load_catalog(landing_dir) -> dict[str, str]:
    with open(Path(landing_dir) / "catalog" / "products.csv", newline="", encoding="utf-8") as f:
        return {r["sku"].strip().upper(): r["unit"].strip() for r in csv.DictReader(f)}


def read_sales_file(path, business_date: dt.date, catalog: dict[str, str]) -> Batch:
    path = Path(path)
    batch = Batch(file_name=path.name)
    seen: set[tuple[str, int]] = set()

    # utf-8-sig removes the BOM if the file has one
    with open(path, newline="", encoding="utf-8-sig") as f:
        delimiter = ";" if ";" in f.readline() else ","
        f.seek(0)
        reader = csv.DictReader(f, delimiter=delimiter)

        for raw in reader:
            batch.rows_read += 1
            row, reason = _check_row(raw, business_date, catalog)
            if reason:
                batch.rejects.append((reader.line_num, reason))
                continue
            key = (row["receipt_id"], row["line_no"])
            if key in seen:
                batch.duplicates += 1
                continue
            seen.add(key)
            batch.rows.append(row)
    return batch


def _check_row(raw: dict, business_date: dt.date, catalog: dict[str, str]):
    try:
        sold_at = parsing.parse_sold_at(raw.get("sold_at") or "")
    except ValueError:
        return None, "BAD_TIMESTAMP"

    if parsing.business_date_of(sold_at) != business_date:
        return None, "WRONG_DATE"

    sku = "".join((raw.get("sku") or "").split()).upper()
    if sku not in catalog:
        return None, "UNKNOWN_SKU"

    try:
        qty = parsing.parse_qty(raw.get("qty") or "", catalog[sku])
    except ValueError:
        return None, "BAD_QTY"

    try:
        unit_price = parsing.parse_price(raw.get("unit_price") or "")
    except ValueError:
        return None, "BAD_PRICE"

    try:
        discount = parsing.parse_discount(raw.get("discount") or "")
    except ValueError:
        return None, "BAD_DISCOUNT"

    amount = (qty * unit_price * (1 - discount)).quantize(Decimal("0.01"), ROUND_HALF_UP)

    return {
        "receipt_id": raw["receipt_id"].strip(),
        "line_no": int(raw["line_no"]),
        "sold_at": sold_at,
        "sku": sku,
        "qty": qty,
        "unit_price": unit_price,
        "discount": discount,
        "amount": amount,
        "payment": (raw.get("payment") or "").strip().upper(),
    }, None
