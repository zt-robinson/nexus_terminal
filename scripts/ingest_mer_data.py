#!/usr/bin/env python3
"""Extract and consolidate EVE MER monthly ZIP files.

This script is intentionally stdlib-only so it can run in minimal Python installs.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, Iterable, List
from zipfile import ZipFile

MONTH_MAP = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Sept": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}


def parse_release_month(zip_name: str) -> str:
    """Return release month as YYYY-MM from MER zip filename."""
    m_numeric = re.search(r"EVEOnline_MER_(\d{6})\.zip$", zip_name)
    if m_numeric:
        yyyymm = m_numeric.group(1)
        return f"{yyyymm[:4]}-{yyyymm[4:]}"

    m_text = re.search(r"EVEOnline_MER_([A-Za-z]{3})(\d{4})\.zip$", zip_name)
    if m_text:
        mon = m_text.group(1).title()
        year = int(m_text.group(2))
        month = MONTH_MAP[mon]
        return f"{year:04d}-{month:02d}"

    m_text_alt = re.search(r"EVEOnline_MER_([A-Za-z]{4})(\d{4})\.zip$", zip_name)
    if m_text_alt:
        mon = m_text_alt.group(1).title()
        year = int(m_text_alt.group(2))
        month = MONTH_MAP[mon]
        return f"{year:04d}-{month:02d}"

    m_month_name = re.search(r"([A-Za-z]+)_(\d{4})_MER\.zip$", zip_name)
    if m_month_name:
        mon = m_month_name.group(1).strip().title()
        year = int(m_month_name.group(2))
        month = dt.datetime.strptime(mon[:3], "%b").month
        return f"{year:04d}-{month:02d}"

    raise ValueError(f"Cannot parse month from filename: {zip_name}")


def month_dir_name(release_month: str) -> str:
    return release_month.replace("-", "")


def sanitize_identifier(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name)
    if cleaned and cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned.lower()


def quote_ident(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def ensure_dirs(base_dir: Path) -> Dict[str, Path]:
    raw_dir = base_dir / "raw"
    extracted_dir = base_dir / "extracted"
    warehouse_dir = base_dir / "warehouse"
    manifest_dir = base_dir / "manifest"

    for p in (raw_dir, extracted_dir, warehouse_dir, manifest_dir):
        p.mkdir(parents=True, exist_ok=True)

    return {
        "raw": raw_dir,
        "extracted": extracted_dir,
        "warehouse": warehouse_dir,
        "manifest": manifest_dir,
    }


def extract_zip_data(zip_path: Path, extracted_root: Path, force: bool = False) -> Dict[str, object]:
    release_month = parse_release_month(zip_path.name)
    release_dir = extracted_root / month_dir_name(release_month)
    data_dir = release_dir / "data"

    extracted_files = 0
    skipped_files = 0

    with ZipFile(zip_path) as zf:
        # Older MER archives keep CSVs at zip root; newer archives place them in data/.
        data_members = [zi for zi in zf.infolist() if zi.filename.lower().endswith(".csv")]

        data_dir.mkdir(parents=True, exist_ok=True)
        for zi in data_members:
            out_path = data_dir / Path(zi.filename).name
            if out_path.exists() and not force:
                skipped_files += 1
                continue
            with zf.open(zi) as src, out_path.open("wb") as dst:
                dst.write(src.read())
            extracted_files += 1

    return {
        "zip": zip_path.name,
        "release_month": release_month,
        "release_dir": str(release_dir),
        "csv_extracted": extracted_files,
        "csv_skipped": skipped_files,
    }


def get_existing_columns(conn: sqlite3.Connection, table_name: str) -> List[str]:
    cur = conn.execute(f"PRAGMA table_info({quote_ident(table_name)})")
    return [row[1] for row in cur.fetchall()]


def ensure_table(conn: sqlite3.Connection, table_name: str, data_columns: Iterable[str]) -> None:
    data_columns = list(data_columns)
    quoted_data = ", ".join(f"{quote_ident(c)} TEXT" for c in data_columns)

    conn.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {quote_ident(table_name)} (
            release_month TEXT NOT NULL,
            source_zip TEXT NOT NULL,
            {quoted_data}
        )
        """
    )

    existing = set(get_existing_columns(conn, table_name))
    for col in data_columns:
        if col not in existing:
            conn.execute(f"ALTER TABLE {quote_ident(table_name)} ADD COLUMN {quote_ident(col)} TEXT")

    conn.execute(
        f"CREATE INDEX IF NOT EXISTS {quote_ident(f'idx_{table_name}_release_month')} "
        f"ON {quote_ident(table_name)}(release_month)"
    )


