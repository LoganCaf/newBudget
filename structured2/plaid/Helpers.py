import datetime
import random
from pathlib import Path
from time import sleep

import numpy as np
import pandas as pd

today = datetime.date.today()

if today.month == 1:
    oldest = datetime.date(today.year-1,11,1)
elif today.month == 2:
    oldest = datetime.date(today.year-1,12,1)
else:
    oldest = datetime.date(today.year,today.month-2,1)

def updateBalance(name,balance):
    """
    Update (or create) an account balance record for downstream ingestion.

    Writes to `BUDGET_DATA_DIR/balances.csv` (defaults to `structured2/data/balances.csv`).
    """
    from config import BudgetConfig

    cfg = BudgetConfig.load()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    balances_path = Path(cfg.data_dir) / "balances.csv"

    cleaned = str(balance).replace("$", "").replace(",", "")
    new_balance = float(cleaned)

    if balances_path.exists():
        df = pd.read_csv(balances_path)
    else:
        df = pd.DataFrame(columns=["account", "balance"])

    if name in df.get("account", pd.Series(dtype=str)).unique():
        df.loc[df["account"] == name, "balance"] = new_balance
    else:
        df.loc[len(df.index)] = [name, new_balance]

    df.to_csv(balances_path, index=False)

def type(driver,how,where,what):
  for w in what:
    driver.find_element(how, where).send_keys(w)
    mysleep(.01+random.random()/10)

def mysleep(t):
  sleep(t+(random.random()/10))
