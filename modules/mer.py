import os
import sqlite3

DB_PATH = os.path.join(
    os.path.dirname(__file__),
    "..", "docs", "eve-market-data", "warehouse", "mer_history.sqlite"
)

BAND_ORDER = ["High Sec", "Low Sec", "Null Sec", "Pochven", "Wormhole"]


def get_mining_history(months=24):
    """
    Returns monthly aggregated asteroid mining volume (Gm^3) by security band.
    Covers the last `months` calendar months from the most recent data point.
    """
    months = max(1, int(months))
    if not os.path.exists(DB_PATH):
        return {"labels": [], "series": {}, "warning": "MER database not found"}

    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        # Use the max available date as anchor so we never get an empty result
        # if the DB hasn't been updated recently.
        cur.execute(
            """
            SELECT
                strftime('%Y-%m', history_date) AS month,
                security_band,
                ROUND(SUM(CAST(asteroid_volume_mined AS REAL)) / 1e9, 3) AS asteroid_gm3
            FROM mining_history_by_security_band
            WHERE history_date >= (
                SELECT date(MAX(history_date), ?)
                FROM mining_history_by_security_band
            )
            GROUP BY month, security_band
            ORDER BY month ASC
            """,
            (f'-{months} months',),
        )
        rows = cur.fetchall()
    except sqlite3.Error:
        return {"labels": [], "series": {}, "warning": "MER database is not initialized"}
    finally:
        conn.close()

    pivot = {}
    bands_seen = set()
    for month, band, vol in rows:
        bands_seen.add(band)
        pivot.setdefault(month, {})[band] = float(vol) if vol else 0.0

    labels = sorted(pivot.keys())
    series = {}
    for band in BAND_ORDER:
        if band in bands_seen:
            series[band] = [pivot[m].get(band, 0.0) for m in labels]

    return {"labels": labels, "series": series}


def get_mer_status():
    """Return lightweight MER warehouse status for the dashboard shell."""
    if not os.path.exists(DB_PATH):
        return {"available": False, "warning": "MER database not found"}

    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            WITH monthly_band AS (
                SELECT
                    strftime('%Y-%m', history_date) AS month,
                    security_band,
                    SUM(CAST(asteroid_volume_mined AS REAL)) / 1e9 AS asteroid_gm3
                FROM mining_history_by_security_band
                GROUP BY month, security_band
            )
            SELECT month, security_band, ROUND(asteroid_gm3, 3)
            FROM monthly_band
            WHERE month = (SELECT MAX(month) FROM monthly_band)
            ORDER BY asteroid_gm3 DESC
            """
        )
        band_rows = cur.fetchall()

        cur.execute(
            """
            SELECT
                month,
                ROUND(SUM(asteroid_gm3), 3) AS total_gm3
            FROM (
                SELECT
                    strftime('%Y-%m', history_date) AS month,
                    security_band,
                    SUM(CAST(asteroid_volume_mined AS REAL)) / 1e9 AS asteroid_gm3
                FROM mining_history_by_security_band
                GROUP BY month, security_band
            )
            GROUP BY month
            ORDER BY month DESC
            LIMIT 2
            """
        )
        month_rows = cur.fetchall()
    except sqlite3.Error:
        return {"available": False, "warning": "MER database is not initialized"}
    finally:
        conn.close()

    if not band_rows:
        return {"available": False, "warning": "MER database contains no mining history"}

    latest_month = band_rows[0][0]
    top_band = band_rows[0][1]
    top_band_volume = float(band_rows[0][2] or 0.0)
    latest_total = float(month_rows[0][1] or 0.0) if month_rows else 0.0
    month_over_month_pct = None
    if len(month_rows) > 1 and month_rows[1][1]:
        previous_total = float(month_rows[1][1] or 0.0)
        if previous_total > 0:
            month_over_month_pct = round(((latest_total - previous_total) / previous_total) * 100, 2)

    return {
        "available": True,
        "latest_month": latest_month,
        "top_band": top_band,
        "top_band_volume_gm3": top_band_volume,
        "latest_total_asteroid_gm3": latest_total,
        "month_over_month_pct": month_over_month_pct,
    }
