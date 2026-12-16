"""Anomaly Mutator Pipeline for orchestrating calibrated perturbation passes."""

from __future__ import annotations

import numpy as np

from gl_fuzzer.anomalies.anomalous_pairings import AnomalousPairingsMutator
from gl_fuzzer.anomalies.base_mutator import BaseAnomalyMutator, MutationContext
from gl_fuzzer.anomalies.benford_skew import BenfordSkewMutator
from gl_fuzzer.anomalies.ghost_entries import GhostEntriesMutator
from gl_fuzzer.anomalies.round_tripping import CircularRoundTrippingMutator
from gl_fuzzer.anomalies.smurfing import SmurfingMutator
from gl_fuzzer.generators.distributions import BusinessCalendar
from gl_fuzzer.models.coa import ChartOfAccounts
from gl_fuzzer.models.journal import Batch
from gl_fuzzer.models.manifest import AnomalyRecord, AnomalyType


class AnomalyPipeline:
    """Coordinates and executes calibrated accounting anomaly injection passes."""

    def __init__(
        self,
        coa: ChartOfAccounts | None = None,
        mutators: list[BaseAnomalyMutator] | None = None,
        seed: int | None = None,
    ):
        self.coa = coa or ChartOfAccounts.create_default()
        self.rng = np.random.default_rng(seed)
        self.calendar = BusinessCalendar(rng=self.rng)
        self.context = MutationContext(coa=self.coa, calendar=self.calendar, rng=self.rng)

        # Default suite with all 5 calibrated micro-anomalies
        self.mutators = mutators or [
            SmurfingMutator(),
            GhostEntriesMutator(),
            BenfordSkewMutator(),
            AnomalousPairingsMutator(),
            CircularRoundTrippingMutator(),
        ]

    def inject_anomalies(
        self,
        batch: Batch,
        overall_anomaly_rate: float = 0.05,
        rates_per_type: dict[AnomalyType, float] | None = None,
    ) -> list[AnomalyRecord]:
        if not batch.entries:
            return []
        if overall_anomaly_rate <= 0.0 and not rates_per_type:
            return []

        all_records: list[AnomalyRecord] = []
        self.context.base_entry_count = len(batch.entries)
        rates = rates_per_type or {}

        # Determine individual mutator rates (distributed evenly if not explicitly specified)
        default_per_mutator = overall_anomaly_rate / max(1, len(self.mutators))
        expected_total = self.context.base_entry_count * overall_anomaly_rate
        self.context.strict_budget = (rates_per_type is None) and (expected_total < 8.0)

        try:
            for mutator in self.mutators:
                rate = rates.get(
                    mutator.anomaly_type,
                    rates.get(
                        mutator.anomaly_type.value,
                        rates.get(mutator.anomaly_type.name, default_per_mutator),
                    ),
                )
                if rate <= 0.0:
                    continue

                records = mutator.mutate(batch=batch, context=self.context, injection_rate=rate)
                all_records.extend(records)

            # Guarantee at least 1 signal when requested target clearly expects >= 1 entry
            if (
                not all_records
                and not rates_per_type
                and overall_anomaly_rate > 0.0
                and round(self.context.base_entry_count * overall_anomaly_rate) >= 1
            ):
                light_mutators = [
                    m
                    for m in self.mutators
                    if m.anomaly_type
                    in (
                        AnomalyType.OFF_HOURS_GHOST_ENTRY,
                        AnomalyType.ANOMALOUS_ACCOUNT_PAIRING,
                        AnomalyType.BENFORD_SKEW,
                    )
                ] or self.mutators
                chosen = light_mutators[int(self.rng.integers(0, len(light_mutators)))]
                self.context.strict_budget = False
                all_records.extend(
                    chosen.mutate(batch=batch, context=self.context, injection_rate=overall_anomaly_rate)
                )
        finally:
            self.context.strict_budget = False

        # Guarantee chronologically interleaved timeline across base and appended anomalies
        batch.entries.sort(key=lambda e: (e.posting_date or "", getattr(e, "entry_time", "00:00:00") or "00:00:00"))

        return all_records
