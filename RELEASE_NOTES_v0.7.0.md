# Synthetic General Ledger Fuzzer v0.7.0

> Standalone Zero-Prerequisite Windows Runtime · 100% Offline Modern Web Studio · Full Bug-Fix & Reliability Release

[![Trendshift](https://img.shields.io/badge/Trendshift-Repository%20%23244016-ff6b35?style=for-the-badge)](https://trendshift.io/repositories/244016)

`v0.7.0` transforms Synthetic General Ledger Fuzzer into a self-contained, zero-prerequisite application for freshly installed Windows machines while resolving correctness, schema, wiring, UI, and security bugs across the core fuzzing engine, subledgers, tax/triad calculations, exporters, Web GUI, Desktop GUI, CLI, and ERP/Kafka connectors.

---

## Release Artifacts

| Asset | Size | SHA-256 |
|---|---|---|
| `GL-Fuzzer-v0.7.0-win64-portable.zip` | `143,590,794` bytes | `FEA69B2537BBEEA8EDDFDD658C5D559987E25B4F2A71FF792505CDD1D41A5B55` |

### Fresh-Windows Quick Start
- **Portable Executable (Zero Dependencies)**: Extract `GL-Fuzzer-v0.7.0-win64-portable.zip` and run `GL-Fuzzer.exe` (opens the Desktop GUI by default, or pass `--web`, `--gui`, or CLI subcommands).
- **Source Bootstrapper (Zero Prerequisites)**: Double-click `run.bat` from the repository root. On clean Windows installs without Python or `uv`, `run.bat` skips broken Microsoft Store `WindowsApps` stubs, automatically downloads an isolated `uv` binary + Python 3.12 (with `tkinter`), installs dependencies (preferring `.runtime\` / `wheelhouse\` offline caches when present), and launches the application.

---

## What's Fixed & Changed in v0.7.0

### Fuzzing Engine & SQL Target
- **Adaptive Mutator Activation**: Assigned mutated entries inside `FuzzingCampaign.run()`, added `OPERATOR_TAG_MAP` feedback so evolutionary mutator weights update meaningfully, implemented `DUPLICATE_KEY_COLLISION`, `EXTREME_PRECISION`, `ANOMALOUS_PAIRING`, and `INTERCOMPANY_ROUND_TRIP`, balanced `BOUNDARY_DOA` cent residuals, and populated `FuzzingCampaignReport.mutator_weights`.
- **Relational SQL Schema**: Updated `journal_entries` PK and `line_items` composite FK to `(company_code, fiscal_year, document_number)`, enforced `SAP_F5_019` on empty-line entries, and registered `SQL_INTEGRITY_VIOLATION` / `SQL_OPERATIONAL_CRASH` in `CoverageOracle.TARGET_RULES`.

### Subledgers & Chart of Accounts
- **Chart of Accounts**: Added accounts `31500` (`Revaluation Surplus - PPE (OCI)`) and `52200` (`Invoice Quantity Variance`).
- **3-Way Match**: Eliminated `$0.00` `21150` clearing lines on `PHANTOM_INVOICE`, tightened `PRICE_TOLERANCE` to `Decimal("0.00")`, restored sequential `line_number` ordering, and reconciled AP cent rounding residuals.
- **Warehouse Inventory**: Implemented explicit `FIFOLayer` FIFO queues, prevented `STANDARD_COST` receipts from overwriting `moving_avg_price`, and added automatic bin stock replenishment in `BaseSynthesisEngine.generate_batch` before `post_goods_issue`.
- **Fixed Assets & Treasury**: Added per-component `depreciation_method` dispatch under `COMPONENT` depreciation, corrected OCI/ROU postings (`31500` / `17100`), enforced strict `period_date` validation, and added `period_date` parsing in Treasury anomaly mutators.
- **FX Revaluation (`FAGL_FCV`)**: Included `RE`/`RV` subledger invoices in open-item extraction and used `get_exchange_rate(foreign_currency, base_currency, date_str)` for non-USD functional currencies.

### Tax Localization & Currency Triad
- **India GST & Tax Compliance**: Added `TaxJurisdiction.IN_GST` (18% GST) and `TaxJurisdiction.from_code` aliases (`"IN"`, `"GB"`, `"US"`, etc.), summed all eligible multi-line bases, fixed `amount_group` triad computation, reconciled 3-currency rounding deltas, added `YYYY-MM` / `YYYY-Qn` / `YYYY` period filtering in `generate_tax_return`, counted `22300` Use Tax Payable in output tax, and excluded payroll (`61xxx`) and depreciation (`65xxx`) from taxable purchases.

### Exporters, Generators, Anomalies & Domain Engines
- **Parquet & Multi-Core Precision**: Unified 38-column `ParquetGLExporter.to_gl_row`, resolved unimported `DebitCredit` in `StreamingParquetExporter`, and switched `MultiCoreSynthesisEngine` Parquet output from `float64` to `pa.decimal128(18, 2)`.
- **Cycles & Streaming**: Applied `snap_to_weekday` on clamped settlement dates, expanded `ChunkedSynthesisEngine` FX sampling across all 13 `Currency` enum codes, respected custom `base_currency`, and wired `rate_limit_eps` throttling in `stream_chunks`.
- **Anomalies & APT Campaigns**: Added `strict_budget` proportional calibration in `AnomalyPipeline`, generalized `CircularRoundTrippingMutator` to $N \ge 3$ entities, and switched APT IC wash/loop legs to `12000`/`23000`.
- **MDM, Documents, Agents & Remediation**: Eliminated `VendorSybilMutator` suffix collisions, added bank-tampering and policy-drift checks in `MasterDataManager.screen_mdm_anomalies`, implemented `GHOST_LINE_ITEM`, `POST_DATED_SIGNATURE`, multi-page pagination, non-USD currency formatting, and Waybill PDFs (`FinancialPDFGenerator.generate_waybill_pdf`), added `GEMINI` REST handling in `gl_fuzzer/agents/engine.py`, and replaced invalid `CHECK (... SELECT ...)` DDL with executable SQLite triggers (`chk_inventory_clearing`) verified against `RelationalLedgerTarget`.

### Web GUI, Desktop GUI, CLI, Connectors & Docker
- **100% Offline Web Studio**: Bundled `gl_fuzzer/assets/app.css` and pure Canvas `gl_fuzzer/assets/charts.js` (no external CDNs), expanded to 7 workspaces (`/api/remediate-verify`, `/api/subledger-assets`, `/api/subledger-treasury`, `/api/multicore-benchmark`, `/api/ml-generate`, `/api/erp-export`, `/api/dlt-notarize`, `/api/documents`), fixed missing `DocumentType` (`enable_wht=True`) and `ForeignCurrencyValuationEngine` (`fagl_fcv=True`), added `--host` binding, sanitized `/api/download/` and `/static/` against path traversal, added `escapeHtml(...)` XSS escaping, and fixed Treasury covenant & Merkle proof mappings.
- **Desktop GUI (9 Tabs)**: Added `_on_remediation_error`, `IN_GST` tax dropdown support, deep line-item search, `uncovered_rules` display, corrected APT/MDM fields, `NULL_BYTE_INJECTION` toggle and `.edi` saves, surfaced startup errors, and added Tab 9 (`Subledgers, ML & DLT`).
- **CLI, Docker & Connectors**: Added `--host` on `gui`, 38-field roundtrips, full 9-check `audit-report --manifest` scoring, `fagl-fcv --out-dir`, `--stream-rate` throttling, live HTTP/CSRF probing, Python Docker healthchecks, `SAP_ODATA_HOST`/`SAP_ODATA_PORT` OData gateway support, `KAFKA_BOOTSTRAP_SERVERS` Kafka publishing, and new CLI commands (`apt-campaign`, `mdm-audit`, `remediate`, `subledger-assets`, `subledger-treasury`, `generate-docs`).

---

## Verification
- Verified with `run.bat test` (`310` automated tests across the full `tests/` suite, including `tests/test_v07_regressions.py`).
- See [CHANGELOG.md](CHANGELOG.md) for the complete technical changelog and [README.md](README.md) for full documentation.
