"""Strict seed determinism tests across single-core, chunked streaming, and multi-core engines."""

from __future__ import annotations

import hashlib
from pathlib import Path

from gl_fuzzer.exporters.csv_exporter import CSVGLExporter
from gl_fuzzer.exporters.parquet_exporter import ParquetGLExporter
from gl_fuzzer.generators.base_engine import BaseSynthesisEngine
from gl_fuzzer.generators.parallel_engine import MultiCoreSynthesisEngine
from gl_fuzzer.generators.streaming_engine import ChunkedSynthesisEngine
from gl_fuzzer.models.coa import ChartOfAccounts


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_single_core_seed_determinism_json_csv_parquet(tmp_path: Path) -> None:
    coa = ChartOfAccounts.create_default()
    e1 = BaseSynthesisEngine(coa=coa, seed=12345)
    e2 = BaseSynthesisEngine(coa=coa, seed=12345)

    b1 = e1.generate_batch(target_entry_count=40)
    b2 = e2.generate_batch(target_entry_count=40)

    assert b1.batch_id == b2.batch_id
    assert b1.created_at == b2.created_at
    assert b1.model_dump_json() == b2.model_dump_json()

    csv1, csv2 = tmp_path / "b1.csv", tmp_path / "b2.csv"
    CSVGLExporter.export(b1.entries, csv1)
    CSVGLExporter.export(b2.entries, csv2)
    assert _sha256(csv1) == _sha256(csv2)

    pq1, pq2 = tmp_path / "b1.parquet", tmp_path / "b2.parquet"
    ParquetGLExporter.export(b1.entries, pq1)
    ParquetGLExporter.export(b2.entries, pq2)
    assert _sha256(pq1) == _sha256(pq2)


def test_chunked_streaming_seed_determinism() -> None:
    coa = ChartOfAccounts.create_default()
    s1 = ChunkedSynthesisEngine(coa=coa, seed=999)
    s2 = ChunkedSynthesisEngine(coa=coa, seed=999)

    chunks1 = [[e.model_dump_json() for e in c[0]] for c in s1.stream_chunks(total_entries=30, chunk_size=15)]
    chunks2 = [[e.model_dump_json() for e in c[0]] for c in s2.stream_chunks(total_entries=30, chunk_size=15)]
    assert chunks1 == chunks2


def test_multicore_seed_determinism() -> None:
    m1 = MultiCoreSynthesisEngine(max_workers=2, base_seed=2026)
    m2 = MultiCoreSynthesisEngine(max_workers=2, base_seed=2026)

    b1 = m1.generate(40)
    b2 = m2.generate(40)

    assert len(b1.entries) == len(b2.entries) == 40
    assert [e.total_debits for e in b1.entries] == [e.total_debits for e in b2.entries]
    assert [e.document_number for e in b1.entries] == [e.document_number for e in b2.entries]