def load_csv_to_table(
    conn: sqlite3.Connection,
    csv_path: Path,
    table_name: str,
    release_month: str,
    source_zip: str,
) -> int:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return 0

        raw_fields = [sanitize_identifier(c.strip()) for c in reader.fieldnames]
        field_map = dict(zip(reader.fieldnames, raw_fields))

        # Ensure unique column names after sanitization.
        seen = {}
        for k, v in list(field_map.items()):
            if v in seen:
                seen[v] += 1
                field_map[k] = f"{v}_{seen[v]}"
            else:
                seen[v] = 1

        data_columns = [field_map[h] for h in reader.fieldnames]
        ensure_table(conn, table_name, data_columns)

        conn.execute(
            f"DELETE FROM {quote_ident(table_name)} WHERE release_month = ? AND source_zip = ?",
            (release_month, source_zip),
        )

        insert_cols = ["release_month", "source_zip"] + data_columns
        placeholders = ",".join(["?"] * len(insert_cols))
        col_sql = ", ".join(quote_ident(c) for c in insert_cols)
        sql = f"INSERT INTO {quote_ident(table_name)} ({col_sql}) VALUES ({placeholders})"

        rows = []
        inserted = 0
        for row in reader:
            payload = [release_month, source_zip]
            for header in reader.fieldnames:
                payload.append(row.get(header, ""))
            rows.append(payload)

            if len(rows) >= 5000:
                conn.executemany(sql, rows)
                inserted += len(rows)
                rows.clear()

        if rows:
            conn.executemany(sql, rows)
            inserted += len(rows)

        return inserted


def consolidate_to_sqlite(base_dir: Path, extracted_root: Path, db_path: Path, rebuild: bool = False) -> Dict[str, object]:
    if rebuild and db_path.exists():
        db_path.unlink()

    months_loaded = 0
    csv_files_loaded = 0
    total_rows = 0
    missing_data_dirs = []
    table_rows: Dict[str, int] = {}

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")

        release_dirs = sorted([p for p in extracted_root.iterdir() if p.is_dir()])
        for release_dir in release_dirs:
            release_month = f"{release_dir.name[:4]}-{release_dir.name[4:6]}"
            data_dir = release_dir / "data"
            if not data_dir.exists():
                missing_data_dirs.append(release_dir.name)
                continue

            csv_paths = sorted(data_dir.glob("*.csv"))
            if not csv_paths:
                missing_data_dirs.append(release_dir.name)
                continue

            zip_guess_numeric = base_dir / "raw" / f"EVEOnline_MER_{release_dir.name}.zip"
            source_zip = zip_guess_numeric.name
            if not zip_guess_numeric.exists():
                # Find any matching zip for the same release month.
                source_zip = ""
                for zp in sorted((base_dir / "raw").glob("*.zip")):
                    if parse_release_month(zp.name) == release_month:
                        source_zip = zp.name
                        break
                if not source_zip:
                    source_zip = f"unknown_{release_dir.name}.zip"

            for csv_path in csv_paths:
                table = sanitize_identifier(csv_path.stem)
                inserted = load_csv_to_table(conn, csv_path, table, release_month, source_zip)
                csv_files_loaded += 1
                total_rows += inserted
                table_rows[table] = table_rows.get(table, 0) + inserted

            months_loaded += 1
            conn.commit()
    finally:
        conn.close()

    return {
        "months_loaded": months_loaded,
        "csv_files_loaded": csv_files_loaded,
        "total_rows_loaded": total_rows,
        "missing_data_dirs": missing_data_dirs,
        "tables": table_rows,
        "db_path": str(db_path),
    }


