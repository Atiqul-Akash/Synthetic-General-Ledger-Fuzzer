"""Custom Chart of Accounts (CoA) loader supporting CSV, JSON, YAML, and SAP SKA1/SKB1 extracts."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable
from pathlib import Path

from gl_fuzzer.models.coa import Account, AccountRole, AccountType, ChartOfAccounts, NormalBalance

REQUIRED_CYCLE_ROLES: tuple[AccountRole, ...] = (
    AccountRole.CASH_OPERATING,
    AccountRole.AR_TRADE,
    AccountRole.AP_TRADE,
    AccountRole.REVENUE_SALES,
    AccountRole.COGS,
)


def _coerce_bool(val: object) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "x")


def _parse_role(raw: object) -> AccountRole | None:
    if raw is None or str(raw).strip() == "":
        return None
    return AccountRole(str(raw).strip().upper())


def _account_from_row(row: dict[str, object]) -> Account:
    # Support SAP SKA1/SKB1 column names (SAKNR, TXT50, XBILK, XINTB) as well as standard names
    code = str(row.get("code") or row.get("SAKNR") or row.get("account_code") or "").strip()
    name = str(row.get("name") or row.get("TXT50") or row.get("TXT20") or code).strip()
    raw_type = (
        str(row.get("account_type") or ("ASSET" if str(row.get("XBILK", "")).upper() == "X" else "EXPENSE"))
        .strip()
        .upper()
    )
    acc_type = AccountType(raw_type)
    raw_nb = row.get("normal_balance")
    if raw_nb:
        nb = NormalBalance(str(raw_nb).strip().upper())
    else:
        nb = (
            NormalBalance.DEBIT
            if acc_type in (AccountType.ASSET, AccountType.EXPENSE, AccountType.CLEARING)
            else NormalBalance.CREDIT
        )

    return Account(
        code=code,
        name=name,
        account_type=acc_type,
        normal_balance=nb,
        role=_parse_role(row.get("role")),
        parent_code=str(row["parent_code"]).strip() if row.get("parent_code") else None,
        is_reconciliation=_coerce_bool(row.get("is_reconciliation", False)),
        is_intercompany=_coerce_bool(row.get("is_intercompany") or row.get("XINTB", False)),
        is_contra=_coerce_bool(row.get("is_contra", False)),
        description=str(row.get("description", "")),
    )


def load_coa_from_file(
    path: str | Path,
    required_roles: Iterable[AccountRole] = REQUIRED_CYCLE_ROLES,
    validate_roles: bool = True,
) -> ChartOfAccounts:
    """Load and validate a ChartOfAccounts from CSV, JSON, YAML, or SAP SKA1/SKB1 extract."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"CoA file not found: {src}")

    suffix = src.suffix.lower()
    rows: list[dict[str, object]]
    if suffix == ".csv":
        with src.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    elif suffix == ".json":
        data = json.loads(src.read_text(encoding="utf-8"))
        rows = data["accounts"] if isinstance(data, dict) and "accounts" in data else list(data)
    elif suffix in (".yml", ".yaml"):
        try:
            import yaml  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError("PyYAML is required to load .yaml CoA files: pip install pyyaml") from exc
        data = yaml.safe_load(src.read_text(encoding="utf-8"))
        rows = data["accounts"] if isinstance(data, dict) and "accounts" in data else list(data)
    else:
        raise ValueError(f"Unsupported CoA file format: {suffix!r}")

    accounts = [_account_from_row(r) for r in rows]
    coa = ChartOfAccounts(accounts={a.code: a for a in accounts})

    if validate_roles:
        missing = [r.value for r in required_roles if coa.get_by_role(r) is None]
        if missing:
            raise ValueError(f"Custom CoA is missing required AccountRole mappings: {missing}")

    return coa
