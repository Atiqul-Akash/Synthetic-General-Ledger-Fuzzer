"""Independent structural & schema conformance tests for ERP and legacy protocol exporters."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from gl_fuzzer import FuzzerConfig, LedgerFuzzer
from gl_fuzzer.exporters import D365Exporter, NetSuiteExporter, WorkdayExporter
from gl_fuzzer.legacy_protocols import EDIEngine, LegacyProtocolType, MainframeEngine
from gl_fuzzer.streaming.serializers import CloudEventsSerializer


def test_workday_soap_xml_conformance(tmp_path: Path) -> None:
    batch = LedgerFuzzer(FuzzerConfig(count=5, anomaly_rate=0.0, seed=11)).generate().batch
    out_dir = tmp_path / "workday"
    WorkdayExporter.export(batch.entries, out_dir)
    xml_file = next(out_dir.glob("*.xml"))
    tree = ET.parse(xml_file)
    root = tree.getroot()
    assert "Envelope" in root.tag
    xml_text = xml_file.read_text(encoding="utf-8")
    assert "Submit_Accounting_Journal" in xml_text


def test_d365_netsuite_cloudevents_json_conformance(tmp_path: Path) -> None:
    batch = LedgerFuzzer(FuzzerConfig(count=5, anomaly_rate=0.0, seed=12)).generate().batch

    d365_dir = tmp_path / "d365"
    D365Exporter.export(batch.entries, d365_dir)
    d365_file = next(d365_dir.glob("*.json"))
    d365 = json.loads(d365_file.read_text(encoding="utf-8"))
    assert "@odata.context" in d365 or "value" in d365 or isinstance(d365, list)

    ns_dir = tmp_path / "netsuite"
    NetSuiteExporter.export(batch.entries, ns_dir)
    ns_file = next(ns_dir.glob("*.json"))
    ns = json.loads(ns_file.read_text(encoding="utf-8"))
    assert isinstance(ns, (dict, list))

    ce = json.loads(CloudEventsSerializer().serialize_entry(batch.entries[0]))
    for req in ("specversion", "id", "source", "type", "data"):
        assert req in ce
    assert ce["specversion"] == "1.0"


def test_x12_810_and_edifact_conformance() -> None:
    edi = EDIEngine()
    x12 = edi.generate_edi_payload(
        LegacyProtocolType.ANSI_X12_810,
        "INV-9001",
        "2026-03-15",
        "VEND100",
        "ACME01",
        Decimal("2500.00"),
    ).raw_payload
    segments = [s.strip() for s in x12.strip().split("~") if s.strip()]
    assert segments[0].startswith("ISA*")
    assert segments[1].startswith("GS*")
    assert segments[2].startswith("ST*810*")
    assert any(s.startswith("SE*") for s in segments)
    assert any(s.startswith("GE*") for s in segments)
    assert segments[-1].startswith("IEA*")

    edifact = edi.generate_edi_payload(
        LegacyProtocolType.EDIFACT_INVOIC,
        "INV-9002",
        "2026-03-15",
        "VEND100",
        "ACME01",
        Decimal("1250.00"),
    ).raw_payload
    assert "UNH+" in edifact and "UNT+" in edifact


def test_nacha_ach_and_bai2_and_mt940_conformance() -> None:
    mf = MainframeEngine()
    ach = mf.generate_payload(
        LegacyProtocolType.NACHA_ACH,
        [{"routing": "021000021", "account": "123456789", "amount": Decimal("5000.00"), "name": "ACME CORP"}],
    ).raw_payload
    lines = [ln for ln in ach.splitlines() if ln]
    assert len(lines) % 10 == 0  # Block-10 padding
    assert all(len(ln) == 94 for ln in lines)  # Strict 94-char NACHA record width

    bai2 = mf.generate_payload(
        LegacyProtocolType.BAI2,
        [{"routing": "021000021", "account": "123456789", "amount": Decimal("3000.00"), "name": "ACME CORP"}],
    ).raw_payload
    assert bai2.startswith("01,") and "99," in bai2

    mt940 = mf.generate_payload(
        LegacyProtocolType.SWIFT_MT940,
        [{"routing": "021000021", "account": "123456789", "amount": Decimal("4000.00"), "name": "ACME CORP"}],
    ).raw_payload
    assert ":20:" in mt940 and ":60F:" in mt940 and ":62F:" in mt940
