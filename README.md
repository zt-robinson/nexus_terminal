# EVE Market Tool

A local Flask app for EVE Online mining and market analysis. The project combines live ESI market data with CCP Monthly Economic Report (MER) history loaded into a local SQLite warehouse.

## Current Focus

The current UI is centered on mining intelligence:
- Browse compressed ores with static location/security metadata
- Pull live sell prices across the five major trade hubs
- Compare ISK per m3 and best-value hubs for miners
- View recent MER mining history by security band
- Open per-ore market history charts from ESI regional history
- Show the authenticated character wallet balance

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

## Setup

### Prerequisites
- Python 3.10+
- An EVE developer application for ESI OAuth

### Environment
Create `.env` in the repo root:

```powershell
ESI_BASE_URL=https://esi.evetech.net/latest
ESI_CLIENT_ID=your_client_id_here
ESI_CLIENT_SECRET=your_client_secret_here
ESI_CALLBACK_URL=http://localhost:8080/callback
```

### Install
```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

## Running The App

```powershell
python app.py
```

Then open `http://127.0.0.1:5000`.

## MER Data Workflow

The MER warehouse is local-only and is intentionally ignored by git.

Expected storage location:
- `docs/eve-market-data/raw/` for original CCP ZIPs
- `docs/eve-market-data/extracted/` for per-month CSV extraction
- `docs/eve-market-data/warehouse/mer_history.sqlite` for the consolidated SQLite database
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

## Notes

- The mining history view depends on the local MER SQLite database.
- If the MER database is missing or not initialized, the app now returns an empty result instead of crashing.
- Raw MER data and the generated SQLite database are not meant to be committed to the repository.
