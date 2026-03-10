# Nexus Terminal

`Nexus Terminal` is a local Flask app for EVE Online market and mining intelligence. It combines live ESI market data with locally ingested CCP Monthly Economic Report (MER) data to support region monitoring, ore valuation, and economic analysis workflows.

Planned GitHub repository:
- `https://github.com/zt-robinson/nexus_terminal.git`

## Current App State

The current UI is centered on two working areas:

- `Dashboard`
  - high-level mining and market headline signals
  - MER mining climate context
  - best-hub and top-ore summaries

- `Raw Materials`
  - live ore valuation across major trade hubs
  - ore-family grids and detail views
  - raw vs compressed comparison
  - ESI market-history charts

The `Market and Trade` page is currently a layout-first mock for a future market-monitoring dashboard. It is not wired to final MER index or trade-execution logic yet.

## Project Layout

```text
eve-market/
|-- app.py
|-- modules/
|   |-- auth.py
|   |-- market.py
|   |-- mer.py
|   |-- miners.py
|   |-- scanner.py
|   `-- wallet.py
|-- scripts/
|   `-- ingest_mer_data.py
|-- templates/
|   `-- index.html
|-- docs/
|   `-- eve-market-data/
|       |-- raw/
|       |-- extracted/
|       |-- manifest/
|       `-- warehouse/
|-- requirements.txt
`-- README.md
```

## Requirements

- Python 3.10+
- An EVE developer application for ESI OAuth

## Environment

Create a local `.env` in the repo root:

```powershell
ESI_BASE_URL=https://esi.evetech.net/latest
ESI_CLIENT_ID=your_client_id_here
ESI_CLIENT_SECRET=your_client_secret_here
ESI_CALLBACK_URL=http://localhost:8080/callback
```

Notes:

- `.env` is ignored by git.
- local token data is stored under `data/` and is also ignored by git.

## Install

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```powershell
python app.py
```

Then open:

- `http://127.0.0.1:5000`

## MER Data Workflow

MER storage is local-only and intentionally ignored by git.

Expected storage paths:

- `docs/eve-market-data/raw/` for downloaded CCP ZIPs
- `docs/eve-market-data/extracted/` for extracted CSVs
- `docs/eve-market-data/warehouse/mer_history.sqlite` for the SQLite warehouse
- `docs/eve-market-data/manifest/` for ingest metadata

### Ingest Commands

Extract downloaded ZIPs:

```powershell
python scripts\ingest_mer_data.py --extract-only
```

Load extracted CSVs into SQLite:

```powershell
python scripts\ingest_mer_data.py --load-only
```

Rebuild the SQLite database from extracted files:

```powershell
python scripts\ingest_mer_data.py --load-only --rebuild-db
```

## GitHub Prep Notes

The following are intentionally not committed:

- `.env`
- `data/`
- local MER raw/extracted/warehouse data under `docs/eve-market-data/`
- virtualenv and Python cache files

This means a fresh clone will need:

- local ESI credentials
- local authentication flow
- optional MER ZIP downloads and SQLite ingest if MER-backed views are needed

## Near-Term Direction

- wire official MER economic index history into `Market and Trade`
- add reconstructed live index estimates from ESI + SDE-derived baskets
- expand market monitoring from ore-centric views into broader regional trade conditions
