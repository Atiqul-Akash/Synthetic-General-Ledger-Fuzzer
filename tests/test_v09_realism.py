"""v0.9.0 tests: custom CoA, SAP reversals, aging schedules, chaos engine, and DB targets."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

from gl_fuzzer import FuzzerConfig, LedgerFuzzer
from gl_fuzzer.chaos import ChaosProfile, PipelineChaosInjector
from gl_fuzzer.fuzzing.duckdb_target import DuckDBLedgerTarget
from gl_fuzzer.fuzzing.postgres_target import PostgresLedgerTarget
from gl_fuzzer.generators.reversals import ReversalGenerator, compute_aging_schedule
from gl_fuzzer.models.coa import AccountRole
from gl_fuzzer.models.coa_loader import load_coa_from_file


def test_custom_coa_csv_and_account_roles(tmp_path: Path) -> None:
    coa_csv = tmp_path / "custom_coa.csv"
    coa_csv.write_text(
        "code,name,account_type,normal_balance,role\n"
        "100010,Main Cash,ASSET,DEBIT,CASH_OPERATING\n"
        "120010,Trade AR,ASSET,DEBIT,AR_TRADE\n"
        "200010,Trade AP,LIABILITY,CREDIT,AP_TRADE\n"
        "400010,Product Revenue,REVENUE,CREDIT,REVENUE_SALES\n"
        "500010,Cost of Sales,EXPENSE,DEBIT,COGS\n",
        encoding="utf-8",
    )
    coa = load_coa_from_file(coa_csv)
    assert coa.get_code_by_role(AccountRole.AP_TRADE) == "200010"
    assert coa.get_code_by_role(AccountRole.CASH_OPERATING) == "100010"

    res = LedgerFuzzer(FuzzerConfig(count=10, anomaly_rate=0.0, seed=7, coa_path=str(coa_csv))).generate()
    assert len(res.batch.entries) >= 10


def test_sap_fb08_reversals_and_aging_schedule() -> None:
    res = LedgerFuzzer(FuzzerConfig(count=12, anomaly_rate=0.0, seed=42)).generate()
    orig = res.batch.entries[0]
    rev_gen = ReversalGenerator()

    rev_std = rev_gen.reverse_entry(orig, reason="01", negative_posting=False)
    assert orig.reversal_doc_number == rev_std.document_number
    assert rev_std.reversal_doc_number == orig.document_number
    assert rev_std.is_negative_posting is False

    orig2 = res.batch.entries[1]
    rev_neg = rev_gen.reverse_entry(orig2, reason="02", negative_posting=True)
    assert rev_neg.is_negative_posting is True
    assert any(l.amount < Decimal("0.00") for l in rev_neg.lines)

    aging = compute_aging_schedule(res.batch.entries, as_of_date="2026-06-30")
    assert set(aging.keys()) == {"0-30", "31-60", "61-90", "90+"}


def test_pipeline_chaos_etl_stress_and_precision_trap() -> None:
    res = LedgerFuzzer(FuzzerConfig(count=10, anomaly_rate=0.0, seed=42)).generate()
    injector = PipelineChaosInjector(profile=ChaosProfile.FULL_CHAOS, seed=99)
    batch, manifest, faults = injector.inject(res.batch)

    fault_types = {f.fault_type for f in faults}
    assert "IDEMPOTENCY_EXACT_DUP" in fault_types
    assert "REFERENTIAL_DRIFT" in fault_types
    assert "SILENT_CENT_TRAP" in fault_types
    assert len(manifest.anomalies) == len(faults)

    trap = next(e for e in batch.entries if e.created_by == "CHAOS_PRECISION_TRAP")
    debits = sum((l.amount for l in trap.lines if l.debit_credit.value == "DEBIT"), Decimal("0.00"))
    credits = sum((l.amount for l in trap.lines if l.debit_credit.value == "CREDIT"), Decimal("0.00"))
    assert debits == credits == Decimal("0.30")


def test_postgres_and_duckdb_targets() -> None:
    res = LedgerFuzzer(FuzzerConfig(count=8, anomaly_rate=0.0, seed=42)).generate()
    pg = PostgresLedgerTarget()
    first = pg.post_entry(res.batch.entries[0])
    assert first.accepted is True
    dup = pg.post_entry(res.batch.entries[0])
    assert dup.accepted is False and dup.status_code == "23505"

    ddb = DuckDBLedgerTarget()
    ddb_res = ddb.ingest_entries(res.batch.entries)
    assert ddb_res.accepted is True and ddb.ingested_rows > 0
