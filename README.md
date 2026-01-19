# Budget Engine (Public Template)

Public, sanitized version of a budgeting system that:

- Fetches transactions from Plaid (Sandbox recommended).
- Writes a normalized CSV (transactions + balances).
- Ingests data into a MySQL-backed budget schema.

This repo intentionally excludes:

- Real Plaid tokens, secrets, and account identifiers
- Personal financial CSVs/backups
- Any proprietary scraping/automation

## Setup

1. `cd structured2`
2. Copy `.env.example` to `.env` and fill in your values.
3. Create the required CSV inputs:
   - `plaid/tokens.csv` (based on `plaid/tokens.example.csv`)
   - `plaid/nameaccounts.csv` (based on `plaid/nameaccounts.example.csv`)
4. Run:
   - `python3 plaid/getData.py`
   - `python3 updatefromCSV.py`

## Notes

- Default outputs go to `structured2/data/` (gitignored).
- You can point the scripts elsewhere with `BUDGET_DATA_DIR` / `PLAID_*_CSV` env vars.

