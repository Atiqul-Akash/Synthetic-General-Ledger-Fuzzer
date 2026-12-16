"""Configurable ETL/streaming chaos fault injector with deterministic manifest tracking."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

import numpy as np

from gl_fuzzer.models.journal import Batch, DebitCredit, DocumentType, JournalEntry, LineItem
from gl_fuzzer.models.manifest import AnomalyRecord, AnomalyType, GroundTruthManifest


class ChaosProfile(str, Enum):
    NONE = "none"
    ETL_STRESS = "etl-stress"
    PRECISION_TRAP = "precision-trap"
    FULL_CHAOS = "full-chaos"


@dataclass
class ChaosFault:
    fault_type: str
    entry_id: str
    description: str


class PipelineChaosInjector:
    """Injects deterministic ETL/streaming faults and records them in GroundTruthManifest."""

    def __init__(self, profile: ChaosProfile = ChaosProfile.ETL_STRESS, seed: int = 42) -> None:
        self.profile = profile
        self.seed = seed
        self.rng = np.random.default_rng(seed)

    def inject(
        self,
        batch: Batch,
        manifest: GroundTruthManifest | None = None,
    ) -> tuple[Batch, GroundTruthManifest, list[ChaosFault]]:
        """Apply chaos profile faults to `batch` and return `(batch, manifest, faults)`."""
        if manifest is None:
            manifest = GroundTruthManifest(
                dataset_id=batch.batch_id,
                generated_at=batch.created_at,
                total_entries=len(batch.entries),
                anomalous_entries_count=sum(1 for e in batch.entries if e.is_anomaly),
                anomalies=[],
            )

        if self.profile == ChaosProfile.NONE or not batch.entries:
            return batch, manifest, []

        faults: list[ChaosFault] = []

        if self.profile in (ChaosProfile.ETL_STRESS, ChaosProfile.FULL_CHAOS):
            self._inject_temporal_race(batch, faults)
            self._inject_replay_storm(batch, faults)
            self._inject_referential_drift(batch, faults)

        if self.profile in (ChaosProfile.PRECISION_TRAP, ChaosProfile.FULL_CHAOS):
            self._inject_silent_cent_trap(batch, faults)

        for f in faults:
            manifest.anomalies.append(
                AnomalyRecord(
                    anomaly_id=f"CHAOS_{int(self.rng.integers(0, 0xFFFFFFFF)):08X}",
                    anomaly_type=list(AnomalyType)[0],
                    affected_entry_ids=[f.entry_id],
                    description=f"[{f.fault_type}] {f.description}",
                    sox_control="SOX-ITGC-ETL",
                    audit_script="chaos_reconciliation_check",
                    forensic_indicator=f.fault_type,
                )
            )
        manifest.total_entries = len(batch.entries)
        manifest.anomalous_entries_count = sum(1 for e in batch.entries if e.is_anomaly)
        return batch, manifest, faults

    def _inject_temporal_race(self, batch: Batch, faults: list[ChaosFault]) -> None:
        """Move a settlement (KZ/DZ) ahead of originating invoices (KR/DR)."""
        settlements = [i for i, e in enumerate(batch.entries) if e.document_type in (DocumentType.KZ, DocumentType.DZ)]
        if settlements:
            idx = settlements[0]
            entry = batch.entries.pop(idx)
            batch.entries.insert(0, entry)
            entry.is_anomaly = True
            faults.append(ChaosFault("TEMPORAL_RACE", entry.entry_id, "Settlement emitted ahead of invoice"))

    def _inject_replay_storm(self, batch: Batch, faults: list[ChaosFault]) -> None:
        """Inject exact duplicate and shifted-timestamp near-duplicate entries."""
        src = batch.entries[0]
        dup = src.model_copy(deep=True)
        dup.is_anomaly = True
        batch.entries.append(dup)
        faults.append(ChaosFault("IDEMPOTENCY_EXACT_DUP", dup.entry_id, "Exact duplicate message injected"))

        near = src.model_copy(deep=True)
        near.created_at = "2026-01-01T00:00:05Z"
        near.is_anomaly = True
        batch.entries.append(near)
        faults.append(ChaosFault("IDEMPOTENCY_SHIFTED_DUP", near.entry_id, "Near-duplicate with shifted timestamp"))

    def _inject_referential_drift(self, batch: Batch, faults: list[ChaosFault]) -> None:
        """Inject orphan FK and malformed currency code."""
        target = batch.entries[-1]
        if target.lines:
            target.lines[0].vendor_id = "ORPHAN_VEND_999999"
            target.lines[0].currency = "XXX_BAD"
            target.is_anomaly = True
            faults.append(ChaosFault("REFERENTIAL_DRIFT", target.entry_id, "Orphan vendor FK + malformed currency"))

    def _inject_silent_cent_trap(self, batch: Batch, faults: list[ChaosFault]) -> None:
        """Inject multi-leg entry where IEEE 754 float64 drifts while Decimal balances to $0.00."""
        eid = f"DOC_TRAP_{int(self.rng.integers(0, 0xFFFFFFFF)):08X}"
        # 0.1 + 0.2 - 0.3 != 0 in IEEE 754 float64, exact 0.00 in Decimal
        lines = [
            LineItem(
                line_id=f"{eid}-001",
                entry_id=eid,
                line_number=1,
                account_code="50000",
                account_name="COGS",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("0.10"),
                currency="USD",
                posting_key="40",
            ),
            LineItem(
                line_id=f"{eid}-002",
                entry_id=eid,
                line_number=2,
                account_code="50000",
                account_name="COGS",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("0.20"),
                currency="USD",
                posting_key="40",
            ),
            LineItem(
                line_id=f"{eid}-003",
                entry_id=eid,
                line_number=3,
                account_code="20000",
                account_name="Accounts Payable",
                debit_credit=DebitCredit.CREDIT,
                amount=Decimal("0.30"),
                currency="USD",
                posting_key="31",
            ),
        ]
        trap = JournalEntry(
            entry_id=eid,
            batch_id=batch.batch_id,
            company_code="1000",
            fiscal_year=2026,
            fiscal_period=1,
            document_type=DocumentType.SA,
            document_number=f"77{int(self.rng.integers(1000000, 9999999))}",
            posting_date="2026-01-15",
            document_date="2026-01-15",
            entry_time="12:00:00",
            created_at="2026-01-15T12:00:00Z",
            created_by="CHAOS_PRECISION_TRAP",
            reference="FLOAT64_TRAP",
            header_text="Silent Cent IEEE 754 Precision Trap",
            business_cycle="R2R",
            lines=lines,
            is_anomaly=True,
        )
        batch.entries.append(trap)
        faults.append(ChaosFault("SILENT_CENT_TRAP", eid, "IEEE 754 float64 precision trap (0.10 + 0.20 == 0.30)"))
