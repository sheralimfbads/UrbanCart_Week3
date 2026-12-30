"""T3: parse the POS values. Every function raises ValueError for a value it can't accept."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")

# allowed formats
CLOCK = r"[0-9]{2}:[0-9]{2}:[0-9]{2}"
LOCAL_ISO = re.compile(rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}} {CLOCK}")
LOCAL_EU = re.compile(rf"[0-9]{{2}}\.[0-9]{{2}}\.[0-9]{{4}} {CLOCK}")
WITH_OFFSET = re.compile(rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T{CLOCK}(Z|[+-][0-9]{{2}}:[0-9]{{2}})")
NUMBER = re.compile(r"-?[0-9]+([.,][0-9]+)?")


def parse_sold_at(text: str) -> dt.datetime:
    """'2026-12-05 14:40:47', '05.12.2026 14:40:47' (Tashkent), '2026-12-05T09:40:47Z',
    '2026-12-05T14:40:47+05:00'  ->  timezone-aware datetime in Asia/Tashkent."""
    if LOCAL_ISO.fullmatch(text):
        return dt.datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)
    if LOCAL_EU.fullmatch(text):
        return dt.datetime.strptime(text, "%d.%m.%Y %H:%M:%S").replace(tzinfo=TZ)
    if WITH_OFFSET.fullmatch(text):
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(TZ)
    raise ValueError(f"bad timestamp: {text!r}")


def business_date_of(ts: dt.datetime) -> dt.date:
    return (ts.astimezone(TZ) - dt.timedelta(hours=4)).date()


def parse_decimal(text: str) -> Decimal:
    if not NUMBER.fullmatch(text):
        raise ValueError(f"not a number: {text!r}")
    return Decimal(text.replace(",", "."))


def parse_qty(text: str, unit: str) -> Decimal:
    qty = parse_decimal(text)
    if qty == 0:
        raise ValueError("quantity is 0")
    if unit == "pcs" and qty != qty.to_integral_value():
        raise ValueError(f"pieces must be a whole number: {text!r}")
    return qty


def parse_price(text: str) -> Decimal:
    """Greater than 0."""
    price = parse_decimal(text)
    if price <= 0:
        raise ValueError(f"price must be greater than 0: {text!r}")
    return price


def parse_discount(text: str) -> Decimal:
    if text == "":
        return Decimal(0)
    if text.endswith("%"):
        discount = parse_decimal(text[:-1]) / 100
    else:
        discount = parse_decimal(text)
    if not 0 <= discount < 1:
        raise ValueError(f"discount out of range: {text!r}")
    return discount
