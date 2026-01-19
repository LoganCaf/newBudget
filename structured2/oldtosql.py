import datetime
import os
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from SQLAccess import SQLAccess


def norm_text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value)


def norm_amount(value):
    if value is None or pd.isna(value):
        return "0.0000"
    amount = Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return str(amount)


def norm_date(value):
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, datetime.datetime):
        value = value.date()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return pd.to_datetime(value).date().isoformat()


def make_key(txn_date, amount, account, description):
    return (norm_date(txn_date), norm_amount(amount), norm_text(account), norm_text(description))


def normalize_category(name, category_names, category_lookup=None):
    if name is None or pd.isna(name):
        return "Default"
    name = str(name).strip()
    if not name:
        return "Default"
    if category_lookup is not None:
        mapped = category_lookup.get(name.lower())
        if mapped:
            return mapped
    if name not in category_names:
        return "Default"
    return name


def normalize_percent(value):
    if value is None or pd.isna(value):
        return Decimal("1.00000")
    percent = Decimal(str(value))
    if percent < 0:
        percent = Decimal("0")
    if percent > 1:
        percent = Decimal("1")
    return percent.quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)


def chunked(seq, size):
    for idx in range(0, len(seq), size):
        yield seq[idx:idx + size]


def parse_date(value):
    if value is None or pd.isna(value):
        return datetime.date.today()
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return pd.to_datetime(value).date()


def parse_amount(value):
    if value is None or pd.isna(value):
        return Decimal("0.0000")
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def build_splits(cat1, cat2, percent1, category_names, category_lookup=None):
    cat1 = normalize_category(cat1, category_names, category_lookup)
    cat2 = normalize_category(cat2, category_names, category_lookup)
    percent1 = normalize_percent(percent1)
    if cat1 == cat2:
        return [(cat1, Decimal("1.00000"))]
    percent2 = (Decimal("1.00000") - percent1).quantize(
        Decimal("0.00001"), rounding=ROUND_HALF_UP
    )
    splits = [(cat1, percent1), (cat2, percent2)]
    return [(cat, pct) for cat, pct in splits if pct > Decimal("0.00000")]


access = SQLAccess()

owners_old = access.getQuery("SELECT name FROM ownersOLD")
categories_old = access.getQuery("SELECT name, owner, planned FROM categoriesOLD")
accounts_old = access.getQuery("SELECT name, owner, balance FROM accountsOLD")
transactions_old = access.getQuery(
    "SELECT date, amount, account, description, category1, category2, percent1 FROM transactionsOLD"
)

owner_names = set()
if not owners_old.empty:
    owner_names.update(owners_old["name"].dropna().astype(str))
if not categories_old.empty:
    owner_names.update(categories_old["owner"].dropna().astype(str))
if not accounts_old.empty:
    owner_names.update(accounts_old["owner"].dropna().astype(str))
owner_names.add("None")

owner_rows = [(name,) for name in owner_names if name]
if owner_rows:
    access.mycursor.executemany(
        "INSERT IGNORE INTO owners (name) VALUES (%s)",
        owner_rows,
    )
    access.mydb.commit()

category_rows = []
if not categories_old.empty:
    for row in categories_old.itertuples(index=False):
        name = norm_text(row.name)
        if not name:
            continue
        owner = norm_text(row.owner) or "None"
        if owner not in owner_names:
            owner = "None"
        category_rows.append((name, owner))
if category_rows:
    access.mycursor.executemany(
        "INSERT IGNORE INTO categories (name, owner) VALUES (%s, %s)",
        category_rows,
    )
    access.mydb.commit()

access.execute("""
    UPDATE categories c
    JOIN categoriesOLD o ON o.name = c.name
    SET c.owner = o.owner
    WHERE (c.owner IS NULL OR c.owner = 'None')
      AND o.owner IS NOT NULL AND o.owner <> 'None'
""")

account_rows = []
if not accounts_old.empty:
    for row in accounts_old.itertuples(index=False):
        name = norm_text(row.name)
        if not name:
            continue
        owner = norm_text(row.owner) or "None"
        if owner not in owner_names:
            owner = "None"
        balance = row.balance if row.balance is not None and not pd.isna(row.balance) else 0
        account_rows.append((name, owner, balance))
if account_rows:
    access.mycursor.executemany(
        "INSERT IGNORE INTO accounts (name, owner, balance) VALUES (%s, %s, %s)",
        account_rows,
    )
    access.mydb.commit()

access.execute("""
    UPDATE accounts a
    JOIN accountsOLD o ON o.name = a.name
    SET a.owner = o.owner
    WHERE (a.owner IS NULL OR a.owner = 'None')
      AND o.owner IS NOT NULL AND o.owner <> 'None'
""")

