import datetime
from Hash import Hash
from SQLAccess import SQLAccess


class Transaction:
    def __init__(self, txn_date=datetime.date.today(), amount=0, account="None", description="", plaid_id=None, splits=None, new=0):
        self.txn_date = txn_date
        self.date = txn_date
        self.amount = amount
        self.account = account
        self.description = description
        self.plaid_id = plaid_id
        self.splits = splits if splits is not None else [("Default", 1.0)]

        if self.plaid_id:
            self.hash = self.plaid_id
        else:
            hasher = Hash()
            self.hash = hasher.myHash(str(self.txn_date)+str(self.amount)+str(self.account)+str(self.description))

        self.updated = bool(new)

    def update(self):
        self.updated = True

    def values(self):
        return {
            "plaid_id": self.plaid_id,
            "txn_date": self.txn_date,
            "amount": self.amount,
            "account": self.account,
            "description": self.description,
        }

    def checks(self):
        access = SQLAccess()
        cat_names = set(access.getQuery("SELECT name FROM categories")["name"])
        if "Default" not in cat_names:
            cat_names.add("Default")

        splits_data = access.getQuery(
            "SELECT id, transaction_id, category, percent FROM transaction_splits"
        )
        splits_by_txn = {}
        for row in splits_data.itertuples(index=False):
            splits_by_txn.setdefault(row.transaction_id, []).append({
                "id": row.id,
                "category": row.category,
                "percent": float(row.percent),
            })

        for txn_id, splits in splits_by_txn.items():
            default_split = next((s for s in splits if s["category"] == "Default"), None)
            for split in list(splits):
                if split["category"] in cat_names:
                    continue
                if default_split:
                    new_percent = default_split["percent"] + split["percent"]
                    access.execute(
                        f"UPDATE transaction_splits SET percent = {new_percent} WHERE id = {default_split['id']}"
                    )
                    access.execute(f"DELETE FROM transaction_splits WHERE id = {split['id']}")
                    default_split["percent"] = new_percent
                    splits.remove(split)
                else:
                    access.execute(
                        f"UPDATE transaction_splits SET category = 'Default' WHERE id = {split['id']}"
                    )
                    split["category"] = "Default"
                    default_split = split

        txn_ids = access.getQuery("SELECT id FROM transactions")["id"].tolist()
        for txn_id in txn_ids:
            splits = splits_by_txn.get(txn_id, [])
            total = sum(split["percent"] for split in splits)
            if not splits:
                access.execute(
                    f"INSERT INTO transaction_splits (transaction_id, category, percent) VALUES ({txn_id}, 'Default', 1.0)"
                )
                continue
            if total < 1 - 0.00001:
                remainder = 1 - total
                default_split = next((s for s in splits if s["category"] == "Default"), None)
                if default_split:
                    new_percent = default_split["percent"] + remainder
                    access.execute(
                        f"UPDATE transaction_splits SET percent = {new_percent} WHERE id = {default_split['id']}"
                    )
                else:
                    access.execute(
                        f"INSERT INTO transaction_splits (transaction_id, category, percent) VALUES ({txn_id}, 'Default', {remainder})"
                    )
            elif total > 1 + 0.00001:
                print(f"--------ERROR---------- transaction {txn_id} splits exceed 1.0")

        access.close()
