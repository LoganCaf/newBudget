import pandas as pd
from Account import Account
from SQLAccess import SQLAccess
from config import BudgetConfig


def objs_to_frame(columns, objs):
    rows = [obj.values() for obj in objs.values()]
    if not rows:
        return pd.DataFrame(columns=columns)
    if isinstance(rows[0], dict):
        df = pd.DataFrame(rows)
        return df.reindex(columns=columns)
    return pd.DataFrame(rows, columns=columns)


access = SQLAccess()
cfg = BudgetConfig.load()
cfg.data_dir.mkdir(parents=True, exist_ok=True)

accData = access.getQuery("SELECT name, owner, balance FROM accounts")

balances_path = cfg.data_dir / "balances.csv"
newAccData = pd.read_csv(balances_path) if balances_path.exists() else pd.DataFrame(columns=["account", "balance"])
newTransData = pd.read_csv(cfg.plaid_transactions_csv)
if "plaid_id" not in newTransData.columns:
    raise ValueError("plaid_id column missing in plaid/transactions.csv. Run plaid/getData.py after updating.")
newTransData["date"] = pd.to_datetime(newTransData["date"]).dt.date
newTransData = newTransData.dropna(subset=["plaid_id"])
newTransData = newTransData.drop_duplicates(subset=["plaid_id"])
newTransData = newTransData.sort_values(["date", "account", "amount", "description"])

# account updates
accObjs = {}
for row in accData.itertuples(index=False):
    if row.name not in accObjs:
        accObjs[row.name] = Account(row.name, row.balance, row.owner)
    else:
        print("--------ERROR---------- 2 of the same accounts")

for row in newAccData.itertuples(index=False):
    if row.account not in accObjs:
        accObjs[row.account] = Account(row.account, row.balance)
    else:
        accObjs[row.account].update(row.balance)

# ensure accounts exist for every transaction account (avoids FK errors)
for account_name in newTransData["account"].dropna().unique():
    if account_name not in accObjs:
        accObjs[account_name] = Account(account_name, 0)

accFrame = objs_to_frame(accData.columns, accObjs)
if not accFrame.empty:
    rows = list(accFrame[["name", "owner", "balance"]].itertuples(index=False, name=None))
    access.mycursor.executemany(
        "INSERT INTO accounts (name, owner, balance) VALUES (%s, %s, %s) "
        "ON DUPLICATE KEY UPDATE owner = VALUES(owner), balance = VALUES(balance)",
        rows,
    )
    access.mydb.commit()

rows = list(
    newTransData[["plaid_id", "date", "amount", "account", "description"]].itertuples(index=False, name=None)
)
if rows:
    access.mycursor.executemany(
        "INSERT INTO transactions (plaid_id, txn_date, amount, account, description) "
        "VALUES (%s, %s, %s, %s, %s) "
        "ON DUPLICATE KEY UPDATE "
        "txn_date = VALUES(txn_date), "
        "amount = VALUES(amount), "
        "account = VALUES(account), "
        "description = VALUES(description)",
        rows,
    )
    access.mydb.commit()
    access.execute(
        "INSERT INTO transaction_splits (transaction_id, category, percent) "
        "SELECT t.id, 'Default', 1.0 "
        "FROM transactions t "
        "LEFT JOIN transaction_splits ts ON ts.transaction_id = t.id "
        "WHERE t.plaid_id IS NOT NULL AND ts.id IS NULL"
    )

access.close()
