# Architecture & Module Maturity Matrix

## Five Enterprise Architectural Pillars

1. **Stateful, Bidirectional ERP Synchronization** (`gl_fuzzer/connectors/`)
2. **Multi-Jurisdictional Tax Localization Engine** (`gl_fuzzer/tax/`) — US Sales/Use, EU VAT, UK VAT, India GST (`IN_GST`), Withholding Tax
3. **Dynamic Security Fuzzing Feedback Loop** (`gl_fuzzer/fuzzing/`) — Coverage-guided mutators + SQLite relational target
4. **Operational Logistics & Stateful Subledgers** (`gl_fuzzer/subledgers/`) — Inventory (MAP/FIFO/Standard), 3-Way Match, Fixed Assets, Treasury, FX Revaluation
5. **Real-Time Event Streaming Sinks** (`gl_fuzzer/streaming/`) — Kafka, Kinesis, Azure Event Hubs

## Module Maturity Matrix

| Module | Status | Notes |
|---|---|---|
| Core GL Engine (`P2P`, `O2C`, `R2R`), COA, Invariants | Production-Ready | Zero-sum double-entry verified across 13 ISO currencies |
| Exporters (`Parquet`, `CSV`, `ACDOCA`, `BSEG`) | Production-Ready | `pa.decimal128(18, 2)` precision |
| Subledgers (`Inventory`, `3-Way Match`, `Fixed Assets`, `Treasury`, `FX`) | Production-Ready | Stateful lot/component/covenant tracking |
| Tax Localization (`US`, `EU`, `UK`, `IN_GST`, `WHT`) | Production-Ready | Multi-line & 3-currency triad reconciliation |
| Legacy Protocols (`ANSI X12 810/850/856`, `EDIFACT`, `COBOL`) | Protocol Serializer | Generates valid & fuzzed wire payloads |
| ERP Connectors (`OData`, `RFC`, `Oracle`) & Streaming (`Kafka`, `Kinesis`, `EventHub`) | Local Simulator / Live Optional | Embedded mock fallback when live broker/ERP is absent |
| DLT (`MerkleLedger`, `Fabric`, `EVM`) & LLM Fraud Agents | Local Simulator | Deterministic local verification + optional Gemini/OpenAI REST |
