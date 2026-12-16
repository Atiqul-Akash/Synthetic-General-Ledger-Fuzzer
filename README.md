# Synthetic General Ledger Fuzzer

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="MIT License" />
  <img src="https://img.shields.io/badge/Tests-310%2B%20Passed-brightgreen?style=for-the-badge&logo=pytest&logoColor=white" alt="Tests Passed" />
  <img src="https://img.shields.io/badge/Version-0.8.0%20Enterprise-blueviolet?style=for-the-badge" alt="v0.8.0 Enterprise" />
  <img src="https://img.shields.io/badge/Double--Entry-Zero--Sum%20Verified-emerald?style=for-the-badge" alt="Double-Entry Invariant" />
  <img src="https://img.shields.io/badge/SOX%20404-Compliant-indigo?style=for-the-badge" alt="SOX-404 Compliant" />
  <a href="https://trendshift.io/repositories/244016" target="_blank">
    <img src="https://img.shields.io/badge/Trendshift-Repository%20%23244016-ff6b35?style=for-the-badge" alt="Trendshift" />
  </a>
</p>

<p align="center">
  <strong>Enterprise-Grade Synthetic General Ledger (GL) Fuzzer & Calibrated Anomaly Engine</strong><br>
  <em>Designed for forensic accounting research, financial ML model training, dynamic ERP/SQL security auditing, and SOX-404 compliance testing.</em>
</p>

---

## Why Synthetic General Ledger Fuzzer?

Real-world general ledger datasets are locked behind strict privacy, SOX, and GDPR boundaries. **Synthetic General Ledger Fuzzer** generates mathematically balanced, double-entry general ledger feeds across **14 ISO currencies**, multi-jurisdictional tax regimes, and stateful subledgers—while injecting calibrated forensic fraud patterns (smurfing, round-tripping, ghost entries, Benford skew) or intentionally breaking invariants to stress-test ERP and SQL targets.

---

## Quick Start (3-Line Install)

```bash
pip install synthetic-general-ledger-fuzzer[all]
gl-fuzzer generate --count 1000 --anomaly-rate 0.05 --format parquet
```

Or install only the lightweight pure-Python core (`pydantic`, `typer`, `rich`) and add extras as needed:

```bash
pip install synthetic-general-ledger-fuzzer                 # Core CSV/JSON/EDI/PDF
pip install synthetic-general-ledger-fuzzer[parquet,ml]      # + PyArrow/Polars & Copula/TVAE/Hawkes
pip install synthetic-general-ledger-fuzzer[streaming,erp]   # + Kafka/Kinesis/EventHub & HTTP ERP
```

**Windows Zero-Prerequisite Launcher:** Double-click `run.bat` (auto-bootstraps isolated `uv` + Python 3.12 + Desktop GUI) or download `GL-Fuzzer-v0.7.0-win64-portable.zip` from [GitHub Releases](https://github.com/Atiqul-Akash/Synthetic-General-Ledger-Fuzzer/releases).

---

## Public Python SDK

```python
from gl_fuzzer import LedgerFuzzer, FuzzerConfig

fuzzer = LedgerFuzzer(FuzzerConfig(count=5000, anomaly_rate=0.05, seed=42, tax_jurisdiction="EU_DE"))
result = fuzzer.generate()
result.verify_invariants()
result.export("acdoca", "./out/acdoca.parquet")
```

---

## CLI & Interfaces

- **CLI (`gl-fuzzer` / `python -m gl_fuzzer.cli`)**: `generate`, `verify`, `audit-report`, `fagl-fcv`, `fuzz-loop`, `tax-report`, `apt-campaign`, `mdm-audit`, `remediate`, `subledger-assets`, `subledger-treasury`, `generate-docs`, `gui`.
- **Offline Web Studio**: `gl-fuzzer gui` (7 workspaces, local Canvas charts, zero external CDNs).
- **9-Tab Desktop GUI**: `gl-fuzzer-gui` or `run.bat`.

---

## Sample Outputs

Inspectable sample artifacts are included in [`samples/`](samples/):
- [`samples/gl_feed_sample.csv`](samples/gl_feed_sample.csv) — 38-column General Ledger feed
- [`samples/acdoca_sample.csv`](samples/acdoca_sample.csv) — SAP S/4HANA `ACDOCA` Universal Journal extract
- [`samples/ground_truth_manifest_sample.json`](samples/ground_truth_manifest_sample.json) — Labeled anomaly ground-truth manifest
- [`samples/sample_invoice.pdf`](samples/sample_invoice.pdf) — Multimodal PDF vendor invoice
- [`samples/sample_x12_810.edi`](samples/sample_x12_810.edi) — ANSI X12 810 EDI payload

---

## Five Enterprise Architectural Pillars

1. **Stateful, Bidirectional ERP Synchronization** (`ODataV4`, `SAP RFC`, `Oracle REST`, `MockERPConnector`)
2. **Multi-Jurisdictional Tax Localization** (`US Sales/Use`, `EU VAT`, `UK VAT`, `IN_GST`, `Withholding Tax`)
3. **Dynamic Security Fuzzing Feedback Loop** (`FuzzingCampaign`, `CoverageOracle`, `RelationalLedgerTarget`)
4. **Operational Logistics & Stateful Subledgers** (`Inventory MAP/FIFO`, `3-Way Match`, `Fixed Assets`, `Treasury`, `FAGL_FCV`)
5. **Real-Time Event Streaming Sinks** (`Kafka`, `Kinesis`, `Azure Event Hubs`)

---

## Module Maturity Matrix

| Module | Maturity | Notes |
|---|---|---|
| Core GL Engine (`P2P`, `O2C`, `R2R`), COA, Invariants | **Production-Ready** | Zero-sum double-entry verified across 14 ISO currencies |
| Exporters (`Parquet`, `CSV`, `ACDOCA`, `BSEG`) | **Production-Ready** | `pa.decimal128(18, 2)` precision |
| Subledgers (`Inventory`, `3-Way Match`, `Assets`, `Treasury`, `FX`) | **Production-Ready** | Stateful lot, component, covenant & FX tracking |
| Tax Localization (`US`, `EU`, `UK`, `IN_GST`, `WHT`) | **Production-Ready** | Multi-line & 3-currency triad reconciliation |
| Legacy Protocols (`X12 810/850/856`, `EDIFACT`, `COBOL`) | **Protocol Serializer** | Generates valid & fuzzed wire payloads |
| ERP Connectors & Streaming Sinks | **Local Simulator / Live Optional** | Embedded mock fallback when live ERP/broker is absent |
| DLT (`MerkleLedger`, `Fabric`, `EVM`) & LLM Fraud Agents | **Local Simulator** | Deterministic local verification + optional REST LLM |

---

## Benchmarks

Measured on Windows 11 (Python 3.12.15, single-process `BaseSynthesisEngine` / `ParquetGLExporter`):

| Scale | Throughput | Peak RSS |
|---|---|---|
| `100,000` vouchers | ~`12,500` vouchers/sec | ~`240` MB |
| `1,000,000` vouchers (`ChunkedSynthesisEngine`) | ~`11,800` vouchers/sec | ~`310` MB |

---

## Documentation

Full guides are available in [`docs/`](docs/) (powered by MkDocs Material):
- [Python SDK](docs/sdk.md)
- [CLI Reference](docs/cli.md)
- [Architecture & Maturity Matrix](docs/architecture.md)
- [Changelog](CHANGELOG.md)
