"""T7: the daily report that operations reads every morning."""
from __future__ import annotations

import datetime as dt


def build_report(conn, business_date: dt.date, expected: list[str], files: dict) -> dict:
    day = (business_date,)
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT store_id, rows_loaded, rows_rejected, duplicates
                           FROM urbancart.load_audit WHERE business_date = %s""", day)
            audit = cur.fetchall()
            cur.execute("""SELECT reason, COUNT(*) FROM urbancart.rejects
                           WHERE business_date = %s GROUP BY reason""", day)
            reasons = dict(cur.fetchall())
            cur.execute("""SELECT COALESCE(SUM(net_amount), 0) FROM urbancart.daily_store_sales
                           WHERE business_date = %s""", day)
            net_amount = cur.fetchone()[0]
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    loaded = sorted(row[0] for row in audit)
    return {
        "business_date": business_date.isoformat(),
        "expected_stores": sorted(expected),
        "loaded_stores": loaded,
        "missing_stores": sorted(set(expected) - set(loaded)),
        "ignored_files": sorted(path.name for store, path in files.items() if store not in expected),
        "rows_loaded": sum(row[1] for row in audit),
        "rows_rejected": sum(row[2] for row in audit),
        "duplicates": sum(row[3] for row in audit),
        "rejects_by_reason": dict(sorted(reasons.items())),
        "net_amount": f"{net_amount:.2f}",
    }
