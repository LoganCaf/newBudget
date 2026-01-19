from SQLAccess import SQLAccess


class Owner:
    def __init__(self, name="None", balance=0):
        self.name = name
        self.balance = balance
    
    def update(self):
        access = SQLAccess()
        owner_names = set()
        for df in (
            access.getQuery("SELECT DISTINCT owner FROM accounts"),
            access.getQuery("SELECT DISTINCT owner FROM categories"),
        ):
            if not df.empty:
                owner_names.update(df["owner"].dropna().astype(str))
        owner_names.add("None")

        existing = set(access.getQuery("SELECT name FROM owners")["name"])
        missing = [(name,) for name in owner_names if name and name not in existing]
        if missing:
            access.mycursor.executemany(
                "INSERT IGNORE INTO owners (name) VALUES (%s)",
                missing,
            )
            access.mydb.commit()

        access.close()
