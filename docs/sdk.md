# Python SDK

```python
from gl_fuzzer import LedgerFuzzer, FuzzerConfig

fuzzer = LedgerFuzzer(
    FuzzerConfig(
        count=5000,
        anomaly_rate=0.05,
        seed=42,
        tax_jurisdiction="EU_DE",
    )
)
result = fuzzer.generate()
result.verify_invariants()
result.export("acdoca", "./out/acdoca.parquet")
```

## Supported Export Formats
- `"acdoca"` — SAP S/4HANA Universal Journal (`ACDOCA`) Parquet + `_manifest.json`
- `"gl"` / `"parquet"` — 38-column General Ledger Parquet
- `"csv"` — Standard CSV with SHA-256 digest
- `"json"` — Pydantic JSON batch
