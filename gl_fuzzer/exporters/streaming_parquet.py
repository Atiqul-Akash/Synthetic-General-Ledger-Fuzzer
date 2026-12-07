"""Zero-OOM streaming Parquet exporter appending table row-groups chunk by chunk."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import List, Optional, Tuple
import pyarrow as pa
import pyarrow.parquet as pq

from gl_fuzzer.models.journal import JournalEntry
from gl_fuzzer.exporters.parquet_exporter import ParquetGLExporter
from gl_fuzzer.exporters.acdoca_exporter import SAPACDOCAExporter


class StreamingParquetExporter:
    """Incremental Parquet writer that flushes row-groups sequentially to disk without accumulating RAM."""

    def __init__(
        self,
        output_path: str | Path,
        schema: Optional[pa.Schema] = None,
        is_acdoca: bool = False,
        compression: str = "snappy",
    ):
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.is_acdoca = is_acdoca
        self.compression = compression

        if schema is not None:
            self.schema = schema
        else:
            self.schema = SAPACDOCAExporter.ACDOCA_SCHEMA if is_acdoca else ParquetGLExporter.GL_SCHEMA

        self.writer: Optional[pq.ParquetWriter] = None
        self.total_entries_written = 0
        self.total_lines_written = 0

    def append_entries(self, entries: List[JournalEntry]) -> None:
        """Flattens a chunk of journal entries and writes an atomic row-group to disk."""
        if not entries:
            return

        rows = []
        for entry in entries:
            for idx, line in enumerate(entry.lines):
                if self.is_acdoca:
                    row = SAPACDOCAExporter.to_acdoca_row(entry, idx, line)
                else:
                    row = ParquetGLExporter.to_gl_row(entry, line)
                rows.append(row)

        table = pa.Table.from_pylist(rows, schema=self.schema)

        if self.writer is None:
            self.writer = pq.ParquetWriter(self.output_path, self.schema, compression=self.compression)

        self.writer.write_table(table)
        self.total_entries_written += len(entries)
        self.total_lines_written += len(rows)

    def close(self) -> Tuple[Path, str]:
        """Closes the Parquet writer and returns (path, sha256_hash)."""
        if self.writer is not None:
            self.writer.close()
            self.writer = None
        elif not self.output_path.exists():
            empty_table = pa.Table.from_pylist([], schema=self.schema)
            pq.write_table(empty_table, self.output_path, compression=self.compression)

        hasher = hashlib.sha256()
        with open(self.output_path, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)

        return self.output_path, hasher.hexdigest()

    def __enter__(self) -> StreamingParquetExporter:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
