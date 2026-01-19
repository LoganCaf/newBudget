# Budget Automation (Structured2)

Python scripts that:

- Pull transactions and balances from Plaid (recommended: Sandbox for demos).
- Store results as CSVs for ingestion.
- Ingest/update accounts + transactions into a MySQL-backed budget database.

## Security / Publishing

Do not commit secrets or personal finance data.

- Credentials are read from environment variables (see `.env.example`).
- Keep data under `./data/` (default) and keep it out of git.
- If this repository was ever pushed with real keys/tokens, rotate them and rewrite git history before making it public.

## Quick Start (safe demo)

1. Copy `.env.example` to `.env` and fill in:
   - `PLAID_CLIENT_ID`, `PLAID_SECRET`, `PLAID_ENV=sandbox`
   - DB settings (`BUDGET_DB_*`)
2. Create data files (examples live in `plaid/`):
   - `plaid/tokens.csv` (based on `plaid/tokens.example.csv`)
   - `plaid/nameaccounts.csv` (based on `plaid/nameaccounts.example.csv`)
3. Run:
   - `python3 plaid/getData.py`
   - `python3 updatefromCSV.py`

## Notes

- The scripts currently target a WordPress/MySQL schema in `SQLAccess.py`. If you split into a public repo, keep the schema + app logic but replace credentials and any personal CSVs with sandbox/sample data.

