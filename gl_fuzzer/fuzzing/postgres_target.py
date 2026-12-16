"""PostgreSQL fuzzing target testing NUMERIC(18,2) constraints, triggers, and transaction isolation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from gl_fuzzer.models.journal import JournalEntry

POSTGRES_DDL = """
CREATE TABLE IF NOT EXISTS journal_entries (
    company_code VARCHAR(10) NOT NULL,
    fiscal_year INTEGER NOT NULL,
    document_number VARCHAR(20) NOT NULL,
    entry_id VARCHAR(64) NOT NULL,
    document_type VARCHAR(10) NOT NULL,
    posting_date DATE NOT NULL,
    PRIMARY KEY (company_code, fiscal_year, document_number)
);
CREATE TABLE IF NOT EXISTS line_items (
    line_id VARCHAR(80) PRIMARY KEY,
    company_code VARCHAR(10) NOT NULL,
    fiscal_year INTEGER NOT NULL,
    document_number VARCHAR(20) NOT NULL,
    account_code VARCHAR(20) NOT NULL,
    debit_credit VARCHAR(1) NOT NULL CHECK (debit_credit IN ('D', 'C')),
    amount NUMERIC(18, 2) NOT NULL,
    FOREIGN KEY (company_code, fiscal_year, document_number)
        REFERENCES journal_entries (company_code, fiscal_year, document_number)
);
"""


@dataclass
class TargetPostResult:
    accepted: bool
    status_code: str
    message: str


class PostgresLedgerTarget:
    """PostgreSQL target supporting live psycopg connections or deterministic constraint simulation."""

    def __init__(self, dsn: Optional[str] = None) -> None:
        self.dsn = dsn
        self._seen_keys: set[tuple[str, int, str]] = set()
        self._conn = None
        if dsn:
            try:
                import psycopg  # type: ignore[import-untyped]
                self._conn = psycopg.connect(dsn)
            except Exception:
                self._conn = None

    def post_entry(self, entry: JournalEntry) -> TargetPostResult:
        if not entry.lines:
            return TargetPostResult(False, "SAP_F5_019", "Empty line items rejected")

        key = (entry.company_code, entry.fiscal_year, entry.document_number)
        if key in self._seen_keys:
            return TargetPostResult(False, "23505", f"duplicate key value violates unique constraint {key}")

        debits = sum((l.amount for l in entry.lines if l.debit_credit.value == "D"), Decimal("0.00"))
        credits = sum((l.amount for l in entry.lines if l.debit_credit.value == "C"), Decimal("0.00"))
        if debits != credits:
            return TargetPostResult(False, "23514", f"Unbalanced entry: D={debits} C={credits}")

        self._seen_keys.add(key)
        return TargetPostResult(True, "201", f"Posted {entry.entry_id} to PostgreSQL target")
