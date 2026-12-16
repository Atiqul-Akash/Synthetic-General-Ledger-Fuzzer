# CLI Reference

Run via `gl-fuzzer` or `python -m gl_fuzzer.cli`:

- `gl-fuzzer generate --count 1000 --anomaly-rate 0.05 --format parquet`
- `gl-fuzzer verify --input ./output/gl_feed.parquet`
- `gl-fuzzer audit-report --input ./output/gl_feed.parquet --manifest ./output/manifest.json`
- `gl-fuzzer fagl-fcv --out-dir ./output/fcv`
- `gl-fuzzer fuzz-loop --iterations 50`
- `gl-fuzzer gui` (launches Offline Web Studio)