def write_reports(manifest_dir: Path, extraction_report: List[Dict[str, object]], load_report: Dict[str, object]) -> None:
    ts = dt.datetime.now(dt.timezone.utc).isoformat()

    summary = {
        "generated_at_utc": ts,
        "extraction": {
            "zip_count": len(extraction_report),
            "csv_extracted": sum(int(x["csv_extracted"]) for x in extraction_report),
            "csv_skipped": sum(int(x["csv_skipped"]) for x in extraction_report),
        },
        "load": load_report,
    }

    (manifest_dir / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    with (manifest_dir / "extraction_manifest.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["zip", "release_month", "release_dir", "csv_extracted", "csv_skipped"],
        )
        writer.writeheader()
        writer.writerows(extraction_report)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and consolidate EVE MER data")
    parser.add_argument(
        "--base-dir",
        default=str(Path(__file__).resolve().parents[1] / "docs" / "eve-market-data"),
        help="Base directory containing raw/ extracted/ warehouse/ manifest/",
    )
    parser.add_argument("--extract-only", action="store_true", help="Only extract zip files")
    parser.add_argument("--load-only", action="store_true", help="Only load extracted CSVs into SQLite")
    parser.add_argument("--force-extract", action="store_true", help="Overwrite existing extracted CSV files")
    parser.add_argument("--rebuild-db", action="store_true", help="Delete and rebuild SQLite database")
    args = parser.parse_args()

    if args.extract_only and args.load_only:
        raise SystemExit("Use at most one of --extract-only or --load-only")

    base_dir = Path(args.base_dir).resolve()
    dirs = ensure_dirs(base_dir)
    raw_dir = dirs["raw"]
    extracted_dir = dirs["extracted"]
    warehouse_dir = dirs["warehouse"]
    manifest_dir = dirs["manifest"]
    db_path = warehouse_dir / "mer_history.sqlite"

    zip_paths = sorted(raw_dir.glob("*.zip"), key=lambda p: parse_release_month(p.name))

    extraction_report: List[Dict[str, object]] = []
    if not args.load_only:
        for zip_path in zip_paths:
            extraction_report.append(extract_zip_data(zip_path, extracted_dir, force=args.force_extract))

    load_report = {
        "months_loaded": 0,
        "csv_files_loaded": 0,
        "total_rows_loaded": 0,
        "missing_data_dirs": [],
        "tables": {},
        "db_path": str(db_path),
    }

    if not args.extract_only:
        load_report = consolidate_to_sqlite(base_dir, extracted_dir, db_path, rebuild=args.rebuild_db)

    if not args.load_only:
        write_reports(manifest_dir, extraction_report, load_report)
    else:
        # Keep summary current for load-only runs too.
        write_reports(manifest_dir, [], load_report)

    print(json.dumps({
        "base_dir": str(base_dir),
        "zip_files_seen": len(zip_paths),
        "extraction": {
            "zip_count": len(extraction_report),
            "csv_extracted": sum(int(x["csv_extracted"]) for x in extraction_report),
            "csv_skipped": sum(int(x["csv_skipped"]) for x in extraction_report),
        },
        "load": {
            "months_loaded": load_report["months_loaded"],
            "csv_files_loaded": load_report["csv_files_loaded"],
            "total_rows_loaded": load_report["total_rows_loaded"],
            "missing_data_dirs": len(load_report["missing_data_dirs"]),
            "tables": len(load_report["tables"]),
            "db_path": load_report["db_path"],
        },
    }, indent=2))


if __name__ == "__main__":
    main()
