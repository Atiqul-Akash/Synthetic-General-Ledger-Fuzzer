"""Root Typer application and shared console for GL Fuzzer CLI."""

from __future__ import annotations

import typer
from rich.console import Console

app = typer.Typer(
    help="Synthetic General Ledger Fuzzer & Calibrated Anomaly Engine | Made with <3 by Atiqul-Akash (GitHub: Atiqul-Akash)"
)
console = Console()


def main() -> None:
    app()
