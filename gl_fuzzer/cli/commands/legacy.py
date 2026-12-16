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
