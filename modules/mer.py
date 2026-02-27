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