backup_path = os.path.expanduser(
    "~/budgetCode/budget/structured2/backups/planned-2025-12.csv"
)
if os.path.exists(backup_path):
    plans_df = pd.read_csv(backup_path).fillna(0)
    if "date" not in plans_df.columns:
        raise ValueError("date column missing in planned-2025-12.csv")
    plan_categories = [col for col in plans_df.columns if col != "date"]
    existing_categories = set(access.getQuery("SELECT name FROM categories")["name"])
    missing_from_backup = [
        name for name in plan_categories if name and name not in existing_categories
    ]
    if missing_from_backup:
        access.mycursor.executemany(
            "INSERT IGNORE INTO categories (name, owner) VALUES (%s, 'None')",
            [(name,) for name in missing_from_backup],
        )
        access.mydb.commit()

    plan_rows = []
    for _, row in plans_df.iterrows():
        plan_month = norm_text(row.get("date"))
        if not plan_month:
            continue
        for category in plan_categories:
            value = row.get(category)
            if value is None or pd.isna(value):
                continue
            plan_rows.append((category, plan_month, value))

    if plan_rows:
        access.mycursor.executemany(
            "INSERT INTO category_plans (category, plan_month, planned) "
            "VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE planned = VALUES(planned)",
            plan_rows,
        )
        access.mydb.commit()
else:
    print("--------ERROR---------- missing backup file for category_plans")

if not transactions_old.empty:
    old_cat_names = set()
    old_cat_names.update(transactions_old["category1"].dropna().astype(str))
    old_cat_names.update(transactions_old["category2"].dropna().astype(str))
    existing_categories = set(access.getQuery("SELECT name FROM categories")["name"])
    missing_categories = [name for name in old_cat_names if name and name not in existing_categories]
    if missing_categories:
        access.mycursor.executemany(
            "INSERT IGNORE INTO categories (name, owner) VALUES (%s, 'None')",
            [(name,) for name in missing_categories],
        )
        access.mydb.commit()

category_names = set(access.getQuery("SELECT name FROM categories")["name"])
category_names.add("Default")
category_lookup = {name.strip().lower(): name for name in category_names if name}

new_transactions = access.getQuery(
    "SELECT id, txn_date, amount, account, description FROM transactions"
)
txn_index = {}
for row in new_transactions.itertuples(index=False):
    key = make_key(row.txn_date, row.amount, row.account, row.description)
    txn_index.setdefault(key, []).append(row.id)

splits_by_txn = {}
unmatched_rows = []
for row in transactions_old.itertuples(index=False):
    key = make_key(row.date, row.amount, row.account, row.description)
    txn_ids = txn_index.get(key)
    if not txn_ids:
        unmatched_rows.append(row)
        continue

    splits = build_splits(row.category1, row.category2, row.percent1, category_names, category_lookup)
    for txn_id in txn_ids:
        if txn_id not in splits_by_txn:
            splits_by_txn[txn_id] = splits

matched_ids = list(splits_by_txn.keys())
for chunk in chunked(matched_ids, 1000):
    ids_csv = ",".join(str(txn_id) for txn_id in chunk)
    access.execute(
        f"DELETE FROM transaction_splits WHERE transaction_id IN ({ids_csv})"
    )

split_rows = []
for txn_id, splits in splits_by_txn.items():
    for category, percent in splits:
        split_rows.append((txn_id, category, percent))
if split_rows:
    access.mycursor.executemany(
        "INSERT INTO transaction_splits (transaction_id, category, percent) VALUES (%s, %s, %s)",
        split_rows,
    )
    access.mydb.commit()

inserted_unmatched = 0
new_split_rows = []
if unmatched_rows:
    existing_accounts = set(access.getQuery("SELECT name FROM accounts")["name"])
    missing_accounts = []
    for row in unmatched_rows:
        account = norm_text(row.account)
        if account and account not in existing_accounts:
            missing_accounts.append((account, "None", 0))
            existing_accounts.add(account)
    if missing_accounts:
        access.mycursor.executemany(
            "INSERT IGNORE INTO accounts (name, owner, balance) VALUES (%s, %s, %s)",
            missing_accounts,
        )
        access.mydb.commit()

    insert_txn_sql = (
        "INSERT INTO transactions (txn_date, amount, account, description) VALUES (%s, %s, %s, %s)"
    )
    for row in unmatched_rows:
        txn_date = parse_date(row.date)
        amount = parse_amount(row.amount)
        account = norm_text(row.account) or "None"
        description = norm_text(row.description)
        access.mycursor.execute(insert_txn_sql, (txn_date, amount, account, description))
        txn_id = access.mycursor.lastrowid
        splits = build_splits(row.category1, row.category2, row.percent1, category_names, category_lookup)
        for category, percent in splits:
            new_split_rows.append((txn_id, category, percent))
        inserted_unmatched += 1
    access.mydb.commit()

    if new_split_rows:
        access.mycursor.executemany(
            "INSERT INTO transaction_splits (transaction_id, category, percent) VALUES (%s, %s, %s)",
            new_split_rows,
        )
        access.mydb.commit()

print(
    f"Applied categories to {len(matched_ids)} transactions. "
    f"Inserted {inserted_unmatched} unmatched old transactions."
)

access.close()
