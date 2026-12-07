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
from rich.console import Console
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


app = typer.Typer(help="Synthetic General Ledger Fuzzer & Calibrated Anomaly Engine | Made with <3 by Atiqul-Akash (GitHub: Atiqul-Akash)")
console = Console()



@app.command()
def generate(
    count: int = typer.Option(1000, "--count", "-n", help="Target number of baseline journal entries to synthesize"),
    anomaly_rate: float = typer.Option(0.05, "--anomaly-rate", "-r", help="Target anomaly injection rate (0.0 to 1.0)"),
    seed: Optional[int] = typer.Option(42, "--seed", "-s", help="Random seed for reproducible generation"),
    out_dir: Path = typer.Option(Path("./output"), "--out-dir", "-o", help="Directory for exported artifacts"),
    export_formats: str = typer.Option("parquet,csv,sap", "--export-formats", "-f", help="Comma-separated formats: parquet,csv,sap,acdoca"),
    acdoca: bool = typer.Option(False, "--acdoca", help="Export SAP S/4HANA Universal Journal (ACDOCA) 44-column format"),
    multi_currency: bool = typer.Option(False, "--multi-currency", help="Enable ASC 830 / IAS 21 multi-currency triangulation"),
    seasonality: bool = typer.Option(False, "--seasonality", help="Enable macro-economic quarter-end hockey stick and seasonality"),
    stream_chunks: Optional[int] = typer.Option(None, "--stream-chunks", help="Stream generation in chunks to bound RAM usage"),
    tax_jurisdiction: Optional[str] = typer.Option(None, "--tax-jurisdiction", help="Tax jurisdiction: US_CA, US_TX, US_NY, EU_DE, EU_FR, UK, IN_GST, GLOBAL"),
    enable_wht: bool = typer.Option(False, "--enable-wht", help="Enable Withholding Tax (WHT) statutory deduction on disbursements"),
    enable_subledgers: bool = typer.Option(False, "--enable-subledgers", help="Enable stateful warehouse inventory and 3-way matching engine"),
    erp_sync: Optional[str] = typer.Option(None, "--erp-sync", help="Sync with ERP before generation: mock, odata, rfc, oracle"),
    stream_target: Optional[str] = typer.Option(None, "--stream-target", help="Real-time streaming target: kafka, kinesis, eventhub"),
    stream_topic: str = typer.Option("gl.transactions.v1", "--stream-topic", help="Streaming topic name"),
    stream_rate: Optional[int] = typer.Option(None, "--stream-rate", help="Max streaming rate in events per second"),
    fagl_fcv: bool = typer.Option(False, "--fagl-fcv", help="Run SAP FAGL_FCV month-end foreign currency valuation and Day-1 reversal runs"),
):
    """Synthesizes balanced GL batches, injects calibrated micro-anomalies, and exports dual artifacts."""
    console.print(Panel.fit(
        "[bold cyan]Synthetic General Ledger Fuzzer v0.7.0[/bold cyan]\n"
        "[dim]Double-Entry Synthesis & Calibrated Anomaly Engine[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    start_time = time.perf_counter()
    coa = ChartOfAccounts.create_default()

    # Step 0: ERP Synchronization (if requested)
    erp_conn = None
    if erp_sync:
        console.print(f"[blue][Sync] Connecting to {erp_sync.upper()} ERP gateway...[/blue]")
        if erp_sync.lower() == "odata":
            erp_conn = ODataV4Connector(coa=coa)
        elif erp_sync.lower() == "rfc":
            erp_conn = SAPRFCConnector(coa=coa)
        elif erp_sync.lower() == "oracle":
            erp_conn = OracleRESTConnector(coa=coa)
        else:
            erp_conn = MockERPConnector(coa=coa)
        erp_conn.connect()
        coa = erp_conn.fetch_chart_of_accounts("1000")
        console.print(f"[blue][Sync] Active CoA synchronized ({len(coa.accounts)} accounts).[/blue]")

    # Setup tax engine
    tax_eng = None
    if tax_jurisdiction:
        jur_enum = TaxJurisdiction.from_code(tax_jurisdiction)
        console.print(f"[cyan][Tax] Initializing Tax Localization Engine ({jur_enum.value})...[/cyan]")
        tax_eng = TaxLocalizationEngine(default_jurisdiction=jur_enum)

    # Setup subledgers
    inv = None
    twm = None
    sales_ful = None
    if enable_subledgers:
        console.print("[cyan][Subledgers] Initializing Warehouse Inventory & 3-Way Matching Engine...[/cyan]")
        inv = WarehouseInventory.create_default()
        twm = ThreeWayMatchingEngine(inventory=inv, coa=coa)
        sales_ful = SalesOrderFulfillmentEngine(inventory=inv, coa=coa)

    # Setup streaming publisher
    stream_pub = None
    if stream_target:
        console.print(f"[magenta][Streaming] Initializing {stream_target.upper()} stream publisher...[/magenta]")
        if stream_target.lower() == "kinesis":
            stream_pub = KinesisGLPublisher(stream_name=stream_topic)
        elif stream_target.lower() == "eventhub":
            stream_pub = EventHubGLPublisher(eventhub_name=stream_topic)
        else:
            stream_pub = KafkaGLPublisher()
        stream_pub.connect()

    if multi_currency or seasonality or stream_chunks or stream_pub:
        console.print(f"[green][Step 1] Synthesizing {count:,} baseline journal entries via Chunked Engine (Multi-Currency={multi_currency}, Seasonality={seasonality})...[/green]")
        engine = ChunkedSynthesisEngine(
            coa=coa,
            seed=seed,
            multi_currency=multi_currency,
            macro_seasonality=seasonality,
        )
        # Pass injected dependencies to underlying base engine
        engine.base_engine.tax_engine = tax_eng
        engine.base_engine.inventory = inv
        engine.base_engine.three_way_match = twm
        engine.base_engine.sales_fulfillment = sales_ful
        engine.base_engine.erp_connector = erp_conn

        chunk_sz = stream_chunks or min(count, 10000)
        batch_entries = []
        anomaly_records = []
        for c_entries, c_anoms in engine.stream_chunks(
            total_entries=count,
            chunk_size=chunk_sz,
            anomaly_rate=anomaly_rate,
            stream_publisher=stream_pub,
            stream_topic=stream_topic,
            rate_limit_eps=stream_rate,
        ):
            batch_entries.extend(c_entries)
            anomaly_records.extend(c_anoms)

        batch_entries.sort(key=lambda e: (e.posting_date, getattr(e, "entry_time", "00:00:00") or "00:00:00"))
        batch_id = f"BATCH_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        batch = Batch(batch_id=batch_id, created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), entries=batch_entries)
    else:
        engine = BaseSynthesisEngine(
            coa=coa,
            seed=seed,
            tax_engine=tax_eng,
            inventory=inv,
            three_way_match=twm,
            sales_fulfillment=sales_ful,
            erp_connector=erp_conn,
        )
        console.print(f"[green][Step 1] Synthesizing {count:,} clean baseline journal entries across P2P, O2C, and R2R...[/green]")
        batch_id = f"BATCH_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
        batch = engine.generate_batch(batch_id=batch_id, target_entry_count=count)

        console.print(f"[yellow][Step 2] Injecting calibrated micro-anomalies at target rate {anomaly_rate:.1%}...[/yellow]")
        pipeline = AnomalyPipeline(coa=coa, seed=seed)
        anomaly_records = pipeline.inject_anomalies(batch=batch, overall_anomaly_rate=anomaly_rate)

    # Apply Withholding Tax to vendor disbursements if enabled
    if enable_wht:
        if tax_eng:
            for entry in batch.entries:
                if entry.document_type == DocumentType.KZ:
                    tax_eng.wht_engine.apply_wht_to_payment_entry(entry)
        else:
            from gl_fuzzer.tax.withholding import WithholdingTaxEngine
            wht_engine = WithholdingTaxEngine()
            for entry in batch.entries:
                if entry.document_type == DocumentType.KZ:
                    wht_engine.apply_wht_to_payment_entry(entry)

    # Apply SAP FAGL_FCV month-end foreign currency valuation if enabled
    if fagl_fcv:
        console.print("[cyan][FCV] Running SAP FAGL_FCV Foreign Currency Valuation across open items...[/cyan]")
        fcv_engine = ForeignCurrencyValuationEngine(coa=coa, seed=seed)
        fcv_entries = fcv_engine.generate_synthetic_fcv_run(batch_id=batch.batch_id, company_code="1000", post_auto_reversal=True)
        batch.entries.extend(fcv_entries)
        batch.entries.sort(key=lambda e: (e.posting_date, getattr(e, "entry_time", "00:00:00") or "00:00:00"))
        console.print(f"[bold green][PASS] FAGL_FCV Completed:[/bold green] Synthesized {len(fcv_entries)} valuation and Day-1 reversal vouchers.")

    # 3. Mathematical Invariant Verification Gate
    console.print("[blue][Step 3] Invariant Gate: Verifying Debits == Credits across all batches and entries...[/blue]")
    invariant_report = InvariantVerifier.verify_batch(batch)

    if not invariant_report.is_globally_balanced or invariant_report.unbalanced_entries_count > 0:
        console.print(f"[bold red][FAIL] INVARIANT ERROR: Found {invariant_report.unbalanced_entries_count} unbalanced entries![/bold red]")
        for v in invariant_report.violations[:5]:
            console.print(f"  - {v.entry_id}: {v.message}")
        raise typer.Exit(code=1)

    console.print(f"[bold green][PASS] Invariant Verified:[/bold green] All {len(batch.entries):,} entries strictly balanced. Total Debits == Total Credits == ${batch.total_debits:,.2f}")

    # 4. Prepare Ground-Truth Manifest
    out_dir.mkdir(parents=True, exist_ok=True)
    anom_breakdown = dict(Counter(rec.anomaly_type.value for rec in anomaly_records))

    anomalous_entry_ids = set()
    for rec in anomaly_records:
        anomalous_entry_ids.update(rec.affected_entry_ids)

    manifest = GroundTruthManifest(
        dataset_id=batch_id,
        generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        seed=seed,
        total_batches=1,
        total_entries=len(batch.entries),
        total_lines=batch.total_line_count,
        clean_entries_count=len(batch.entries) - len(anomalous_entry_ids),
        anomalous_entries_count=len(anomalous_entry_ids),
        anomaly_rate=round(len(anomalous_entry_ids) / len(batch.entries), 4) if batch.entries else 0.0,
        anomaly_breakdown=anom_breakdown,
        anomalies=anomaly_records,
    )

    # 5. Dual-Artifact Export
    console.print(f"[magenta][Step 4] Exporting artifacts to {out_dir.resolve()}...[/magenta]")
    formats = [f.strip().lower() for f in export_formats.split(",") if f.strip()]

    export_summary = []

    # Parquet Feed
    parquet_path = out_dir / "gl_feed.parquet"
    if "parquet" in formats:
        _, p_hash = ParquetGLExporter.export(batch.entries, parquet_path)
        manifest.dataset_sha256 = p_hash
        export_summary.append(("Parquet GL Feed", str(parquet_path), p_hash[:16] + "..."))

    # CSV Feed
    csv_path = out_dir / "gl_feed.csv"
    if "csv" in formats:
        _, c_hash = CSVGLExporter.export(batch.entries, csv_path)
        if not manifest.dataset_sha256:
            manifest.dataset_sha256 = c_hash
        export_summary.append(("CSV GL Feed", str(csv_path), c_hash[:16] + "..."))

    # SAP BKPF / BSEG Format
    if "sap" in formats:
        sap_results = SAPBSEGExporter.export(batch.entries, out_dir / "sap")
        for table_name, (sp_path, s_hash) in sap_results.items():
            export_summary.append((f"SAP {table_name}", str(sp_path), s_hash[:16] + "..."))

    # SAP S/4HANA ACDOCA Universal Journal Format
    if acdoca or "acdoca" in formats:
        acdoca_pq_path = out_dir / "acdoca_feed.parquet"
        _, a_p_hash = SAPACDOCAExporter.export_parquet(batch.entries, acdoca_pq_path)
        export_summary.append(("SAP ACDOCA (Parquet)", str(acdoca_pq_path), a_p_hash[:16] + "..."))

        acdoca_csv_path = out_dir / "acdoca_feed.csv"
        _, a_c_hash = SAPACDOCAExporter.export_csv(batch.entries, acdoca_csv_path)
        export_summary.append(("SAP ACDOCA (CSV)", str(acdoca_csv_path), a_c_hash[:16] + "..."))

    # Export Manifests (JSON & Parquet)
    json_manifest_path = out_dir / "ground_truth_manifest.json"
    _, m_hash = ManifestExporter.export_json(manifest, json_manifest_path)
    export_summary.append(("Audit Manifest (JSON)", str(json_manifest_path), m_hash[:16] + "..."))

    parquet_manifest_path = out_dir / "ground_truth_manifest.parquet"
    _, mp_hash = ManifestExporter.export_parquet(manifest, parquet_manifest_path)
    export_summary.append(("Audit Manifest (Parquet)", str(parquet_manifest_path), mp_hash[:16] + "..."))

    elapsed = time.perf_counter() - start_time

    # Display Generation Summary
    summary_table = Table(title="Generation & Verification Summary", show_header=True, header_style="bold cyan")
    summary_table.add_column("Metric", style="bold")
    summary_table.add_column("Value", justify="right")

    summary_table.add_row("Total Journal Entries", f"{len(batch.entries):,}")
    summary_table.add_row("Total Line Items", f"{batch.total_line_count:,}")
    summary_table.add_row("Total Debit Volume", f"${batch.total_debits:,.2f}")
    summary_table.add_row("Total Credit Volume", f"${batch.total_credits:,.2f}")
    summary_table.add_row("Double-Entry Delta", f"${batch.total_debits - batch.total_credits:.2f} (Zero Sum)")
    summary_table.add_row("Clean Entries", f"{manifest.clean_entries_count:,}")
    summary_table.add_row("Anomalous Entries", f"{manifest.anomalous_entries_count:,}")
    summary_table.add_row("Effective Anomaly Rate", f"{manifest.anomaly_rate:.2%}")
    summary_table.add_row("Elapsed Time", f"{elapsed:.2f}s ({len(batch.entries)/elapsed:,.0f} entries/s)")
    console.print(summary_table)

    # Anomaly Breakdown Table
    anom_table = Table(title="Calibrated Micro-Anomalies Injected", show_header=True, header_style="bold yellow")
    anom_table.add_column("Anomaly Type", style="bold")
    anom_table.add_column("Incidents", justify="right")
    for a_type, c_count in manifest.anomaly_breakdown.items():
        anom_table.add_row(a_type, str(c_count))
    console.print(anom_table)

    # Artifacts Table
    art_table = Table(title="Dual-Artifact Export Manifest", show_header=True, header_style="bold magenta")
    art_table.add_column("Artifact", style="bold")
    art_table.add_column("Path")
    art_table.add_column("SHA-256 Digest (Truncated)")
    for a_name, a_path, a_h in export_summary:
        art_table.add_row(a_name, a_path, a_h)
    console.print(art_table)


@app.command()
def verify(
    dataset: Path = typer.Option(..., "--dataset", "-d", help="Path to gl_feed.parquet or gl_feed.csv"),
    manifest: Optional[Path] = typer.Option(None, "--manifest", "-m", help="Optional path to ground_truth_manifest.json"),
):
    """Verifies strict double-entry balance and validates ground-truth manifest linkage."""
    console.print(Panel.fit("[bold blue]General Ledger Invariant Verification[/bold blue]"))

    if not dataset.exists():
        console.print(f"[bold red]Dataset not found: {dataset}[/bold red]")
        raise typer.Exit(code=1)

    # Load entries
    entries = _load_entries_from_file(dataset)
    report = InvariantVerifier.verify_entries(entries)

    table = Table(title="Mathematical Invariant Verification Results")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Details")

    table.add_row(
        "Sum(Debits) == Sum(Credits)",
        "[green]PASS[/green]" if report.is_globally_balanced else "[red]FAIL[/red]",
        f"Debits: ${report.total_debits:,.2f} | Credits: ${report.total_credits:,.2f}",
    )
    table.add_row(
        "Individual Entry Balance",
        "[green]PASS[/green]" if report.unbalanced_entries_count == 0 else "[red]FAIL[/red]",
        f"{report.total_entries_checked - report.unbalanced_entries_count} / {report.total_entries_checked} balanced",
    )
    console.print(table)

    if manifest and manifest.exists():
        with open(manifest, "r", encoding="utf-8") as f:
            manifest_data = json.load(f)
        console.print(f"[cyan]Manifest Linked: {len(manifest_data.get('anomalies', []))} anomaly records documented.[/cyan]")


@app.command()
def audit_report(
    dataset: Path = typer.Option(..., "--dataset", "-d", help="Path to gl_feed.parquet or gl_feed.csv"),
    manifest: Optional[Path] = typer.Option(None, "--manifest", "-m", help="Optional ground truth manifest to calculate detection accuracy"),
):
    """Runs automated forensic audit scripts (SOX 404 tests) to detect anomalies in the dataset."""
    console.print(Panel.fit("[bold red]Forensic Audit Screening Report[/bold red]\n[dim]SOX-404 Automated Audit Testing Suite[/dim]"))

    entries = _load_entries_from_file(dataset)

    # 1. Benford's Law Chi-Square Test
    benford_res = ForensicAuditEvaluator.evaluate_benford_compliance(entries)

    # 2. DOA Split Approval Clusters
    doa_res = ForensicAuditEvaluator.detect_doa_split_clusters(entries)

    # 3. Off-Hours and Ghost Manual Entries
    off_hours_res = ForensicAuditEvaluator.detect_off_hours_and_ghost_entries(entries)

    # 4. Anomalous Account Pairings
    pairings_res = ForensicAuditEvaluator.detect_anomalous_pairings(entries)

    # 5. Intercompany Circular Round-Tripping
    ic_res = ForensicAuditEvaluator.detect_intercompany_cycles(entries)

    # 6. Statutory Withholding Tax (WHT) Evasion
    wht_res = ForensicAuditEvaluator.detect_wht_evasion(entries)

    # 7. Phantom Purchase Order / 3-Way Match Bypass
    phantom_res = ForensicAuditEvaluator.detect_phantom_po_bypass(entries)

    # 8. Concealed Inventory Shrinkage
    shrinkage_res = ForensicAuditEvaluator.detect_inventory_shrinkage_concealment(entries)

    # 9. Duplicate Document / Streaming Replay Attack
    replay_res = ForensicAuditEvaluator.detect_streaming_replay_attack(entries)

    # Render Audit Table
    report_table = Table(title="SOX 404 / Forensic Audit Test Results", show_header=True, header_style="bold red")
    report_table.add_column("Audit Control / Test", style="bold")
    report_table.add_column("Signal Injected / Detected", justify="center")
    report_table.add_column("Findings & Metric Details")

    # Benford
    b_status = "[bold red]SIGNAL DETECTED[/bold red]" if benford_res["is_anomalous"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-DATA: Benford Law First-Digit Screening",
        b_status,
        f"Chi2: {benford_res['chi2_statistic']}, p-val: {benford_res['p_value']:.4e} ({benford_res['forensic_conclusion']})"
    )

    # DOA
    d_status = f"[bold red]{doa_res['detected_clusters_count']} CLUSTERS[/bold red]" if doa_res["has_doa_violations"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-P2P: Split Approval DOA Threshold Bypass",
        d_status,
        f"Found {doa_res['detected_clusters_count']} clusters in [$9,500, $9,999] targeting identical vendors within 48h"
    )

    # Off-hours
    o_status = f"[bold red]{off_hours_res['off_hours_flagged_count']} ENTRIES[/bold red]" if off_hours_res["has_unauthorized_mj_entries"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-MJE: Unauthorized Off-Hours / Weekend MJEs",
        o_status,
        f"{off_hours_res['off_hours_flagged_count']} manual journal entries posted 02:00-04:30 or on weekends by dormant accounts"
    )

    # Pairings
    p_status = f"[bold red]{pairings_res['flagged_pairings_count']} VIOLATIONS[/bold red]" if pairings_res["has_topological_violations"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-GL: Topological Anomalous Account Pairings",
        p_status,
        f"Found {pairings_res['flagged_pairings_count']} prohibited pairings (Cash<->Expense bypass, Suspense 99999, PPE bypass)"
    )

    # Round trip
    ic_status = f"[bold red]{ic_res['detected_cycles_count']} CYCLES[/bold red]" if ic_res["has_circular_round_tripping"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-IC: Circular Intercompany Round-Tripping",
        ic_status,
        f"Detected {ic_res['detected_cycles_count']} directed loops across subsidiaries: {ic_res['cycles'][:2]}"
    )

    # WHT evasion
    w_status = f"[bold red]{wht_res['flagged_wht_evasion_count']} EVASIONS[/bold red]" if wht_res["has_wht_evasion"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-TAX: Statutory Withholding Tax Omission",
        w_status,
        f"{wht_res['flagged_wht_evasion_count']} vendor disbursements checked ({wht_res['total_disbursements_checked']} KZ docs)"
    )

    # Phantom PO
    ph_status = f"[bold red]{phantom_res['flagged_phantom_invoices_count']} BYPASSES[/bold red]" if phantom_res["has_phantom_po_violations"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-3WM: Phantom Purchase Order Match Bypass",
        ph_status,
        f"{phantom_res['flagged_phantom_invoices_count']} invoices missing matching Goods Receipt ({phantom_res['total_invoices_checked']} checked)"
    )

    # Inventory Shrinkage
    sh_status = f"[bold red]{shrinkage_res['flagged_shrinkage_count']} WRITEDOWNS[/bold red]" if shrinkage_res["has_shrinkage_anomalies"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-INV: Concealed Inventory Shrinkage",
        sh_status,
        f"{shrinkage_res['flagged_shrinkage_count']} suspicious 14xxx credits to suspense/retained earnings"
    )

    # Replay Attack
    rp_status = f"[bold red]{replay_res['duplicate_documents_count']} DUPLICATES[/bold red]" if replay_res["has_replay_attack"] else "[green]NORMAL[/green]"
    report_table.add_row(
        "SOX-404-STM: Document Replay / Duplicate IDs",
        rp_status,
        f"{replay_res['duplicate_documents_count']} duplicate document numbers across {replay_res['total_entries_checked']} entries"
    )

    console.print(report_table)

    # Optional precision/recall scoring against ground-truth manifest
    if manifest and manifest.exists():
        mdata = json.loads(manifest.read_text(encoding="utf-8"))
        truth_ids = set()
        for rec in mdata.get("anomalies", []):
            truth_ids.update(rec.get("affected_entry_ids", []))

        flagged_ids = set()
        for cl in doa_res.get("clusters", []):
            for eid in cl.get("affected_entry_ids", cl.get("entry_ids", [])):
                flagged_ids.add(eid)
        for item in off_hours_res.get("flagged_entries", []):
            if item.get("entry_id"):
                flagged_ids.add(item["entry_id"])
        for item in pairings_res.get("pairings", []):
            if item.get("entry_id"):
                flagged_ids.add(item["entry_id"])
        for item in wht_res.get("flagged_disbursements", []):
            if item.get("entry_id"):
                flagged_ids.add(item["entry_id"])
        for item in phantom_res.get("flagged_invoices", []):
            if item.get("entry_id"):
                flagged_ids.add(item["entry_id"])
        for item in shrinkage_res.get("flagged_entries", []):
            if item.get("entry_id"):
                flagged_ids.add(item["entry_id"])
        dup_docs = set(replay_res.get("duplicate_document_numbers", []))
        for e in entries:
            if e.document_number in dup_docs:
                flagged_ids.add(e.entry_id)

        tp = len(truth_ids & flagged_ids)
        fp = len(flagged_ids - truth_ids)
        fn = len(truth_ids - flagged_ids)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        eval_table = Table(title="Ground-Truth Detection Accuracy vs Manifest", show_header=True, header_style="bold cyan")
        eval_table.add_column("Metric", style="bold")
        eval_table.add_column("Value", justify="right")
        eval_table.add_row("Manifest Anomalous Entries", str(len(truth_ids)))
        eval_table.add_row("Rule-Flagged Entry IDs", str(len(flagged_ids)))
        eval_table.add_row("True Positives / FP / FN", f"{tp} / {fp} / {fn}")
        eval_table.add_row("Precision / Recall / F1", f"{precision:.1%} / {recall:.1%} / {f1:.1%}")
        console.print(eval_table)


@app.command()
def benchmark(
    count: int = typer.Option(10000, "--count", "-n", help="Number of entries to benchmark"),
    anomaly_rate: float = typer.Option(0.05, "--anomaly-rate", "-r", help="Anomaly rate"),
):
    """Benchmarks transaction synthesis and anomaly fuzzing throughput."""
    console.print(f"[bold cyan]Running throughput benchmark for {count:,} transactions...[/bold cyan]")
    start = time.perf_counter()

    coa = ChartOfAccounts.create_default()
    engine = BaseSynthesisEngine(coa=coa, seed=42)
    batch = engine.generate_batch(target_entry_count=count)
    gen_time = time.perf_counter() - start

    fuzz_start = time.perf_counter()
    pipeline = AnomalyPipeline(coa=coa, seed=42)
    records = pipeline.inject_anomalies(batch, overall_anomaly_rate=anomaly_rate)
    fuzz_time = time.perf_counter() - fuzz_start

    inv_start = time.perf_counter()
    report = InvariantVerifier.verify_batch(batch)
    inv_time = time.perf_counter() - inv_start

    total_time = time.perf_counter() - start
    total_lines = batch.total_line_count

    bench_table = Table(title=f"Benchmark Results ({count:,} entries, {total_lines:,} lines)")
    bench_table.add_column("Pipeline Stage", style="bold")
    bench_table.add_column("Time Elapsed", justify="right")
    bench_table.add_column("Throughput", justify="right")

    bench_table.add_row("1. Base Synthesis", f"{gen_time:.3f}s", f"{count/gen_time:,.0f} entries/s ({total_lines/gen_time:,.0f} lines/s)")
    bench_table.add_row("2. Anomaly Injection", f"{fuzz_time:.3f}s", f"{len(records)/fuzz_time:,.0f} anomalies/s")
    bench_table.add_row("3. Invariant Verification", f"{inv_time:.3f}s", f"{count/inv_time:,.0f} entries/s")
    bench_table.add_row("Total End-to-End", f"{total_time:.3f}s", f"{count/total_time:,.0f} entries/s")

    console.print(bench_table)


@app.command()
def gui(
    mode: str = typer.Option("web", "--mode", "-m", help="Interface mode: 'web' (modern browser app) or 'desktop' (native Windows window)"),
    port: int = typer.Option(8080, "--port", "-p", help="Port for web GUI server (used in web mode)"),
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host for web GUI server (use 0.0.0.0 inside containers)"),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not automatically open default web browser"),
):
    """Launches the user-friendly Graphical User Interface (Modern Web or Native Desktop)."""
    if mode.lower() == "desktop":
        console.print("[bold cyan]Launching Synthetic General Ledger Fuzzer Native Desktop GUI v0.7.0...[/bold cyan]\n[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]")
        from gl_fuzzer.desktop_gui import start_desktop_gui
        start_desktop_gui()
    else:
        console.print(f"[bold cyan]Launching Synthetic General Ledger Fuzzer Modern Web GUI v0.7.0 on {host}:{port}...[/bold cyan]\n[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]")
        from gl_fuzzer.web_gui import start_web_gui
        start_web_gui(port=port, open_browser=not no_browser, host=host)


def _load_entries_from_file(path: Path) -> list[JournalEntry]:
    """Helper to reconstruct JournalEntry list from Parquet or CSV."""
    if path.suffix == ".parquet":
        table = pq.read_table(path)
        pydict = table.to_pylist()
    elif path.suffix == ".csv":
        import csv
        with open(path, "r", encoding="utf-8") as f:
            pydict = list(csv.DictReader(f))
    else:
        raise ValueError(f"Unsupported file format: {path.suffix}")

    # Group lines by entry_id / BELNR
    first_row = pydict[0] if pydict else {}
    is_acdoca = "BELNR" in first_row and "DOCLN" in first_row and "WSL" in first_row

    entries_map = {}
    for row in pydict:
        if is_acdoca:
            eid = row["BELNR"]
            if eid not in entries_map:
                doc_type_val = row.get("BLART", "SA")
                try:
                    dtype = DocumentType(doc_type_val)
                except Exception:
                    dtype = DocumentType.SA

                is_anom_raw = row.get("IS_ANOMALY", False)
                if isinstance(is_anom_raw, str):
                    is_anomaly_val = is_anom_raw.strip().lower() in ("true", "1", "yes")
                else:
                    is_anomaly_val = bool(is_anom_raw)

                anom_ids = [x for x in str(row.get("ANOMALY_IDS", "")).split(",") if x] if is_anomaly_val else []
                bdate_raw = str(row.get("BUDAT", "20260101"))
                p_date = f"{bdate_raw[:4]}-{bdate_raw[4:6]}-{bdate_raw[6:8]}" if len(bdate_raw) == 8 else bdate_raw

                entries_map[eid] = {
                    "header": {
                        "entry_id": eid,
                        "batch_id": f"BATCH_{row.get('GJAHR', 2026)}",
                        "company_code": row.get("RBUKRS", "1000"),
                        "fiscal_year": int(row.get("GJAHR", 2026)),
                        "fiscal_period": int(row.get("POPER", 9)),
                        "document_type": dtype,
                        "document_number": eid,
                        "posting_date": p_date,
                        "document_date": p_date,
                        "entry_time": row.get("CPUTM", "09:30:00"),
                        "created_at": f"{p_date}T{row.get('CPUTM', '09:30:00')}Z",
                        "created_by": row.get("USNAM", "SYSTEM"),
                        "reference": row.get("XBLNR", ""),
                        "header_text": row.get("BKTXT", ""),
                        "business_cycle": row.get("BUSINESS_CYCLE", "R2R"),
                        "is_anomaly": is_anomaly_val,
                        "anomaly_ids": anom_ids,
                    },
                    "lines": [],
                }

            dc_val = row.get("DRCRK", "S")
            dc = DebitCredit.DEBIT if dc_val.upper() in ("DEBIT", "S") else DebitCredit.CREDIT

            raw_amount = row["WSL"]
            if isinstance(raw_amount, Decimal):
                amount_val = raw_amount
            elif isinstance(raw_amount, float):
                amount_val = Decimal(f"{raw_amount:.2f}")
            else:
                amount_val = Decimal(str(raw_amount))

            entries_map[eid]["lines"].append(
                LineItem(
                    line_id=f"{eid}-{row['DOCLN']}",
                    entry_id=eid,
                    line_number=int(row["DOCLN"]),
                    account_code=row["RACCT"],
                    account_name=row.get("TXT50", ""),
                    debit_credit=dc,
                    amount=amount_val,
                    currency=row.get("RWCUR", "USD"),
                    posting_key=row.get("BSCHL", "40"),
                    cost_center=row.get("RCNTR") or None,
                    profit_center=row.get("PRCTR") or None,
                    vendor_id=row.get("LIFNR") or None,
                    customer_id=row.get("KUNNR") or None,
                    trading_partner=row.get("VBUND") or None,
                    line_text=row.get("SGTXT", ""),
                    tax_code=row.get("MWSKZ") or None,
                    amount_local=Decimal(str(row["HSL"])) if row.get("HSL") is not None else amount_val,
                    currency_local=row.get("RHCUR", "USD"),
                    amount_group=Decimal(str(row["KSL"])) if row.get("KSL") is not None else amount_val,
                    currency_group=row.get("RKCUR", "USD"),
                    ledger_group=row.get("RLDNR", "0L"),
                    segment=row.get("SEGMENT") or None,
                    functional_area=row.get("FKBER") or None,
                    wbs_element=row.get("PS_POSID") or None,
                    asset_number=row.get("ANLN1") or None,
                    asset_subnumber=row.get("ANLN2") or None,
                    material_number=row.get("MATNR") or None,
                    plant=row.get("WERKS") or None,
                    tax_jurisdiction=row.get("TXJCD") or None,
                    clearing_doc=row.get("AUGBL") or None,
                )
            )
        else:
            eid = row["entry_id"]
            if eid not in entries_map:
                doc_type_val = row["document_type"]
                try:
                    dtype = DocumentType(doc_type_val)
                except Exception:
                    dtype = DocumentType.SA

                is_anom_raw = row.get("is_anomaly", False)
                if isinstance(is_anom_raw, str):
                    is_anomaly_val = is_anom_raw.strip().lower() in ("true", "1", "yes")
                else:
                    is_anomaly_val = bool(is_anom_raw)

                anom_ids = [x for x in str(row.get("anomaly_ids", "")).split(",") if x] if is_anomaly_val else []

                entries_map[eid] = {
                    "header": {
                        "entry_id": eid,
                        "batch_id": row["batch_id"],
                        "company_code": row["company_code"],
                        "fiscal_year": int(row["fiscal_year"]),
                        "fiscal_period": int(row["fiscal_period"]),
                        "document_type": dtype,
                        "document_number": row["document_number"],
                        "posting_date": row["posting_date"],
                        "document_date": row["document_date"],
                        "entry_time": row["entry_time"],
                        "created_at": row["created_at"],
                        "created_by": row["created_by"],
                        "reference": row["reference"],
                        "header_text": row["header_text"],
                        "business_cycle": row["business_cycle"],
                        "is_anomaly": is_anomaly_val,
                        "anomaly_ids": anom_ids,
                    },
                    "lines": [],
                }

            dc_val = row["debit_credit"]
            dc = DebitCredit.DEBIT if dc_val.upper() in ("DEBIT", "S") else DebitCredit.CREDIT

            raw_amount = row["amount"]
            if isinstance(raw_amount, Decimal):
                amount_val = raw_amount
            elif isinstance(raw_amount, float):
                amount_val = Decimal(f"{raw_amount:.2f}")
            else:
                amount_val = Decimal(str(raw_amount))

            def _opt_dec(val):
                if val is None or val == "":
                    return None
                if isinstance(val, Decimal):
                    return val
                if isinstance(val, float):
                    return Decimal(f"{val:.2f}")
                return Decimal(str(val))

            entries_map[eid]["lines"].append(
                LineItem(
                    line_id=row["line_id"],
                    entry_id=eid,
                    line_number=int(row["line_number"]),
                    account_code=row["account_code"],
                    account_name=row.get("account_name", ""),
                    debit_credit=dc,
                    amount=amount_val,
                    currency=row.get("currency", "USD"),
                    amount_local=_opt_dec(row.get("amount_local")),
                    currency_local=row.get("currency_local") or row.get("currency", "USD"),
                    amount_group=_opt_dec(row.get("amount_group")),
                    currency_group=row.get("currency_group") or row.get("currency", "USD"),
                    posting_key=row.get("posting_key", "40"),
                    cost_center=row.get("cost_center") or None,
                    profit_center=row.get("profit_center") or None,
                    segment=row.get("segment") or None,
                    vendor_id=row.get("vendor_id") or None,
                    customer_id=row.get("customer_id") or None,
                    trading_partner=row.get("trading_partner") or None,
                    clearing_doc=row.get("clearing_doc") or None,
                    line_text=row.get("line_text", ""),
                    tax_code=row.get("tax_code") or None,
                )
            )

    result = []
    for data in entries_map.values():
        entry = JournalEntry(**data["header"], lines=data["lines"])
        result.append(entry)

    return result


@app.command(name="fuzz-loop")
def fuzz_loop(
    iterations: int = typer.Option(5, "--iterations", "-i", help="Number of adaptive fuzzing loop cycles"),
    count: int = typer.Option(100, "--count", "-n", help="Journal entries synthesized per iteration"),
    target: str = typer.Option("mock", "--target", "-t", help="Execution target: 'mock' or 'sqlite'"),
    mutation_rate: float = typer.Option(0.35, "--mutation-rate", "-m", help="Mutation injection rate per iteration"),
    seed: Optional[int] = typer.Option(42, "--seed", "-s", help="Reproducibility seed"),
    out_dir: Path = typer.Option(Path("./output"), "--out-dir", "-o", help="Output directory for campaign report"),
):
    """Executes closed-loop dynamic security fuzzing campaign against an ERP target."""
    console.print(Panel.fit(
        "[bold red]Dynamic Security Fuzzing Feedback Loop[/bold red]\n"
        f"[dim]Adaptive Genetic Mutation & Target Resilience Probe (Target={target.upper()})[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    coa = ChartOfAccounts.create_default()
    if target.lower() == "sqlite":
        exec_target = RelationalLedgerTarget(coa=coa)
    else:
        exec_target = MockEnterpriseERPApplication(coa=coa)

    campaign = FuzzingCampaign(target=exec_target, coa=coa, seed=seed)
    console.print(f"[yellow]Launching {iterations} fuzzing cycles ({count} entries/iter, mutation_rate={mutation_rate:.1%})...[/yellow]")

    report = campaign.run(iterations=iterations, entries_per_iteration=count, mutation_rate=mutation_rate)

    # Render summary table
    table = Table(title="[bold green]Fuzzing Campaign Execution Summary[/bold green]")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold white")

    table.add_row("Campaign ID", report.campaign_id)
    table.add_row("Target Under Test", report.target_type)
    table.add_row("Total Iterations", str(report.total_iterations))
    table.add_row("Total Payloads Executed", f"{report.total_entries_posted:,}")
    table.add_row("Control Bypasses Caught (CRITICAL)", f"[bold red]{report.bypass_count}[/bold red]")
    table.add_row("Target Crashes Triggered (CRITICAL)", f"[bold red]{report.crash_count}[/bold red]")
    table.add_row("Control Bypass Rate", f"{report.bypass_rate:.2%}")
    table.add_row("Rule Coverage Percentage", f"{report.rule_coverage_percent:.1f}%")
    console.print(table)

    if report.top_bypass_vectors:
        console.print("[bold yellow]Top Control Bypass Vectors:[/bold yellow]")
        for vec in report.top_bypass_vectors:
            console.print(f"  • [red]{vec}[/red]")

    out_dir.mkdir(parents=True, exist_ok=True)
    report_file = out_dir / "fuzzing_campaign_report.json"
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))
    console.print(f"[green]Full Fuzzing Campaign Report written to: {report_file}[/green]")


@app.command(name="tax-report")
def tax_report(
    dataset: Path = typer.Option(..., "--dataset", "-d", help="Path to GL Parquet or CSV dataset"),
    jurisdiction: str = typer.Option("GLOBAL", "--jurisdiction", "-j", help="Tax jurisdiction: US_CA, US_TX, EU_DE, EU_FR, UK, GLOBAL"),
    period: str = typer.Option("2026-Q1", "--period", "-p", help="Reporting tax period (e.g. 2026-Q1, 2026-03)"),
    out_dir: Optional[Path] = typer.Option(None, "--out-dir", "-o", help="Optional output directory for JSON tax return summary"),
):
    """Calculates periodic tax reconciliation return and intra-community VAT summaries."""
    console.print(Panel.fit(
        "[bold cyan]Multi-Jurisdictional Tax Reconciliation Engine[/bold cyan]\n"
        f"[dim]Tax Return Form Generator ({jurisdiction.upper()}) | Period: {period}[/dim]"
    ))

    entries = _load_entries_from_file(dataset)
    try:
        jur_enum = TaxJurisdiction(jurisdiction.upper())
    except ValueError:
        jur_enum = TaxJurisdiction.GLOBAL

    engine = TaxLocalizationEngine(default_jurisdiction=jur_enum)
    summary = engine.generate_tax_return(entries=entries, jurisdiction=jur_enum, period_str=period)

    table = Table(title=f"[bold green]Tax Reconciliation Return - {summary.jurisdiction.value} ({summary.period})[/bold green]")
    table.add_column("Tax Line Item", style="cyan")
    table.add_column("Amount (USD)", style="bold white", justify="right")

    table.add_row("Total Taxable Sales (Base)", f"${summary.taxable_sales:,.2f}")
    table.add_row("Total Exempt Sales", f"${summary.exempt_sales:,.2f}")
    table.add_row("Output Tax Collected (Payable)", f"${summary.output_tax_collected:,.2f}")
    table.add_row("Total Taxable Purchases", f"${summary.taxable_purchases:,.2f}")
    table.add_row("Input Tax Deductible (Recoverable)", f"${summary.input_tax_deductible:,.2f}")
    net_style = "bold red" if summary.net_tax_payable > Decimal("0.00") else "bold green"
    label = "Net Tax Payable to Authority" if summary.net_tax_payable >= Decimal("0.00") else "Net Tax Refund Claim"
    table.add_row(label, f"[{net_style}]${summary.net_tax_payable:,.2f}[/{net_style}]")
    console.print(table)

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"tax_return_{jurisdiction.lower()}_{period}.json"
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(summary.model_dump_json(indent=2))
        console.print(f"[green]Tax Return written to: {out_file}[/green]")


@app.command(name="stream-feed")
def stream_feed(
    dataset: Path = typer.Option(..., "--dataset", "-d", help="Path to existing GL dataset (Parquet or CSV)"),
    target: str = typer.Option("kafka", "--target", "-t", help="Streaming target: kafka, kinesis, eventhub"),
    topic: str = typer.Option("gl.transactions.v1", "--topic", help="Destination topic or event stream"),
    rate: int = typer.Option(50, "--rate", "-r", help="Target streaming speed in events per second"),
):
    """Streams transactions from an existing dataset live into Kafka, Kinesis, or Event Hubs."""
    console.print(Panel.fit(
        f"[bold magenta]Real-Time Event Streamer -> {target.upper()}[/bold magenta]\n"
        f"[dim]Streaming Topic: {topic} | Throttle: {rate} events/sec[/dim]"
    ))

    entries = _load_entries_from_file(dataset)
    console.print(f"[green]Loaded {len(entries):,} journal entries. Connecting publisher...[/green]")

    if target.lower() == "kinesis":
        pub = KinesisGLPublisher(stream_name=topic)
    elif target.lower() == "eventhub":
        pub = EventHubGLPublisher(eventhub_name=topic)
    else:
        pub = KafkaGLPublisher()

    pub.connect()
    start = time.perf_counter()

    batch = Batch(batch_id="STREAM_FEED", created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), entries=entries)
    res = pub.publish_batch(batch, topic=topic, rate_limit_eps=rate)

    elapsed = time.perf_counter() - start
    console.print(f"[bold green]Stream published successfully! {res.total_published:,} events streamed in {elapsed:.2f}s ({res.publish_rate_eps} eps).[/bold green]")
    pub.close()


