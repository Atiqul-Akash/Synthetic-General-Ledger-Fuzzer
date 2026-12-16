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
