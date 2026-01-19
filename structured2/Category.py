import datetime
import os
import pandas as pd
from SQLAccess import SQLAccess


class Category:
    def __init__(self, name="Default", owner="None", planned=0, used=0, remaining=0):
        self.name = name
        self.owner = owner
        self.planned = planned
        self.used = used
        self.remaining = remaining
        self.today = datetime.date.today()

    def update(self, month=0, year=0):
        access = SQLAccess()
        if month == 0 and year == 0:
            month = self.today.month
            year = self.today.year
            return_data = False
        else:
            return_data = True

        month_key = self._month_key(year, month)
        categories, planned_map, used_map, remaining_map = self._get_month_rollups(access, month_key)

        planned_list = [planned_map.get(cat, 0) for cat in categories]
        used_list = [used_map.get(cat, 0) for cat in categories]
        remaining_list = [remaining_map.get(cat, 0) for cat in categories]

        access.close()
        if return_data:
            return planned_list, used_list, remaining_list

    def backup(self):
        access = SQLAccess()
        month_key = self._month_key(self.today.year, self.today.month)
        categories, planned_map, used_map, remaining_map = self._get_month_rollups(access, month_key)

        self._write_backup("planned", categories, planned_map, month_key)
        self._write_backup("used", categories, used_map, month_key)
        self._write_backup("remaining", categories, remaining_map, month_key)

        access.close()

    def fromFile(self, file="planned"):
        year = self.today.year
        month = self.today.month
        while year >= 2023:
            path = os.path.expanduser(
                f"~/budgetCode/budget/structured2/backups/{file}-{year}-{month}.csv"
            )
            if os.path.exists(path):
                df = pd.read_csv(path).fillna(0)
                return df[df["date"] != self.today.strftime("%Y-%m")]
            if month != 1:
                month -= 1
            else:
                month = 12
                year -= 1
        return pd.DataFrame()

    def fromFile2(self, file, names):
        df = self.fromFile(file)
        if df.empty:
            return pd.DataFrame(columns=names)
        return df

    def _month_key(self, year, month):
        return f"{year:04d}-{month:02d}"

    def _get_categories(self, access):
        return access.getQuery("SELECT name FROM categories")["name"].tolist()

    def _get_map(self, df, key_col, value_col):
        if df.empty:
            return {}
        return dict(zip(df[key_col], df[value_col]))

    def _clean_number(self, value):
        if value is None or pd.isna(value):
            return 0
        return float(value)

    def _get_month_rollups(self, access, month_key):
        categories = self._get_categories(access)

        planned_df = access.getQuery(
            f"SELECT category, planned FROM category_plans WHERE plan_month = '{month_key}'"
        )
        used_df = access.getQuery(f"""
            SELECT ts.category, SUM(t.amount * ts.percent) AS used
            FROM transaction_splits ts
            JOIN transactions t ON t.id = ts.transaction_id
            WHERE DATE_FORMAT(t.txn_date, '%Y-%m') = '{month_key}'
            GROUP BY ts.category
        """)
        planned_total_df = access.getQuery(f"""
            SELECT category, SUM(planned) AS planned_total
            FROM category_plans
            WHERE plan_month <= '{month_key}'
            GROUP BY category
        """)
        used_total_df = access.getQuery(f"""
            SELECT ts.category, SUM(t.amount * ts.percent) AS used_total
            FROM transaction_splits ts
            JOIN transactions t ON t.id = ts.transaction_id
            WHERE DATE_FORMAT(t.txn_date, '%Y-%m') <= '{month_key}'
            GROUP BY ts.category
        """)

        planned_map = self._get_map(planned_df, "category", "planned")
        used_map = self._get_map(used_df, "category", "used")
        planned_total = self._get_map(planned_total_df, "category", "planned_total")
        used_total = self._get_map(used_total_df, "category", "used_total")

        remaining_map = {}
        for cat in categories:
            planned_value = self._clean_number(planned_total.get(cat, 0))
            used_value = self._clean_number(used_total.get(cat, 0))
            remaining_map[cat] = planned_value + used_value

        return categories, planned_map, used_map, remaining_map

    def _write_backup(self, file, categories, values, month_key):
        row = {"date": month_key}
        for cat in categories:
            row[cat] = values.get(cat, 0)
        df_new = pd.DataFrame([row])
        df_old = self.fromFile(file)
        if not df_old.empty:
            df_old = df_old[df_old["date"] != month_key]
            full = pd.concat([df_old, df_new], ignore_index=True)
        else:
            full = df_new
        full = full.fillna(0)
        full.to_csv(
            os.path.expanduser(
                f"~/budgetCode/budget/structured2/backups/{file}-{self.today.year}-{self.today.month}.csv"
            ),
            index=False,
        )
        full.to_csv(f"/var/www/html/wp-content/uploads/{file}.csv", index=False)
