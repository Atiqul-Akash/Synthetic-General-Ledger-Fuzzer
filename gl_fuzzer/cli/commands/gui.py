"""Enterprise GL Fuzzer CLI powered by Typer and Rich."""

from __future__ import annotations

import typer

from gl_fuzzer.cli.app import app, console


@app.command()
def gui(
    mode: str = typer.Option(
        "web", "--mode", "-m", help="Interface mode: 'web' (modern browser app) or 'desktop' (native Windows window)"
    ),
    port: int = typer.Option(8080, "--port", "-p", help="Port for web GUI server (used in web mode)"),
    host: str = typer.Option(
        "127.0.0.1", "--host", help="Bind host for web GUI server (use 0.0.0.0 inside containers)"
    ),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not automatically open default web browser"),
):
    """Launches the user-friendly Graphical User Interface (Modern Web or Native Desktop)."""
    if mode.lower() == "desktop":
        console.print(
            "[bold cyan]Launching Synthetic General Ledger Fuzzer Native Desktop GUI v0.7.0...[/bold cyan]\n[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
        )
        from gl_fuzzer.desktop_gui import start_desktop_gui

        start_desktop_gui()
    else:
        console.print(
            f"[bold cyan]Launching Synthetic General Ledger Fuzzer Modern Web GUI v0.7.0 on {host}:{port}...[/bold cyan]\n[italic magenta]Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash[/italic magenta]"
        )
        from gl_fuzzer.web_gui import start_web_gui

        start_web_gui(port=port, open_browser=not no_browser, host=host)