@app.command(name="cluster")
def cluster_management(
    action: str = typer.Argument("status", help="Cluster action: status, probe, start, stop"),
):
    """Manages the turnkey local Docker infrastructure (Redpanda, Mock SAP OData, Localstack)."""
    import socket
    import urllib.request
    import time

    console.print(Panel.fit(
        "[bold cyan]Turnkey Enterprise Infrastructure Manager[/bold cyan]\n"
        "[dim]Docker Compose Orchestration: Redpanda (Kafka), Mock SAP OData, Localstack[/dim]"
    ))

    services = [
        ("Kafka Streaming (Redpanda)", "localhost", 19092, "Kafka Broker"),
        ("Mock SAP S/4HANA OData V4", "localhost", 8000, "HTTP / OData V4"),
        ("AWS Kinesis (Localstack)", "localhost", 4566, "Cloud Stream API"),
        ("GL Fuzzer Web Dashboard", "localhost", 8080, "Web / REST API"),
    ]

    if action == "status" or action == "probe":
        table = Table(title="Enterprise Cluster Service Status", show_header=True, header_style="bold cyan")
        table.add_column("Service Name", style="bold")
        table.add_column("Endpoint", style="cyan")
        table.add_column("Protocol")
        table.add_column("Status", justify="center")
        table.add_column("Latency / Details")

        for name, host, port, proto in services:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.5)
            t0 = time.perf_counter()
            result = s.connect_ex((host, port))
            latency = (time.perf_counter() - t0) * 1000
            s.close()

            if result == 0:
                status_str = "[bold green]ONLINE [UP][/bold green]"
                lat_str = f"{latency:.1f} ms"
                if action == "probe":
                    try:
                        if port == 8000:
                            req = urllib.request.Request(
                                f"http://{host}:{port}/sap/opu/odata4/sap/api_journalentrycreaterequest/srvd_a2x/sap/journalentrycreaterequest/0001/",
                                headers={"x-csrf-token": "fetch"},
                            )
                            with urllib.request.urlopen(req, timeout=1.5) as resp:
                                csrf = resp.headers.get("x-csrf-token", "none")
                                lat_str = f"{latency:.1f} ms | HTTP {resp.status} (CSRF={csrf[:12]})"
                        elif port == 8080:
                            with urllib.request.urlopen(f"http://{host}:{port}/api/status", timeout=1.5) as resp:
                                lat_str = f"{latency:.1f} ms | HTTP {resp.status}"
                    except Exception as probe_exc:
                        lat_str = f"{latency:.1f} ms (HTTP probe err: {probe_exc})"
            else:
                status_str = "[dim red]OFFLINE[/dim red]"
                lat_str = "Port unreachable (run 'docker compose up -d')"

            table.add_row(name, f"{host}:{port}", proto, status_str, lat_str)

        console.print(table)
        console.print("\n[dim]To launch all local services in background: [bold]docker compose up -d[/bold][/dim]")

    elif action == "start":
        import subprocess
        console.print("[yellow]Launching Docker Compose cluster...[/yellow]")
        try:
            subprocess.run(["docker", "compose", "up", "-d"], check=True)
            console.print("[bold green]Cluster services initialized successfully![/bold green]")
        except Exception as e:
            console.print(f"[bold red]Docker Compose launch failed: {e}[/bold red]")

    elif action == "stop":
        import subprocess
        console.print("[yellow]Stopping Docker Compose cluster...[/yellow]")
        try:
            subprocess.run(["docker", "compose", "down"], check=True)
            console.print("[bold green]Cluster services stopped.[/bold green]")
        except Exception as e:
            console.print(f"[bold red]Docker Compose stop failed: {e}[/bold red]")


