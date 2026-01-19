from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parent


def _data_dir() -> Path:
    return Path(os.getenv("BUDGET_DATA_DIR", str(_repo_root() / "data"))).expanduser()


def _plaid_base_url(plaid_env: str) -> str:
    env = plaid_env.strip().lower()
    if env in {"sandbox", "development", "production"}:
        return f"https://{env}.plaid.com"
    raise ValueError("PLAID_ENV must be one of: sandbox, development, production")


@dataclass(frozen=True)
class BudgetConfig:
    repo_root: Path
    data_dir: Path

    plaid_env: str
    plaid_base_url: str
    plaid_client_id: str | None
    plaid_secret: str | None
    plaid_tokens_csv: Path
    plaid_account_names_csv: Path
    plaid_transactions_csv: Path

    db_host: str
    db_port: int
    db_user: str
    db_password: str | None
    db_name: str

    @staticmethod
    def load() -> "BudgetConfig":
        repo_root = _repo_root()
        data_dir = _data_dir()

        plaid_env = os.getenv("PLAID_ENV", "sandbox")
        plaid_base_url = _plaid_base_url(plaid_env)

        def _path_from_env_or_fallback(env_name: str, legacy_rel: str, default_rel: str) -> Path:
            raw = os.getenv(env_name)
            if raw:
                return Path(raw).expanduser()
            legacy = repo_root / legacy_rel
            if legacy.exists():
                return legacy
            return data_dir / default_rel

        tokens_csv = _path_from_env_or_fallback("PLAID_TOKENS_CSV", "plaid/tokens.csv", "plaid_tokens.csv")
        account_names_csv = _path_from_env_or_fallback(
            "PLAID_ACCOUNT_NAMES_CSV", "plaid/nameaccounts.csv", "plaid_account_names.csv"
        )
        transactions_csv = _path_from_env_or_fallback(
            "PLAID_TRANSACTIONS_CSV", "plaid/transactions.csv", "plaid_transactions.csv"
        )

        db_port_raw = os.getenv("BUDGET_DB_PORT", "3306")
        try:
            db_port = int(db_port_raw)
        except ValueError as exc:
            raise ValueError("BUDGET_DB_PORT must be an integer") from exc

        return BudgetConfig(
            repo_root=repo_root,
            data_dir=data_dir,
            plaid_env=plaid_env,
            plaid_base_url=plaid_base_url,
            plaid_client_id=os.getenv("PLAID_CLIENT_ID"),
            plaid_secret=os.getenv("PLAID_SECRET"),
            plaid_tokens_csv=tokens_csv,
            plaid_account_names_csv=account_names_csv,
            plaid_transactions_csv=transactions_csv,
            db_host=os.getenv("BUDGET_DB_HOST", "localhost"),
            db_port=db_port,
            db_user=os.getenv("BUDGET_DB_USER", "root"),
            db_password=os.getenv("BUDGET_DB_PASSWORD"),
            db_name=os.getenv("BUDGET_DB_NAME", "wordpress"),
        )
