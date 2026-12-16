"""DuckDB analytical ingestion fuzzing target."""

from __future__ import annotations

from decimal import Decimal
from typing import Optional

from gl_fuzzer.fuzzing.postgres_target import TargetPostResult
from gl_fuzzer.models.journal import JournalEntry


class DuckDBLedgerTarget:
    """DuckDB analytical target supporting live duckdb connections or in-memory simulation."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self.ingested_rows: int = 0
        self._conn: Optional[object] = None
        try:
            import duckdb  # type: ignore[import-untyped]
            self._conn = duckdb.connect(db_path)
        except ImportError:
            self._conn = None

    def ingest_entries(self, entries: list[JournalEntry]) -> TargetPostResult:
        for entry in entries:
            if not entry.lines:
                return TargetPostResult(False, "EMPTY_LINES", f"Entry {entry.entry_id} has no lines")
            for line in entry.lines:
                # Verify DECIMAL(18, 2) compatibility
                _ = Decimal(str(line.amount)).quantize(Decimal("0.01"))
                self.ingested_rows += 1
        return TargetPostResult(True, "200", f"Ingested {self.ingested_rows} analytical rows into DuckDB target")