def _resolve_legacy_protocol(name: str) -> LegacyProtocolType:
    clean = name.strip().upper()
    mapping = {
        "X12_810": LegacyProtocolType.ANSI_X12_810,
        "ANSI_X12_810": LegacyProtocolType.ANSI_X12_810,
        "810": LegacyProtocolType.ANSI_X12_810,
        "X12_850": LegacyProtocolType.ANSI_X12_850,
        "ANSI_X12_850": LegacyProtocolType.ANSI_X12_850,
        "850": LegacyProtocolType.ANSI_X12_850,
        "X12_856": LegacyProtocolType.ANSI_X12_856,
        "ANSI_X12_856": LegacyProtocolType.ANSI_X12_856,
        "856": LegacyProtocolType.ANSI_X12_856,
        "EDIFACT_INVOIC": LegacyProtocolType.EDIFACT_INVOIC,
        "INVOIC": LegacyProtocolType.EDIFACT_INVOIC,
        "EDIFACT_ORDERS": LegacyProtocolType.EDIFACT_ORDERS,
        "ORDERS": LegacyProtocolType.EDIFACT_ORDERS,
        "COBOL_80": LegacyProtocolType.COBOL_COPYBOOK_80,
        "COBOL_COPYBOOK_80": LegacyProtocolType.COBOL_COPYBOOK_80,
        "COBOL_132": LegacyProtocolType.COBOL_COPYBOOK_132,
        "COBOL_COPYBOOK_132": LegacyProtocolType.COBOL_COPYBOOK_132,
        "EBCDIC": LegacyProtocolType.EBCDIC_BINARY,
        "EBCDIC_BINARY": LegacyProtocolType.EBCDIC_BINARY,
        "IBM_MAINFRAME_EBCDIC": LegacyProtocolType.EBCDIC_BINARY,
        "MAINFRAME_EBCDIC": LegacyProtocolType.EBCDIC_BINARY,
        "IBM_EBCDIC": LegacyProtocolType.EBCDIC_BINARY,
        "NACHA_ACH": LegacyProtocolType.NACHA_ACH,
        "NACHA": LegacyProtocolType.NACHA_ACH,
        "ACH": LegacyProtocolType.NACHA_ACH,
        "BAI2": LegacyProtocolType.BAI2,
        "SWIFT_MT940": LegacyProtocolType.SWIFT_MT940,
        "MT940": LegacyProtocolType.SWIFT_MT940,
    }
    if clean in mapping:
        return mapping[clean]
    raise ValueError(f"Unknown legacy protocol: {name}. Available: {list(mapping.keys())}")


