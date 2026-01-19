"""
Fetch transactions from Plaid and write them to a CSV for downstream ingestion.

This script intentionally avoids hardcoding credentials. Configure via env vars:
- PLAID_CLIENT_ID / PLAID_SECRET
- PLAID_ENV: sandbox|development|production (default: sandbox)
- PLAID_TOKENS_CSV: CSV with columns: account, token (access_token)
- PLAID_ACCOUNT_NAMES_CSV: CSV mapping account_id -> human-friendly name
- PLAID_TRANSACTIONS_CSV: output CSV path

Recommended: use Plaid Sandbox for demos/public repos.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import BudgetConfig  # noqa: E402
from Helpers import oldest, today, updateBalance  # noqa: E402


def accLookUp(acc):
    try:
        return list(accountNames.loc[accountNames["account_id"]==acc["account_id"],"name"])[0]
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        print(acc)
        sys.exit(1)  # kills program with exit code 1

def _require(value: str | None, name: str) -> str:
    if value and value.strip():
        return value.strip()
    raise SystemExit(f"Missing required environment variable: {name}")

cfg = BudgetConfig.load()
PLAID_CLIENT_ID = _require(cfg.plaid_client_id, "PLAID_CLIENT_ID")
PLAID_SECRET = _require(cfg.plaid_secret, "PLAID_SECRET")

urlT = f"{cfg.plaid_base_url}/transactions/get"
urlI = f"{cfg.plaid_base_url}/investments/transactions/get"

# Define the headers
headers = {
    'Content-Type': 'application/json',
}

cfg.data_dir.mkdir(parents=True, exist_ok=True)

accountNames = pd.read_csv(cfg.plaid_account_names_csv)
tokenDatas = pd.read_csv(cfg.plaid_tokens_csv)
allTransactions = pd.DataFrame(columns=["plaid_id", "date", "description", "amount", "account"])

for ind in tokenDatas.index:
    # Define the request payload
    payload = {
        'client_id': PLAID_CLIENT_ID,
        'secret': PLAID_SECRET,
        'access_token': tokenDatas.loc[ind,"token"],
        'start_date': oldest.strftime("%Y-%m-%d"),  # replace with your desired start date
        'end_date': today.strftime("%Y-%m-%d"),  # replace with your desired end date
    }

    # Make the request
    response = requests.post(urlT, headers=headers, data=json.dumps(payload))

    # Parse the response
    transactions = response.json()
    if response.status_code >= 400 or "error_code" in transactions:
        raise SystemExit(f"Plaid error: {transactions}")
    for acc in transactions['accounts']:
        bal = acc["balances"]["current"]
        if acc["type"] == "credit":
            bal *= -1
        updateBalance(accLookUp(acc),str(bal))
    for transaction in transactions['transactions']:
        description = transaction["name"]
        if transaction["location"]["city"] != None:
            description += " " + transaction["location"]["city"]
        row = {
        "plaid_id": transaction["transaction_id"],
        "date": transaction["date"],
        "description": description,
        "amount": -transaction["amount"],
        "account": accLookUp(transaction)
        }
        allTransactions = pd.concat([allTransactions, pd.DataFrame([row])], ignore_index=True)
    if tokenDatas.loc[ind,"account"] == "Schwab":
        # Make the request
        response = requests.post(urlI, headers=headers, data=json.dumps(payload))
        # Parse the response
        transactions = response.json()

        for transaction in transactions['investment_transactions']:
            description = transaction["name"]
            description += " " + transaction["subtype"]
            if transaction["price"] != 0:
                description += " " + str(transaction["price"])
                description += " " + str(transaction["quantity"])
                if transaction["fees"] != 0:
                    description += " " + str(transaction["fees"])

            row = {
            "plaid_id": transaction["investment_transaction_id"],
            "date": transaction["date"],
            "description": description,
            "amount": -transaction["amount"],
            "account": accLookUp(transaction)
            }
            allTransactions = pd.concat([allTransactions, pd.DataFrame([row])], ignore_index=True)


allTransactions.to_csv(cfg.plaid_transactions_csv, index=False)
