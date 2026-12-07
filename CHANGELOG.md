# Changelog

All notable changes to **Synthetic General Ledger Fuzzer** are documented in this file.

## [0.7.0] - 2026-12-07

### Highlights
- **Zero-Prerequisite Fresh-Windows Execution & Standalone Packaging**: Double-clicking `run.bat` on a clean Windows installation rejects broken Microsoft Store `WindowsApps` stubs, automatically downloads isolated `uv` + Python 3.12 (with `tkinter`), installs dependencies (preferring offline `.runtime\`/`wheelhouse\` when present), and supports building a standalone zero-dependency Windows executable (`dist/GL-Fuzzer/GL-Fuzzer.exe` & portable ZIP).
- **100% Offline Modern Web Studio**: Replaced external CDN `<script>` tags with locally bundled `gl_fuzzer/assets/app.css` and pure HTML5 Canvas `gl_fuzzer/assets/charts.js`, expanded Web GUI to 7 workspaces covering every `v0.6`/`v0.7` engine.
- **Full CLI, Desktop GUI (9 Tabs) & Subledger Reliability**: Closed wiring gaps across CLI, Desktop GUI, Web GUI, Docker Compose health checks, SAP OData/Kafka live fallbacks, and subledger/tax/fuzzer mathematical correctness.

---

### Bug Fixes

#### Fuzzing Engine & SQL Target
- **Adaptive Mutator Activation (`gl_fuzzer/fuzzing/adaptive_fuzzer.py`, `oracle.py`, `sql_target.py`)**: Fixed `FuzzingCampaign.run()` not assigning mutated entries (`batch.entries[idx] = self.mutator.mutate_entry(entry)`), added `OPERATOR_TAG_MAP` so evolutionary mutator weights update meaningfully, implemented `DUPLICATE_KEY_COLLISION`, `EXTREME_PRECISION`, `ANOMALOUS_PAIRING`, and `INTERCOMPANY_ROUND_TRIP` operators, balanced `BOUNDARY_DOA` cent residuals, and populated `FuzzingCampaignReport.mutator_weights`.
- **Relational SQL Schema (`gl_fuzzer/fuzzing/sql_target.py`, `oracle.py`)**: Switched `journal_entries` primary key (and `line_items` composite FK) to `(company_code, fiscal_year, document_number)` so distinct entities can reuse document numbers, added `SAP_F5_019` rejection on empty-line entries, and registered `SQL_INTEGRITY_VIOLATION` / `SQL_OPERATIONAL_CRASH` in `CoverageOracle.TARGET_RULES`.

#### Subledgers & Chart of Accounts
- **Chart of Accounts (`gl_fuzzer/models/coa.py`)**: Added missing standard accounts `31500` (`Revaluation Surplus - PPE (OCI)`) and `52200` (`Invoice Quantity Variance`).
- **3-Way Match (`gl_fuzzer/subledgers/three_way_match.py`)**: Prevented `$0.00` `21150` clearing lines on `PHANTOM_INVOICE`, tightened `PRICE_TOLERANCE` to `Decimal("0.00")`, switched to sequential line numbering (`len(lines) + 1`), and reconciled AP cent rounding residuals.
- **Warehouse Inventory (`gl_fuzzer/subledgers/inventory.py`, `gl_fuzzer/generators/base_engine.py`)**: Implemented explicit `FIFOLayer` queue tracking for `FIFO` costing, avoided overwriting `moving_avg_price` on `STANDARD_COST` receipts, and added automatic bin stock replenishment in `BaseSynthesisEngine.generate_batch` prior to `post_goods_issue` to prevent mid-batch stock depletion crashes.
- **Fixed Assets (`gl_fuzzer/subledgers/fixed_assets.py`)**: Added per-component `depreciation_method` dispatch (`STRAIGHT_LINE`, `DOUBLE_DECLINING`, `UNITS_OF_PRODUCTION`) under `COMPONENT` depreciation, corrected revaluation/retirement OCI credits to `31500` and ROU asset debits to `17100`, and added strict `period_date` parsing/validation across lifecycle & mutator methods.
- **Treasury (`gl_fuzzer/subledgers/treasury.py`)**: Parsed `period_date` into `fiscal_year` and `fiscal_period` in `CovenantSuppressionMutator`, `HedgeIneffectivenessConcealment`, and `DebtRolloverConcealment`.
- **FX Revaluation (`gl_fuzzer/subledgers/fx_revaluation.py`)**: Extended open-item extraction beyond `KR`/`DR` to include subledger invoices (`RE`/`RV`), and switched spot valuation to `get_exchange_rate(foreign_currency, base_currency, date_str)` for non-USD functional currencies.

#### Tax Localization & Currency Triad
- **India GST & Tax Compliance (`gl_fuzzer/tax/models.py`, `engine.py`)**: Added `TaxJurisdiction.IN_GST` (18% GST) and `TaxJurisdiction.from_code` alias resolution (mapping `"IN"`, `"GB"`, `"US"`, etc.), summed all eligible base lines on multi-line entries, fixed `amount_group` computation (`amount * exchange_rate_group` rather than multiplying `amount_local`), reconciled 3-currency rounding deltas, added period filtering (`YYYY-MM`, `YYYY-Qn`, `YYYY`) in `generate_tax_return`, included `22300` Use Tax Payable in output tax, and excluded payroll (`61xxx`) and depreciation (`65xxx`) from taxable purchases.

#### Exporters, Generators, Anomalies & Domain Engines
- **Parquet Schemas & Multi-Core Precision (`gl_fuzzer/exporters/parquet_exporter.py`, `streaming_parquet.py`, `generators/parallel_engine.py`)**: Extracted unified 38-column `ParquetGLExporter.to_gl_row`, resolved `NameError` on unimported `DebitCredit` and missing triad columns in `StreamingParquetExporter`, and switched `MultiCoreSynthesisEngine` Parquet partitions from `float`/`pa.float64()` to `ParquetGLExporter.GL_SCHEMA` (`pa.decimal128(18, 2)`).
- **Cycles & Streaming (`gl_fuzzer/generators/p2p_cycle.py`, `o2c_cycle.py`, `streaming_engine.py`)**: Applied `snap_to_weekday` to end-of-calendar clamped settlement dates, expanded `ChunkedSynthesisEngine` FX sampling across all 13 `Currency` enum codes, respected custom `base_currency`, and wired `rate_limit_eps` throttling in `stream_chunks`.
- **Anomalies & Campaigns (`gl_fuzzer/anomalies/base_mutator.py`, `pipeline.py`, `smurfing.py`, `ghost_entries.py`, `benford_skew.py`, `anomalous_pairings.py`, `round_tripping.py`, `campaigns/orchestrator.py`)**: Added `strict_budget` proportional calibration in `AnomalyPipeline` for small batches/low anomaly rates while preserving full multi-type diversity at standard budgets, generalized `CircularRoundTrippingMutator` to arbitrary $N \ge 3$ entity loops, and switched APT IC wash/loop legs from `13000`/`21150` to `12000`/`23000`.
- **MDM, Documents, Agents & Remediation**: Eliminated Sybil suffix collisions (`VendorSybilMutator`) and added bank-tampering + policy-drift screening (`MasterDataManager.screen_mdm_anomalies`); implemented `GHOST_LINE_ITEM`, `POST_DATED_SIGNATURE`, multi-page PDF pagination, non-USD currency formatting, and Waybill PDF generation (`FinancialPDFGenerator.generate_waybill_pdf`); added `GEMINI` REST payload/response handling and `0.7.0` User-Agent in `gl_fuzzer/agents/engine.py`; replaced invalid SQL `CHECK (... SELECT ...)` DDL with executable SQLite triggers (`chk_inventory_clearing`) verified against live `RelationalLedgerTarget` in `HealingLoopRunner.verify_patch`.

#### UI, CLI, Connectors & Docker
- **Web GUI (`gl_fuzzer/web_gui.py`)**: Fixed missing `DocumentType` import (which broke `enable_wht=True`), imported/fixed `ForeignCurrencyValuationEngine` class name and parameters in `fagl_fcv=True`, added `host` bind option, sanitized `/api/download/` and `/static/` against path traversal, wrapped dynamic HTML template insertions in `escapeHtml(...)`, and fixed `CovenantCheckResult` (`is_breached`/`breach_reasons`) and `MerkleLedger` (`entry_leaf_hash`/`root_hash`/`proof_steps`/`0xTREASURY_ESCROW`) mappings.
- **Desktop GUI (`gl_fuzzer/desktop_gui.py`)**: Added missing `_on_remediation_error`, aligned tax dropdowns to `IN_GST`, expanded Explorer search across line items (`account_code`, `vendor_id`, `customer_id`, `trading_partner`, `line_text`), added `uncovered_rules` in Tab 5, fixed APT/MDM display fields in Tab 6, added `NULL_BYTE_INJECTION` checkbox and `.edi` save extension in Tab 8, surfaced `_initial_load` errors in status bar, and added Tab 9 (`Subledgers, ML & DLT`).
- **CLI & Docker (`gl_fuzzer/cli.py`, `docker-compose.yml`, `odata_connector.py`, `kafka_publisher.py`)**: Added `--host` on `gui`, 38-field roundtrip in `_load_entries_from_file`, all 9 entry forensic checks + `--manifest` Precision/Recall/F1 scoring in `audit-report`, `--out-dir` export in `fagl-fcv`, `--stream-rate` wiring, HTTP/CSRF live probing in `cluster probe`, Python-based Docker healthcheck replacing missing `curl`, HTTP OData CSRF/POST gateway support via `SAP_ODATA_HOST`/`SAP_ODATA_PORT`, and `KAFKA_BOOTSTRAP_SERVERS` + `publish_anomaly` live routing in `KafkaGLPublisher`.

### Added
- Offline static Web Studio assets: `gl_fuzzer/assets/app.css` and `gl_fuzzer/assets/charts.js`.
- New Web API endpoints (`/api/remediate-verify`, `/api/subledger-assets`, `/api/subledger-treasury`, `/api/multicore-benchmark`, `/api/ml-generate`, `/api/erp-export`, `/api/dlt-notarize`, `/api/documents`).
- New CLI commands (`apt-campaign`, `mdm-audit`, `remediate`, `subledger-assets`, `subledger-treasury`, `generate-docs`).
- Zero-prerequisite Windows runtime bootstrapper (`bootstrap.py`, `scripts/bootstrap.ps1`), frozen path resolver (`gl_fuzzer/paths.py`), and PyInstaller / Inno Setup / offline wheelhouse packagers (`packaging/`).
- Expanded test suite to **310 passing tests**, including `tests/test_v07_regressions.py`.

---

## [0.6.0] - Baseline
- Initial enterprise v0.6 feature baseline (P2P/O2C/R2R core engine, subledgers, multi-currency, ACDOCA, APT campaigns, MDM, DLT, ML generative synthesizers, legacy EDI/mainframe, LLM fraud agents, Web & Desktop GUIs).