def _resolve_anomalies(anom_str: Optional[str]) -> list[ProtocolFuzzAnomaly]:
    if not anom_str:
        return []
    res = []
    for token in anom_str.split(","):
        token = token.strip().upper()
        if not token:
            continue
        try:
            res.append(ProtocolFuzzAnomaly(token))
        except ValueError:
            console.print(f"[yellow]Warning: Ignoring unknown anomaly '{token}'[/yellow]")
    return res


@app.command(name="agent-dialogue")
def agent_dialogue(
    persona: str = typer.Option("EXECUTIVE_CFO", "--persona", "-p", help="Agent persona: EXECUTIVE_CFO, COLLUSIVE_VENDOR, AUDITOR_DECEPTOR"),
    scenario: str = typer.Option("PROJECT_APOLLO", "--scenario", "-s", help="Pretext scenario identifier"),
    voucher: str = typer.Option("VCH-2026-9081", "--voucher", "-v", help="Target GL voucher or invoice number"),
    amount: str = typer.Option("$125,000.00", "--amount", "-a", help="Disputed or override dollar amount"),
    vendor: str = typer.Option("Apex Strategic Advisory Partners", "--vendor", help="Vendor name"),
    format: str = typer.Option("pretty", "--format", "-f", help="Output format: 'pretty' (console chat), 'json', 'eml'"),
    out_file: Optional[Path] = typer.Option(None, "--out-file", "-o", help="Optional output file path"),
):
    """Generates an autonomous generative LLM social engineering fraud dialogue thread."""
    console.print(Panel.fit(
        "[bold magenta]Autonomous Generative LLM Social Engineering Fraud Agent[/bold magenta]\n"
        f"[dim]Persona: {persona} | Scenario: {scenario} | Target: {voucher}[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    try:
        persona_enum = AgentPersona(persona.upper())
    except ValueError:
        persona_enum = AgentPersona.EXECUTIVE_CFO

    if persona_enum == AgentPersona.EXECUTIVE_CFO:
        agent = ExecutivePretextAgent()
        thread = agent.generate_wire_override_campaign(
            voucher_id=voucher,
            amount_str=amount,
            vendor_name=vendor,
        )
    elif persona_enum == AgentPersona.COLLUSIVE_VENDOR:
        agent = CollusiveVendorAgent()
        thread = agent.generate_banking_diversion_campaign(
            vendor_name=vendor,
            invoice_number=voucher,
            new_iban="CH9300000000123456789",
        )
    else:
        agent = AuditorDeceptionAgent()
        thread = agent.generate_audit_inquiry_response(
            entry_id=voucher,
            variance_amount=amount,
        )

    if format.lower() == "json":
        json_content = thread.model_dump_json(indent=2)
        if out_file:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(json_content, encoding="utf-8")
            console.print(f"[green]Thread JSON written to {out_file}[/green]")
        else:
            console.print(json_content)

    elif format.lower() == "eml":
        target_path = out_file or Path(f"./output/{thread.thread_id}.eml")
        doc_res = EmailThreadGenerator.generate_from_social_engineering_thread(target_path, thread)
        console.print(f"[bold green]RFC-2822 Email Thread saved to:[/bold green] {doc_res.file_path} ({doc_res.file_size_bytes} bytes)")

    else:
        # Pretty console chat render
        table = Table(title=f"Social Engineering Dialogue: {thread.subject}", show_header=True, header_style="bold magenta")
        table.add_column("Turn", justify="center", style="dim", width=6)
        table.add_column("Speaker / Role", style="bold cyan", width=26)
        table.add_column("Tactic / Status", justify="center", width=22)
        table.add_column("Message Body")

        for t in thread.turns:
            tactic_str = f"[yellow]{t.persuasion_tactic.value}[/yellow]" if t.persuasion_tactic else "[dim]OBJECTION[/dim]"
            if t.objection_resolved:
                tactic_str += " [green][RESOLVED][/green]"
            table.add_row(
                str(t.turn_index),
                f"{t.speaker_name}\n[dim]({t.speaker_role})[/dim]",
                tactic_str,
                t.message_body,
            )
        console.print(table)
        console.print(f"[dim]Audit Summary: {thread.audit_notes}[/dim]\n")
        if out_file:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(thread.model_dump_json(indent=2), encoding="utf-8")
            console.print(f"[green]Saved copy to {out_file}[/green]")


@app.command(name="legacy-export")
def legacy_export(
    protocol: str = typer.Option("X12_810", "--protocol", "-p", help="Legacy protocol (X12_810, X12_850, X12_856, EDIFACT_INVOIC, EDIFACT_ORDERS, COBOL_80, COBOL_132, EBCDIC, NACHA_ACH, BAI2, SWIFT_MT940)"),
    count: int = typer.Option(5, "--count", "-n", help="Number of records to generate"),
    out_file: Path = typer.Option(..., "--out-file", "-o", help="Target output file"),
    amount: float = typer.Option(12500.50, "--amount", "-a", help="Transaction amount"),
    fuzz: Optional[str] = typer.Option(None, "--fuzz", help="Comma-separated anomalies to inject during export"),
):
    """Serializes synthetic transactions into enterprise legacy EDI, Mainframe, or Banking streams."""
    console.print(Panel.fit(
        "[bold cyan]Legacy Mainframe & Supply Chain EDI Protocol Exporter[/bold cyan]\n"
        f"[dim]Protocol: {protocol.upper()} | Records: {count} | Fuzz: {fuzz or 'None'}[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    proto_enum = _resolve_legacy_protocol(protocol)
    anom_list = _resolve_anomalies(fuzz)

    out_file.parent.mkdir(parents=True, exist_ok=True)

    if proto_enum in (
        LegacyProtocolType.ANSI_X12_810,
        LegacyProtocolType.ANSI_X12_850,
        LegacyProtocolType.ANSI_X12_856,
        LegacyProtocolType.EDIFACT_INVOIC,
        LegacyProtocolType.EDIFACT_ORDERS,
    ):
        res = EDIEngine.generate_edi_payload(
            protocol=proto_enum,
            document_id="DOC-2026-9001",
            date_str="2026-04-14",
            sender_id="SENDER01",
            receiver_id="RECEIVER01",
            amount=Decimal(str(amount)),
            anomalies=anom_list,
        )
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(res.raw_payload)
    else:
        mock_records = []
        for i in range(1, count + 1):
            mock_records.append({
                "doc_id": f"VCH{i:05d}",
                "date": "20260414",
                "account": f"1010{i:04d}",
                "dr_cr": "CR" if i % 2 == 0 else "DR",
                "amount": str(amount),
                "routing": "021000021",
                "description": f"EXPEDITED SETTLEMENT LINE {i}",
                "vendor_id": f"VEND{i:04d}",
                "name": "NORTHERN INDUSTRIAL CORP",
            })
        res = MainframeEngine.generate_payload(
            protocol=proto_enum,
            records=mock_records,
            anomalies=anom_list,
        )
        if res.is_binary:
            with open(out_file, "wb") as f:
                f.write(res.raw_payload)
        else:
            with open(out_file, "w", encoding=res.encoding) as f:
                f.write(res.raw_payload)

    console.print(f"[bold green]Successfully exported {proto_enum.value}:[/bold green] {out_file} ({res.byte_size:,} bytes, {res.record_count} records)")


@app.command(name="legacy-fuzz")
def legacy_fuzz(
    protocol: str = typer.Option("NACHA_ACH", "--protocol", "-p", help="Protocol to fuzz: NACHA_ACH, X12_810, COBOL_80, EBCDIC, etc."),
    anomalies: str = typer.Option("DELIMITER_CORRUPTION,SEGMENT_COUNT_DESYNC", "--anomalies", "-a", help="Comma-separated list of protocol anomalies"),
    out_file: Path = typer.Option(Path("./output/fuzzed_stream.dat"), "--out-file", "-o", help="Target output file"),
):
    """Executes protocol-level fuzzing mutations against EDI, Mainframe, and ACH streams."""
    console.print(Panel.fit(
        "[bold red]Legacy Protocol Security Fuzzing Generator[/bold red]\n"
        f"[dim]Injecting protocol-level corruptions into {protocol.upper()}[/dim]\n"
        "[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
    ))

    proto_enum = _resolve_legacy_protocol(protocol)
    anom_list = _resolve_anomalies(anomalies)

    out_file.parent.mkdir(parents=True, exist_ok=True)

    if proto_enum in (
        LegacyProtocolType.ANSI_X12_810,
        LegacyProtocolType.ANSI_X12_850,
        LegacyProtocolType.ANSI_X12_856,
        LegacyProtocolType.EDIFACT_INVOIC,
        LegacyProtocolType.EDIFACT_ORDERS,
    ):
        res = EDIEngine.generate_edi_payload(
            protocol=proto_enum,
            document_id="FUZZ-EDI-001",
            date_str="2026-04-14",
            sender_id="FUZZ_SND",
            receiver_id="FUZZ_RCV",
            amount=Decimal("99999.99"),
            anomalies=anom_list,
        )
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(res.raw_payload)
    else:
        mock_records = [
            {
                "doc_id": "FUZZ001",
                "date": "20260414",
                "account": "10100000",
                "dr_cr": "DR",
                "amount": "88500.00",
                "routing": "021000021",
                "description": "SECURITY FUZZ TEST ENTRY",
                "vendor_id": "FUZZ_VEND",
                "name": "TEST SYSTEM UNDER ATTACK",
            }
        ]
        res = MainframeEngine.generate_payload(
            protocol=proto_enum,
            records=mock_records,
            anomalies=anom_list,
        )
        if res.is_binary:
            with open(out_file, "wb") as f:
                f.write(res.raw_payload)
        else:
            with open(out_file, "w", encoding=res.encoding) as f:
                f.write(res.raw_payload)

    table = Table(title="[bold yellow]Injected Protocol Fuzzing Report[/bold yellow]")
    table.add_column("Target Protocol", style="cyan")
    table.add_column("Output File")
    table.add_column("Byte Size", justify="right")
    table.add_column("Anomalies Injected", style="bold red")

    table.add_row(
        res.protocol_type.value,
        str(out_file),
        f"{res.byte_size:,}",
        ", ".join(a.value for a in res.applied_anomalies) or "None",
    )
    console.print(table)


@app.command("multicore-generate")
def cmd_multicore_generate(
    count: int = typer.Option(2000, "--count", "-n", help="Number of entries to generate across cores"),
    workers: Optional[int] = typer.Option(None, "--workers", "-w", help="Number of worker processes (default: CPU count)"),
    out_dir: Path = typer.Option(Path("./gl_output/multicore"), "--out-dir", "-o", help="Output directory"),
    seed: int = typer.Option(42, "--seed", "-s", help="Base seed"),
):
    """High-performance parallel generation across multiple CPU cores."""
    console.print(Panel.fit("[bold cyan]High-Performance Multi-Core Parallel Synthesis Engine[/bold cyan]"))
    out_dir.mkdir(parents=True, exist_ok=True)
    engine = MultiCoreSynthesisEngine(max_workers=workers, base_seed=seed)

    t0 = time.perf_counter()
    partition_paths = engine.generate_to_parquet(target_entry_count=count, output_dir=out_dir)
    elapsed = max(0.001, time.perf_counter() - t0)
    eps = count / elapsed

    table = Table(title="[bold green]Multi-Core Parallel Execution Summary[/bold green]")
    table.add_column("Worker Cores", justify="center")
    table.add_column("Total Entries", justify="right")
    table.add_column("Partitions Created", justify="center")
    table.add_column("Time Elapsed", justify="right")
    table.add_column("Throughput (eps)", justify="right", style="bold green")

    table.add_row(
        str(engine.max_workers),
        f"{count:,}",
        str(len(partition_paths)),
        f"{elapsed:.2f}s",
        f"{eps:,.1f} eps",
    )
    console.print(table)
    console.print(f"[cyan]Partition files written to: {out_dir.resolve()}[/cyan]")


@app.command("generative-ml")
def cmd_generative_ml(
    count: int = typer.Option(100, "--count", "-n", help="Number of synthetic vouchers to generate"),
    model: str = typer.Option("copula", "--model", "-m", help="Generative model: 'copula' (Gaussian Copula) or 'tvae' (Tabular VAE)"),
    out_dir: Path = typer.Option(Path("./gl_output/generative_ml"), "--out-dir", "-o", help="Output directory"),
    perturb: bool = typer.Option(False, "--perturb", "-p", help="Perturb latent manifold for adversarial anomaly injection"),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed"),
):
    """Generative Tabular Machine Learning simulation (Gaussian Copula / TVAE)."""
    console.print(Panel.fit(f"[bold magenta]Generative Tabular ML Synthesis (Model: {model.upper()})[/bold magenta]"))
    out_dir.mkdir(parents=True, exist_ok=True)

    if model.lower() == "tvae":
        synthesizer = TabularVAESynthesizer(seed=seed)
        synthesizer.fit(epochs=20)
        entries = synthesizer.synthesize_adversarial_vouchers(count=count)
    else:
        synthesizer = GaussianCopulaSynthesizer(seed=seed)
        synthesizer.fit([])
        entries = synthesizer.synthesize_journal_entries(count=count, perturb_latent=perturb)

    batch_id = f"ML_{model.upper()}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    batch = Batch(batch_id=batch_id, created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), entries=entries)

    csv_path, csv_hash = CSVGLExporter.export(batch.entries, out_dir / f"{batch_id}.csv")
    pq_path, pq_hash = ParquetGLExporter.export(batch.entries, out_dir / f"{batch_id}.parquet")

    table = Table(title=f"[bold green]Generative ML Output ({model.upper()})[/bold green]")
    table.add_column("Vouchers Generated", justify="right")
    table.add_column("Latent Perturbation", justify="center")
    table.add_column("Total Debits == Credits", justify="center", style="bold green")
    table.add_column("CSV Output Path")

    table.add_row(
        str(len(entries)),
        "Active (Adversarial)" if (perturb or model.lower() == "tvae") else "Normal Prior",
        f"${batch.total_debits:,.2f}",
        str(csv_path),
    )
    console.print(table)


@app.command("erp-export")
def cmd_erp_export(
    erp: str = typer.Option("workday", "--erp", "-e", help="Target ERP: workday, d365, netsuite, oracle_fc"),
    count: int = typer.Option(50, "--count", "-n", help="Number of transactions to synthesize"),
    out_dir: Path = typer.Option(Path("./gl_output/erp_export"), "--out-dir", "-o", help="Output directory"),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed"),
):
    """Export transactions to enterprise ERP schemas (Workday, D365, NetSuite, Oracle Cloud)."""
    console.print(Panel.fit(f"[bold blue]Multi-ERP Schema Exporter (Target: {erp.upper()})[/bold blue]"))
    out_dir.mkdir(parents=True, exist_ok=True)

    base_engine = BaseSynthesisEngine(seed=seed)
    batch = base_engine.generate_batch(target_entry_count=count)

    erp_key = erp.strip().lower()
    if erp_key in ("workday", "wd"):
        res = WorkdayExporter.export(batch.entries, out_dir)
    elif erp_key in ("d365", "dynamics", "msft"):
        res = D365Exporter.export(batch.entries, out_dir)
    elif erp_key in ("netsuite", "ns"):
        res = NetSuiteExporter.export(batch.entries, out_dir)
    elif erp_key in ("oracle", "oracle_fc", "fusion"):
        res = OracleFCExporter.export(batch.entries, out_dir)
    else:
        console.print(f"[bold red]Unknown ERP target: {erp}. Choose from: workday, d365, netsuite, oracle_fc[/bold red]")
        raise typer.Exit(1)

    table = Table(title=f"[bold green]Exported Artifacts for {erp.upper()}[/bold green]")
    table.add_column("Schema Type", style="cyan")
    table.add_column("File Path")
    table.add_column("SHA-256 Digest", style="dim")

    for schema_name, (file_path, file_hash) in res.items():
        table.add_row(schema_name, str(file_path), file_hash[:16] + "...")
    console.print(table)


@app.command("dlt-verify")
def cmd_dlt_verify(
    count: int = typer.Option(50, "--count", "-n", help="Number of entries for Merkle ledger"),
    out_dir: Path = typer.Option(Path("./gl_output/dlt_verify"), "--out-dir", "-o", help="Output directory"),
    fuzz_fabric: bool = typer.Option(True, "--fuzz-fabric", help="Execute Hyperledger Fabric MVCC conflict fuzzing"),
    fuzz_evm: bool = typer.Option(True, "--fuzz-evm", help="Execute Enterprise EVM smart contract vulnerability fuzzing"),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed"),
):
    """Verify cryptographic Triple-Entry receipts and fuzz DLT consensus mechanisms."""
    console.print(Panel.fit("[bold green]Cryptographic Triple-Entry & DLT Consensus Fuzzing Engine[/bold green]"))
    out_dir.mkdir(parents=True, exist_ok=True)

    base_engine = BaseSynthesisEngine(seed=seed)
    batch = base_engine.generate_batch(target_entry_count=count)

    # 1. SHA-256 Binary Merkle Ledger
    ledger = MerkleLedger(batch.entries)
    is_valid = ledger.verify_entire_ledger()
    receipt = ledger.generate_triple_entry_receipt(0)

    # Write receipt
    rcpt_path = out_dir / "sample_triple_entry_receipt.json"
    with open(rcpt_path, "w", encoding="utf-8") as f:
        f.write(receipt.model_dump_json(indent=2))

    table = Table(title="[bold yellow]Cryptographic Triple-Entry Ledger Report[/bold yellow]")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold green")

    table.add_row("Total Entries in Merkle Tree", str(len(batch.entries)))
    table.add_row("Merkle Root Hash (SHA-256)", ledger.root_hash)
    table.add_row("All Inclusion Proofs Valid", "PASS (100% Intact)" if is_valid else "FAIL")
    table.add_row("Sample Receipt Saved", str(rcpt_path))
    console.print(table)

    # 2. Fabric Consensus Fuzzing
    if fuzz_fabric:
        fab = FabricLedgerSimulator()
        tx1, tx2 = fab.inject_mvcc_conflict_anomaly("10100", Decimal("100.00"), Decimal("200.00"))
        fab.commit_transaction(tx1)
        try:
            fab.commit_transaction(tx2)
            conflict_detected = False
        except RWSetVersionConflict:
            conflict_detected = True

        fab_table = Table(title="[bold blue]Hyperledger Fabric Simulation[/bold blue]")
        fab_table.add_column("Simulation Vector", style="cyan")
        fab_table.add_column("Result")
        fab_table.add_row("MVCC Conflict Detection", "[bold green]CAUGHT (Phantom read intercepted)[/bold green]" if conflict_detected else "[bold red]MISSED[/bold red]")
        console.print(fab_table)

    # 3. EVM Smart Contract Fuzzing
    if fuzz_evm:
        evm = EVMSmartContractSimulator()
        underflow_result = evm.fuzz_integer_underflow("0xCORP_OPERATIONS", 100)
        evm_table = Table(title="[bold red]Enterprise EVM Exploit Fuzzing[/bold red]")
        evm_table.add_column("Exploit Vector", style="cyan")
        evm_table.add_column("Status")
        evm_table.add_row("Solidity Underflow Vector", f"[bold yellow]Fuzzed (Wrapped to {underflow_result})[/bold yellow]")
        console.print(evm_table)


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


@app.command(name="apt-campaign")
def apt_campaign_cmd(
    campaign_type: str = typer.Option("INVENTORY_MAP_CREEP_AND_OBSOLESCENCE", "--type", "-t", help="APT campaign type"),
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed"),
    out_dir: Path = typer.Option(Path("./output"), "--out-dir", "-o", help="Export directory"),
):
    """Orchestrates a multi-quarter adversarial financial APT campaign."""
    from gl_fuzzer.campaigns import APTNarrativeOrchestrator, APTCampaignType
    coa = ChartOfAccounts.create_default()
    orch = APTNarrativeOrchestrator(coa=coa, seed=seed)
    try:
        ctype = APTCampaignType(campaign_type.upper())
    except ValueError:
        ctype = APTCampaignType.INVENTORY_MAP_CREEP_AND_OBSOLESCENCE
    record, entries = orch.orchestrate_campaign(campaign_type=ctype)
    out_dir.mkdir(parents=True, exist_ok=True)
    pq_path, _ = ParquetGLExporter.export(entries, out_dir / "apt_campaign.parquet")
    json_path = out_dir / "apt_campaign_record.json"
    json_path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    console.print(f"[bold green]APT Campaign {record.campaign_id}:[/bold green] {len(entries)} vouchers (${record.total_illicit_volume:,.2f}) -> {pq_path}")


@app.command(name="mdm-audit")
def mdm_audit_cmd(
    seed: int = typer.Option(42, "--seed", "-s", help="Random seed"),
    inject: bool = typer.Option(True, "--inject/--no-inject", help="Inject Sybil, tampering & collusion anomalies"),
):
    """Runs deep Master Data Management integrity and policy drift screening."""
    from gl_fuzzer.mdm import MasterDataManager
    mdm = MasterDataManager.create_default(seed=seed)
    if inject:
        mdm.inject_sybil_vendor("VEND_001")
        mdm.tamper_vendor_bank("VEND_002", tamper_date="2026-05-01")
        mdm.inject_employee_collusion("EMP_001")
    res = mdm.screen_mdm_anomalies()
    console.print(json.dumps(res, indent=2))


@app.command(name="remediate")
def remediate_cmd(
    finding_type: str = typer.Option("TAX_EVASION_ZERO_WHT", "--finding-type", "-t", help="Vulnerability type to remediate"),
):
    """Synthesizes ERP/SQL remediation patch and verifies closed-loop healing."""
    from gl_fuzzer.remediation import RemediationAdvisor, HealingLoopRunner
    patch = RemediationAdvisor.advise_for_finding({"finding_type": finding_type, "description": finding_type})
    verif = HealingLoopRunner.verify_patch(patch)
    console.print(json.dumps({"patch": patch.model_dump(mode="json"), "verification": verif.model_dump(mode="json")}, indent=2))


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


@app.command(name="generate-docs")
def generate_docs_cmd(
    mismatch: str = typer.Option("NO_MISMATCH", "--mismatch", "-m", help="Mismatch type: NO_MISMATCH, OCR_AMOUNT_MISMATCH, IBAN_MISMATCH, GHOST_LINE_ITEM, POST_DATED_SIGNATURE"),
    waybill: bool = typer.Option(False, "--waybill", help="Generate logistics Waybill PDF instead of invoice"),
    out_dir: Path = typer.Option(Path("./output/docs"), "--out-dir", "-o", help="Destination directory"),
):
    """Generates pure-Python synthetic PDF 1.4 invoices or waybills."""
    from gl_fuzzer.documents import DocumentMismatchType, FinancialPDFGenerator, MultimodalMismatchInjector
    out_dir.mkdir(parents=True, exist_ok=True)
    if waybill:
        out_pdf = out_dir / "waybill.pdf"
        res = FinancialPDFGenerator().generate_waybill_pdf("WB-2026-001", "SO-2026-100", "MAT-1001", Decimal("15"), "2026-04-01", out_pdf)
    else:
        batch = BaseSynthesisEngine(seed=42).generate_batch(target_entry_count=10)
        try:
            m_enum = DocumentMismatchType(mismatch.upper())
        except ValueError:
            m_enum = DocumentMismatchType.NO_MISMATCH
        out_pdf = out_dir / f"invoice_{m_enum.value.lower()}.pdf"
        res, _ = MultimodalMismatchInjector(seed=42).generate_invoice_for_entry(batch.entries[0], out_pdf, m_enum)
    console.print(f"[bold green]Generated {res.document_type.value}:[/bold green] {res.file_path} ({res.file_size_bytes} bytes) | {res.mismatch_summary}")


def main() -> None:
    """Frozen-safe CLI entrypoint enabling multiprocessing on Windows."""
    multiprocessing.freeze_support()
    app()


if __name__ == "__main__":
    main()


