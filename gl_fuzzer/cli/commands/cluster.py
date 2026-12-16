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
