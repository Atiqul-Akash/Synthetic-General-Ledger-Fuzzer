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

@app.command(name="remediate")
def remediate_cmd(
    finding_type: str = typer.Option("TAX_EVASION_ZERO_WHT", "--finding-type", "-t", help="Vulnerability type to remediate"),
):
    """Synthesizes ERP/SQL remediation patch and verifies closed-loop healing."""
    from gl_fuzzer.remediation import RemediationAdvisor, HealingLoopRunner
    patch = RemediationAdvisor.advise_for_finding({"finding_type": finding_type, "description": finding_type})
    verif = HealingLoopRunner.verify_patch(patch)
    console.print(json.dumps({"patch": patch.model_dump(mode="json"), "verification": verif.model_dump(mode="json")}, indent=2))
