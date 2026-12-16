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
