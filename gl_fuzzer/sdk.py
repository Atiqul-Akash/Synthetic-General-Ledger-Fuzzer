"""Public Python SDK for Synthetic General Ledger Fuzzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Optional

if TYPE_CHECKING:
    from gl_fuzzer.models.journal import Batch
    from gl_fuzzer.models.manifest import GroundTruthManifest
    from gl_fuzzer.verification.invariants import InvariantReport

ExportFormat = Literal["acdoca", "gl", "csv", "parquet", "json"]


@dataclass
class FuzzerConfig:
    """Configuration for LedgerFuzzer."""

    count: int = 1000
    anomaly_rate: float = 0.05
    seed: int = 42
    tax_jurisdiction: Optional[str] = None
    multi_currency: bool = False
    base_currency: str = "USD"
    reporting_currency: str = "USD"
    macro_seasonality: bool = False
    coa_path: Optional[str] = None
    company_codes: list[str] = field(default_factory=lambda: ["1000", "2000", "3000"])


@dataclass
class GenerationResult:
    """Result container returned by LedgerFuzzer.generate()."""

    batch: Batch
    manifest: Optional[GroundTruthManifest] = None

    def verify_invariants(self) -> InvariantReport:
        """Verify double-entry, period, and COA invariants across the generated batch."""
        from gl_fuzzer.verification.invariants import InvariantVerifier

        report = InvariantVerifier.verify_batch(self.batch)
        if not report.is_globally_balanced or report.unbalanced_entries_count > 0:
            raise AssertionError(f"Invariant verification failed: {report.violations}")
        return report

    def export(self, fmt: ExportFormat, path: str | Path) -> Path:
        """Export the generated batch to 'acdoca', 'gl', 'csv', 'parquet', or 'json'."""
        from gl_fuzzer.exporters.acdoca_exporter import SAPACDOCAExporter
        from gl_fuzzer.exporters.csv_exporter import CSVGLExporter
        from gl_fuzzer.exporters.manifest_exporter import ManifestExporter
        from gl_fuzzer.exporters.parquet_exporter import ParquetGLExporter

        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fmt_lower = fmt.lower()

        if fmt_lower == "acdoca":
            SAPACDOCAExporter.export_parquet(self.batch.entries, out_path)
        elif fmt_lower in ("gl", "parquet"):
            ParquetGLExporter.export(self.batch.entries, out_path)
        elif fmt_lower == "csv":
            CSVGLExporter.export(self.batch.entries, out_path)
        elif fmt_lower == "json":
            out_path.write_text(self.batch.model_dump_json(indent=2), encoding="utf-8")
        else:
            raise ValueError(f"Unsupported export format: {fmt!r}")

        if self.manifest is not None:
            manifest_path = out_path.with_name(f"{out_path.stem}_manifest.json")
            ManifestExporter.export_json(self.manifest, manifest_path)
        return out_path


class LedgerFuzzer:
    """High-level public SDK entry point for synthetic GL generation."""

    def __init__(self, config: Optional[FuzzerConfig] = None) -> None:
        self.config = config or FuzzerConfig()

    def generate(self) -> GenerationResult:
        """Generate a calibrated synthetic general ledger batch."""
        from gl_fuzzer.generators.base_engine import BaseSynthesisEngine
        from gl_fuzzer.anomalies.pipeline import AnomalyPipeline
        from gl_fuzzer.models.coa import ChartOfAccounts
        from gl_fuzzer.tax import TaxJurisdiction, TaxLocalizationEngine

        from gl_fuzzer.models.coa_loader import load_coa_from_file

        coa = load_coa_from_file(self.config.coa_path) if self.config.coa_path else ChartOfAccounts.create_default()
        engine = BaseSynthesisEngine(
            coa=coa,
            seed=self.config.seed,
            company_codes=self.config.company_codes,
        )
        batch = engine.generate_batch(target_entry_count=self.config.count)

        if self.config.tax_jurisdiction:
            jurisdiction = TaxJurisdiction.from_code(self.config.tax_jurisdiction)
            tax_engine = TaxLocalizationEngine()
            for entry in batch.entries:
                tax_engine.apply_tax_to_entry(entry, jurisdiction=jurisdiction)

        manifest: Optional[GroundTruthManifest] = None
        if self.config.anomaly_rate > 0:
            pipeline = AnomalyPipeline(coa=coa, seed=self.config.seed)
            from gl_fuzzer.models.manifest import GroundTruthManifest

            records = pipeline.inject_anomalies(batch, overall_anomaly_rate=self.config.anomaly_rate)
            manifest = GroundTruthManifest(
                dataset_id=batch.batch_id,
                generated_at=batch.created_at,
                total_entries=len(batch.entries),
                anomalous_entries=sum(1 for e in batch.entries if e.is_anomaly),
                records=records if isinstance(records, list) else [],
            )

        return GenerationResult(batch=batch, manifest=manifest)
