"""Enterprise GL Fuzzer CLI powered by Typer and Rich."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json
import multiprocessing
import os
from pathlib import Path
import time
from typing import Optional
import pyarrow.parquet as pq
from rich.panel import Panel
from rich.table import Table
import typer

from gl_fuzzer.models.coa import ChartOfAccounts
from gl_fuzzer.models.journal import Batch, DebitCredit, DocumentType, JournalEntry, LineItem
from gl_fuzzer.models.manifest import GroundTruthManifest
from gl_fuzzer.generators.base_engine import BaseSynthesisEngine
from gl_fuzzer.anomalies.pipeline import AnomalyPipeline
from gl_fuzzer.verification.invariants import InvariantVerifier
from gl_fuzzer.verification.audit_metrics import ForensicAuditEvaluator
from gl_fuzzer.exporters.parquet_exporter import ParquetGLExporter
from gl_fuzzer.exporters.csv_exporter import CSVGLExporter
from gl_fuzzer.exporters.sap_bseg_exporter import SAPBSEGExporter
from gl_fuzzer.exporters.manifest_exporter import ManifestExporter
from gl_fuzzer.exporters.acdoca_exporter import SAPACDOCAExporter
from gl_fuzzer.exporters.streaming_parquet import StreamingParquetExporter
from gl_fuzzer.generators.streaming_engine import ChunkedSynthesisEngine
from gl_fuzzer.tax import TaxJurisdiction, TaxLocalizationEngine
from gl_fuzzer.connectors import (
    ERPConnectionConfig,
    MockERPConnector,
    ODataV4Connector,
    OracleRESTConnector,
    SAPRFCConnector,
)
from gl_fuzzer.subledgers import (
    SalesOrderFulfillmentEngine,
    ThreeWayMatchingEngine,
    WarehouseInventory,
)
from gl_fuzzer.streaming import (
    EventHubGLPublisher,
    KafkaGLPublisher,
    KinesisGLPublisher,
)
from gl_fuzzer.fuzzing import (
    FuzzingCampaign,
    MockEnterpriseERPApplication,
    RelationalLedgerTarget,
)
from gl_fuzzer.agents import (
    AgentPersona,
    AuditorDeceptionAgent,
    CollusiveVendorAgent,
    ExecutivePretextAgent,
    MultiTurnDialogueSimulator,
    PersuasionTactic,
)
from gl_fuzzer.documents.email_generator import EmailThreadGenerator
from gl_fuzzer.legacy_protocols import (
    EDIEngine,
    LegacyProtocolType,
    MainframeEngine,
    ProtocolFuzzAnomaly,
)
from gl_fuzzer.generators.parallel_engine import MultiCoreSynthesisEngine
from gl_fuzzer.ml_generative import GaussianCopulaSynthesizer, TabularVAESynthesizer
from gl_fuzzer.exporters import (
    WorkdayExporter,
    D365Exporter,
    NetSuiteExporter,
    OracleFCExporter,
)
from gl_fuzzer.dlt import (
    MerkleLedger,
    FabricLedgerSimulator,
    EVMSmartContractSimulator,
    RWSetVersionConflict,
)
from gl_fuzzer.subledgers.fixed_assets import FixedAssetSubledger, AssetClass
from gl_fuzzer.subledgers.treasury import TreasurySubledger, FacilityType
from gl_fuzzer.subledgers.fx_revaluation import ForeignCurrencyValuationEngine



from gl_fuzzer.cli.app import app, console

@app.command(name="fagl-fcv")
def run_fagl_fcv_cmd(
    company_code: str = typer.Option("1000", "--company-code", "-c", help="Company code for foreign currency valuation"),
    out_dir: Path = typer.Option(Path("./output"), "--out-dir", "-o", help="Output directory"),
    items_count: int = typer.Option(5, "--items", "-n", help="Number of synthetic open foreign currency items to revalue"),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed for rate simulation"),
):
    """Executes SAP FAGL_FCV month-end Foreign Currency Valuation run."""
    console.print(Panel.fit(
        "[bold cyan]SAP FAGL_FCV Foreign Currency Valuation Engine[/bold cyan]\n"
        "[dim]ASC 830 / IAS 21 Balance Sheet Revaluation & Day-1 Reversals[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    coa = ChartOfAccounts.create_default()
    engine = ForeignCurrencyValuationEngine(coa=coa, seed=seed)
    batch_id = f"FCV_BATCH_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"

    entries = engine.generate_synthetic_fcv_run(
        batch_id=batch_id,
        company_code=company_code,
        num_open_items=items_count,
        post_auto_reversal=True,
    )

    table = Table(title="[bold green]FAGL_FCV Valuation Vouchers Generated[/bold green]")
    table.add_column("Doc Number", style="cyan")
    table.add_column("Type", style="magenta")
    table.add_column("Posting Date", style="yellow")
    table.add_column("Header Text", style="white")
    table.add_column("Total Debits", style="green")
    table.add_column("Total Credits", style="green")
    table.add_column("Balanced", style="bold green")

    for e in entries:
        table.add_row(
            e.document_number,
            e.document_type.value,
            e.posting_date,
            e.header_text,
            f"${e.total_debits:,.2f}",
            f"${e.total_credits:,.2f}",
            "EXACT MATCH [PASS]" if e.is_balanced else "UNBALANCED [FAIL]",
        )
    console.print(table)

    out_dir.mkdir(parents=True, exist_ok=True)
    pq_path, pq_hash = ParquetGLExporter.export(entries, out_dir / "fcv_feed.parquet")
    csv_path, csv_hash = CSVGLExporter.export(entries, out_dir / "fcv_feed.csv")
    console.print(f"[green]Exported FAGL_FCV artifacts:[/green] {pq_path} ({pq_hash[:12]}...) & {csv_path} ({csv_hash[:12]}...)")

@app.command(name="subledger-assets")
def subledger_assets_cmd(
    method: str = typer.Option("COMPONENT", "--method", "-m", help="Depreciation method"),
    zombie: bool = typer.Option(False, "--zombie", help="Inject zombie asset depreciation after retirement"),
):
    """Runs Fixed Assets subledger lifecycle (IAS 16/36) and verifies double-entry balance."""
    from gl_fuzzer.subledgers.fixed_assets import FixedAssetSubledger, DepreciationMethod, AssetComponent, ZombieAssetMutator
    sub = FixedAssetSubledger()
    try:
        dep_m = DepreciationMethod(method.upper())
    except ValueError:
        dep_m = DepreciationMethod.STRAIGHT_LINE
    comps = [AssetComponent(component_id="C1", description="Frame", cost=Decimal("60000"), useful_life_months=120)] if dep_m == DepreciationMethod.COMPONENT else []
    asset, cap = sub.register_asset("CNC Lathe", Decimal("60000"), 60, "2026-01-01", depreciation_method=dep_m, components=comps)
    dep = sub.calculate_monthly_depreciation(asset.asset_id, "2026-01-31")
    vouchers = [v for v in (cap, dep) if v]
    if zombie:
        ret = sub.retire_asset(asset.asset_id, Decimal("10000"), "2026-02-15")
        zom = ZombieAssetMutator.mutate(sub, asset.asset_id, "2026-03-31")
        vouchers.extend([v for v in (ret, zom) if v])
    console.print(f"[green]FixedAsset {asset.asset_id} ({dep_m.value}):[/green] Carrying={asset.carrying_value}, Vouchers={len(vouchers)}, Balanced={all(v.is_balanced for v in vouchers)}")


@app.command(name="subledger-treasury")
def subledger_treasury_cmd(
    breach: bool = typer.Option(False, "--breach", help="Simulate covenant breach & suppression fraud"),
):
    """Runs IFRS 9 Treasury Debt EIR amortization and IRS derivative hedging check."""
    from gl_fuzzer.subledgers.treasury import TreasurySubledger, FacilityType, CovenantSuppressionMutator
    ts = TreasurySubledger()
    fac, e1 = ts.issue_facility("FAC-01", FacilityType.CORPORATE_BOND, Decimal("500000"), Decimal("485000"), Decimal("0.05"), 60, "2026-01-01", "2031-01-01", effective_interest_rate=Decimal("0.058"))
    e2 = ts.amortize_monthly_interest(fac.facility_id, "2026-01-31")
    cov = ts.evaluate_covenants(Decimal("500000"), Decimal("100000") if breach else Decimal("250000"), Decimal("80000"), Decimal("25000"), Decimal("650000"), Decimal("400000"))
    if breach:
        _ = CovenantSuppressionMutator.mutate(ts, fac.facility_id, Decimal("100000"), "2026-02-28")
    console.print(f"[green]Treasury {fac.facility_id}:[/green] Leverage={cov.leverage_ratio}, Compliant={not cov.is_breached}, Breaches={cov.breach_reasons}, Vouchers={len([e for e in (e1, e2) if e and e.is_balanced])}")
