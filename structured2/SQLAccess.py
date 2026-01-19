import pandas as pd
import datetime
import sqlalchemy
import mysql.connector
from plaid.Helpers import today
from config import BudgetConfig

class SQLAccess:
    def __init__(self):
        cfg = BudgetConfig.load()
        if not cfg.db_password:
            raise ValueError("Missing BUDGET_DB_PASSWORD environment variable")

        self.engine = sqlalchemy.create_engine(
            f"mysql+pymysql://{cfg.db_user}:{cfg.db_password}@{cfg.db_host}:{cfg.db_port}/{cfg.db_name}"
        )

        # connect to wordpress database
        self.mydb = mysql.connector.connect(
        host=cfg.db_host,
        port=str(cfg.db_port),
        user=cfg.db_user,
        password=cfg.db_password,
        database=cfg.db_name,
        )
        self.mycursor = self.mydb.cursor()

        self.makeNew()
        print(today.strftime("%Y-%m"))
        self.addNextPlan(today.strftime("%Y-%m"))
    
    def addNextPlan(self, plan_month):
        self.mycursor.execute("""
            INSERT IGNORE INTO category_plans (category, plan_month, planned)
            SELECT  category,
                    DATE_FORMAT(DATE_ADD(STR_TO_DATE(CONCAT(plan_month, '-01'), '%Y-%m-%d'), INTERVAL 1 MONTH), '%Y-%m'),
                    planned
            FROM category_plans
            WHERE plan_month = %s;
        """, (plan_month,))
        self.mydb.commit()

    def makeNew(self):
        # -------------------------
        # Tables (names are keys)
        # -------------------------
        self.execute("""
            CREATE TABLE IF NOT EXISTS owners (
                id INT NOT NULL AUTO_INCREMENT,
                name VARCHAR(32) NOT NULL,
                PRIMARY KEY (id),
                UNIQUE KEY uk_owners_name (name)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.mycursor.execute("""
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = 'owners'
            AND COLUMN_NAME = 'balance'
        """)
        if self.mycursor.fetchone() is not None:
            self.execute("ALTER TABLE owners DROP COLUMN balance")

        self.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INT NOT NULL AUTO_INCREMENT,
                name VARCHAR(32) NOT NULL,
                owner VARCHAR(32) NOT NULL DEFAULT 'None',
                balance DECIMAL(16,4) NOT NULL DEFAULT 0.0000,
                PRIMARY KEY (id),
                UNIQUE KEY uk_accounts_name (name),
                KEY idx_accounts_owner (owner),
                CONSTRAINT fk_accounts_owner
                FOREIGN KEY (owner) REFERENCES owners(name)
                ON DELETE RESTRICT ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INT NOT NULL AUTO_INCREMENT,
                name VARCHAR(32) NOT NULL,
                owner VARCHAR(32) NOT NULL DEFAULT 'None',
                PRIMARY KEY (id),
                UNIQUE KEY uk_categories_name (name),
                KEY idx_categories_owner (owner),
                CONSTRAINT fk_categories_owner
                FOREIGN KEY (owner) REFERENCES owners(name)
                ON DELETE RESTRICT ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        # plan_month stored as 'YYYY-MM' (defaults to current month)
        self.execute("""
            CREATE TABLE IF NOT EXISTS category_plans (
                id INT NOT NULL AUTO_INCREMENT,
                category VARCHAR(32) NOT NULL,
                plan_month CHAR(7) NOT NULL DEFAULT (DATE_FORMAT(CURDATE(), '%Y-%m')),
                planned DECIMAL(16,4) NOT NULL DEFAULT 0.0000,
                PRIMARY KEY (id),
                UNIQUE KEY uk_category_plans_category_month (category, plan_month),
                KEY idx_category_plans_month (plan_month),
                CONSTRAINT fk_category_plans_category
                FOREIGN KEY (category) REFERENCES categories(name)
                ON DELETE CASCADE ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INT NOT NULL AUTO_INCREMENT,
                plaid_id VARCHAR(128) NULL,
                txn_date DATE NOT NULL DEFAULT (CURRENT_DATE),
                amount DECIMAL(16,4) NOT NULL,
                account VARCHAR(32) NOT NULL DEFAULT 'None',
                description VARCHAR(1024),
                PRIMARY KEY (id),
                UNIQUE KEY uk_transactions_plaid (plaid_id),
                KEY idx_transactions_account (account),
                KEY idx_transactions_date (txn_date),
                CONSTRAINT fk_transactions_account
                FOREIGN KEY (account) REFERENCES accounts(name)
                ON DELETE RESTRICT ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.mycursor.execute("""
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = 'transactions'
            AND COLUMN_NAME = 'plaid_id'
        """)
        if self.mycursor.fetchone() is None:
            self.execute("ALTER TABLE transactions ADD COLUMN plaid_id VARCHAR(128) NULL")
            self.execute("ALTER TABLE transactions ADD UNIQUE KEY uk_transactions_plaid (plaid_id)")

        self.ensure_id_primary_key("owners", ["name"], "uk_owners_name")
        self.ensure_id_primary_key("accounts", ["name"], "uk_accounts_name")
        self.ensure_id_primary_key("categories", ["name"], "uk_categories_name")
        self.ensure_id_primary_key(
            "category_plans",
            ["category", "plan_month"],
            "uk_category_plans_category_month",
        )

        self.execute("""
            CREATE TABLE IF NOT EXISTS transaction_splits (
                id INT NOT NULL AUTO_INCREMENT,
                transaction_id INT NOT NULL,
                category VARCHAR(32) NOT NULL,
                percent DECIMAL(6,5) NOT NULL DEFAULT 1.00000,
                PRIMARY KEY (id),
                UNIQUE KEY uk_txn_splits (transaction_id, category),
                KEY idx_txn_splits_category (category),
                CONSTRAINT fk_txn_splits_transaction
                FOREIGN KEY (transaction_id) REFERENCES transactions(id)
                ON DELETE CASCADE ON UPDATE CASCADE,
                CONSTRAINT fk_txn_splits_category
                FOREIGN KEY (category) REFERENCES categories(name)
                ON DELETE RESTRICT ON UPDATE CASCADE,
                CONSTRAINT chk_txn_split_percent_range
                CHECK (percent >= 0 AND percent <= 1)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS schedules (
                id INT NOT NULL AUTO_INCREMENT,
                amount DECIMAL(16,4) NOT NULL,
                recurrence_period VARCHAR(16) NOT NULL DEFAULT 'none',
                due_date DATE NULL,
                description VARCHAR(1024),
                PRIMARY KEY (id),
                KEY idx_schedules_recur (recurrence_period),
                KEY idx_schedules_due (due_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS schedule_splits (
                id INT NOT NULL AUTO_INCREMENT,
                schedule_id INT NOT NULL,
                category VARCHAR(32) NOT NULL,
                percent DECIMAL(6,5) NOT NULL DEFAULT 1.00000,
                PRIMARY KEY (id),
                UNIQUE KEY uk_schedule_splits (schedule_id, category),
                KEY idx_schedule_splits_category (category),
                CONSTRAINT fk_schedule_splits_schedule
                FOREIGN KEY (schedule_id) REFERENCES schedules(id)
                ON DELETE CASCADE ON UPDATE CASCADE,
                CONSTRAINT fk_schedule_splits_category
                FOREIGN KEY (category) REFERENCES categories(name)
                ON DELETE RESTRICT ON UPDATE CASCADE,
                CONSTRAINT chk_sched_split_percent_range
                CHECK (percent >= 0 AND percent <= 1)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        self.execute("""
            CREATE TABLE IF NOT EXISTS schedule_transactions (
                id INT NOT NULL AUTO_INCREMENT,
                schedule_id INT NOT NULL,
                transaction_id INT NOT NULL,
                applied_amount DECIMAL(16,4) NOT NULL DEFAULT 0.0000,
                PRIMARY KEY (id),
                UNIQUE KEY uk_schedule_transactions (schedule_id, transaction_id),
                KEY idx_schedule_transactions_txn (transaction_id),
                CONSTRAINT fk_schedule_transactions_schedule
                FOREIGN KEY (schedule_id) REFERENCES schedules(id)
                ON DELETE CASCADE ON UPDATE CASCADE,
                CONSTRAINT fk_schedule_transactions_transaction
                FOREIGN KEY (transaction_id) REFERENCES transactions(id)
                ON DELETE RESTRICT ON UPDATE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
        """)

        # -------------------------
        # Seed defaults
        # -------------------------
        self.execute("INSERT IGNORE INTO owners (name) VALUES ('None')")
        self.execute("INSERT IGNORE INTO accounts (name, owner, balance) VALUES ('None', 'None', 0.0000)")
        self.execute("INSERT IGNORE INTO categories (name, owner) VALUES ('Default', 'None'), ('Hidden', 'None')")

        # -------------------------
        # Views
        # -------------------------
        self.execute("""
            CREATE OR REPLACE VIEW v_categories_current_month AS
            SELECT
            cp.id as id,
            c.name AS category,
            c.owner AS owner,

            COALESCE(cp.planned, 0.0000) AS planned,
            COALESCE(um.used_month, 0.0000) AS current_month_used,

            COALESCE(pt.planned_total, 0.0000) AS planned_all_time,
            COALESCE(ut.used_total,    0.0000) AS used_all_time,

            COALESCE(pt.planned_total, 0.0000) + COALESCE(ut.used_total, 0.0000) AS total_remaining
            FROM categories c

            LEFT JOIN category_plans cp
            ON cp.category  = c.name
            AND cp.plan_month = DATE_FORMAT(CURDATE(), '%Y-%m')

            LEFT JOIN (
            SELECT
                ts.category,
                SUM(t.amount * ts.percent) AS used_month
            FROM transaction_splits ts
            JOIN transactions t ON t.id = ts.transaction_id
            WHERE DATE_FORMAT(t.txn_date, '%Y-%m') = DATE_FORMAT(CURDATE(), '%Y-%m')
            GROUP BY ts.category
            ) um ON um.category = c.name

            LEFT JOIN (
            SELECT category, SUM(planned) AS planned_total
            FROM category_plans
            GROUP BY category
            ) pt ON pt.category = c.name

            LEFT JOIN (
            SELECT
                ts.category,
                SUM(t.amount * ts.percent) AS used_total
            FROM transaction_splits ts
            JOIN transactions t ON t.id = ts.transaction_id
            GROUP BY ts.category
            ) ut ON ut.category = c.name
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_category_used_by_month AS
            SELECT
            ts.category AS category,
            DATE_FORMAT(t.txn_date, '%Y-%m') AS month,
            SUM(t.amount * ts.percent) AS used
            FROM transaction_splits ts
            JOIN transactions t ON t.id = ts.transaction_id
            JOIN categories c ON c.name = ts.category
            GROUP BY ts.category, c.owner, DATE_FORMAT(t.txn_date, '%Y-%m')
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_unbalanced_transactions AS
            SELECT
            transaction_id,
            SUM(percent) AS percent_total
            FROM transaction_splits
            GROUP BY transaction_id
            HAVING ABS(SUM(percent) - 1.00000) > 0.00001
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_unbalanced_schedules AS
            SELECT
            schedule_id,
            SUM(percent) AS percent_total
            FROM schedule_splits
            GROUP BY schedule_id
            HAVING ABS(SUM(percent) - 1.00000) > 0.00001
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_category_schedule_savings AS
            SELECT
            c.name AS category,
            c.owner AS owner,
            COALESCE(cs.required_now, 0.0000) AS required_now
            FROM categories c
            LEFT JOIN (
            SELECT
                ss.category,
                SUM(
                    (s.amount * ss.percent)
                    / GREATEST(
                        1,
                        PERIOD_DIFF(
                            DATE_FORMAT(s.due_date, '%Y%m'),
                            DATE_FORMAT(CURDATE(), '%Y%m')
                        )
                    )
                ) AS required_now
            FROM schedule_splits ss
            JOIN schedules s ON s.id = ss.schedule_id
            WHERE s.due_date IS NOT NULL
            AND s.due_date >= CURDATE()
            GROUP BY ss.category
            ) cs ON cs.category = c.name
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_owner_totals AS
            SELECT
            o.name AS owner,
            COALESCE(a.accounts_total, 0.0000) AS accounts_total,
            COALESCE(c.categories_total, 0.0000) AS categories_total
            FROM owners o

            LEFT JOIN (
            SELECT owner, SUM(balance) AS accounts_total
            FROM accounts
            GROUP BY owner
            ) a ON a.owner = o.name

            LEFT JOIN (
            SELECT
                c.owner AS owner,
                SUM(COALESCE(pt.planned_total, 0.0000) + COALESCE(ut.used_total, 0.0000)) AS categories_total
            FROM categories c

            LEFT JOIN (
                SELECT category, SUM(planned) AS planned_total
                FROM category_plans
                GROUP BY category
            ) pt ON pt.category = c.name

            LEFT JOIN (
                SELECT ts.category, SUM(t.amount * ts.percent) AS used_total
                FROM transaction_splits ts
                JOIN transactions t ON t.id = ts.transaction_id
                GROUP BY ts.category
            ) ut ON ut.category = c.name

            GROUP BY c.owner
            ) c ON c.owner = o.name
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_transaction_wCats AS
            SELECT
            transaction_splits.id as id,
            transaction_splits.transaction_id as transaction_id,
            transaction_splits.category as category,
            transaction_splits.percent as percent,
            transactions.txn_date as txn_date,
            transactions.amount as amount,
            transactions.account as account,
            transactions.description as description
            FROM transactions
            JOIN transaction_splits
                ON transactions.id = transaction_splits.transaction_id
            JOIN categories
                ON categories.name = transaction_splits.category
        """)

        self.execute("""
            CREATE OR REPLACE VIEW v_schedule_wCats AS
            SELECT
            schedule_splits.id as id,
            schedule_splits.schedule_id as schedule_id,
            schedule_splits.category as category,
            schedule_splits.percent as percent,
            schedules.due_date as due_date,
            schedules.amount as amount,
            schedules.description as description
            FROM schedules
            JOIN schedule_splits
                ON schedules.id = schedule_splits.schedule_id
            JOIN categories
                ON categories.name = schedule_splits.category
        """)

        self.execute("DROP PROCEDURE IF EXISTS rebuild_v_category_used_grid")
        self.execute("""
            CREATE PROCEDURE rebuild_v_category_used_grid()
            BEGIN
            DECLARE cols LONGTEXT;

            SET SESSION group_concat_max_len = 1000000;

            SELECT GROUP_CONCAT(
                DISTINCT CONCAT(
                'SUM(CASE WHEN category = ''',
                REPLACE(category, '''', ''''''),
                ''' THEN used ELSE 0 END) AS `',
                category,
                '`'
                )
                ORDER BY category
                SEPARATOR ', '
            )
            INTO cols
            FROM v_category_used_by_month;

            SET @sql = CONCAT(
                'CREATE OR REPLACE VIEW v_category_used_by_month_grid AS
                SELECT month, ', cols, '
                FROM v_category_used_by_month
                GROUP BY month
                ORDER BY month DESC'
            );

            PREPARE stmt FROM @sql;
            EXECUTE stmt;
            DEALLOCATE PREPARE stmt;
            END
        """)
        self.execute("CALL rebuild_v_category_used_grid()")


        # -------------------------
        # Triggers (prevent totals > 1.0 while editing)
        # -------------------------
        for trg in ("trg_txn_splits_bi", "trg_txn_splits_bu", "trg_sched_splits_bi", "trg_sched_splits_bu"):
            self.execute(f"DROP TRIGGER IF EXISTS {trg}")

        self.execute_multi("""
    CREATE TRIGGER trg_txn_splits_bi
    BEFORE INSERT ON transaction_splits
    FOR EACH ROW
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM transaction_splits
    WHERE transaction_id = NEW.transaction_id;

    IF total + NEW.percent > 1.00000 + 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'transaction_splits percent total would exceed 1.0';
    END IF;
    END
    """)

        self.execute_multi("""
    CREATE TRIGGER trg_txn_splits_bu
    BEFORE UPDATE ON transaction_splits
    FOR EACH ROW
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM transaction_splits
    WHERE transaction_id = NEW.transaction_id
        AND NOT (transaction_id = OLD.transaction_id AND category = OLD.category);

    IF total + NEW.percent > 1.00000 + 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'transaction_splits percent total would exceed 1.0';
    END IF;
    END
    """)

        self.execute_multi("""
    CREATE TRIGGER trg_sched_splits_bi
    BEFORE INSERT ON schedule_splits
    FOR EACH ROW
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM schedule_splits
    WHERE schedule_id = NEW.schedule_id;

    IF total + NEW.percent > 1.00000 + 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'schedule_splits percent total would exceed 1.0';
    END IF;
    END
    """)

        self.execute_multi("""
    CREATE TRIGGER trg_sched_splits_bu
    BEFORE UPDATE ON schedule_splits
    FOR EACH ROW
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM schedule_splits
    WHERE schedule_id = NEW.schedule_id
        AND NOT (schedule_id = OLD.schedule_id AND category = OLD.category);

    IF total + NEW.percent > 1.00000 + 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'schedule_splits percent total would exceed 1.0';
    END IF;
    END
    """)

        # -------------------------
        # Procedures (enforce totals == 1.0 when you choose to validate)
        # -------------------------
        for proc in ("validate_transaction_splits", "validate_schedule_splits"):
            self.execute(f"DROP PROCEDURE IF EXISTS {proc}")

        self.execute_multi("""
    CREATE PROCEDURE validate_transaction_splits(IN p_transaction_id INT)
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM transaction_splits
    WHERE transaction_id = p_transaction_id;

    IF ABS(total - 1.00000) > 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'transaction_splits percent total must equal 1.0';
    END IF;
    END
    """)

        self.execute_multi("""
    CREATE PROCEDURE validate_schedule_splits(IN p_schedule_id INT)
    BEGIN
    DECLARE total DECIMAL(18,8);

    SELECT COALESCE(SUM(percent), 0)
        INTO total
    FROM schedule_splits
    WHERE schedule_id = p_schedule_id;

    IF ABS(total - 1.00000) > 0.00001 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'schedule_splits percent total must equal 1.0';
    END IF;
    END
    """)


    def getData(self,name):
        # get data from tables
        data = pd.read_sql_query("SELECT * FROM "+name,self.engine)
        if "id" in data.columns:
            data = data.drop(columns=["id"])
        return data
    
    def getNewData(self,name,date, date_column=None):
        # get data from tables that is at most 2 months old
        if date_column is None:
            date_column = "txn_date" if name == "transactions" else "date"
        data = pd.read_sql_query(f"SELECT * FROM {name} WHERE {date_column} >= '{date}'",self.engine)
        if "id" in data.columns:
            data = data.drop(columns=["id"])
        return data
    
    def getQuery(self,query):
        return pd.read_sql_query(query,self.engine)
    
    def updateNewSQL(self,name,data,date, date_column=None):
        if date_column is None:
            date_column = "txn_date" if name == "transactions" else "date"
        self.execute(f"DELETE FROM {name} WHERE {date_column} >= '{date}'")
        self.updateSQL(name,data)
    
    def updateSQL(self,name,data):
        data.to_sql(name=name,con=self.engine,if_exists="append",index=False)
    
    def updateKillSQL(self,name,data):
        self.execute(f"DELETE FROM {name}")
        self.updateSQL(name,data)
    
    def execute(self,query):
        self.mycursor.execute(query)
        self.mydb.commit()
    
    def close(self):
        # Close the cursor
        self.mycursor.close()

        # Close the database connection
        self.mydb.close()
    
    def execute_multi(self, sql: str):
        # mysql.connector: multi=True returns an iterator of results
        for _ in self.mycursor.execute(sql, multi=True):
            pass
        self.mydb.commit()

    def _column_exists(self, table, column):
        self.mycursor.execute("""
            SELECT 1
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = %s
            AND COLUMN_NAME = %s
        """, (table, column))
        return self.mycursor.fetchone() is not None

    def _get_pk_cols(self, table):
        self.mycursor.execute("""
            SELECT COLUMN_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = %s
            AND CONSTRAINT_NAME = 'PRIMARY'
            ORDER BY ORDINAL_POSITION
        """, (table,))
        return [row[0] for row in self.mycursor.fetchall()]

    def _has_unique_index(self, table, columns, allow_primary=False):
        self.mycursor.execute("""
            SELECT INDEX_NAME, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS cols
            FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = %s
            AND NON_UNIQUE = 0
            GROUP BY INDEX_NAME
        """, (table,))
        target = ",".join(columns)
        for index_name, cols in self.mycursor.fetchall():
            if cols == target and (allow_primary or index_name != "PRIMARY"):
                return True
        return False

    def _index_exists(self, table, index_name):
        self.mycursor.execute("""
            SELECT 1
            FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = %s
            AND INDEX_NAME = %s
            LIMIT 1
        """, (table, index_name))
        return self.mycursor.fetchone() is not None

    def ensure_id_primary_key(self, table, unique_cols, unique_key_name):
        if not self._has_unique_index(table, unique_cols, allow_primary=False):
            if not self._index_exists(table, unique_key_name):
                cols_sql = ", ".join(unique_cols)
                self.execute(
                    f"ALTER TABLE {table} ADD UNIQUE KEY {unique_key_name} ({cols_sql})"
                )

        if not self._column_exists(table, "id"):
            self.execute(
                f"ALTER TABLE {table} ADD COLUMN id INT NOT NULL AUTO_INCREMENT, "
                f"ADD UNIQUE KEY uk_{table}_id (id)"
            )

        pk_cols = self._get_pk_cols(table)
        if pk_cols != ["id"]:
            self.execute(f"ALTER TABLE {table} DROP PRIMARY KEY, ADD PRIMARY KEY (id)")


if __name__ == "__main__":
    SQLAccess()
