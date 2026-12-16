"""Desktop GUI SubledgersTabMixin."""

from __future__ import annotations

"""Enterprise General Ledger Fuzzer - Native Desktop GUI (Tkinter/ttk).

Provides a modern, zero-confusion desktop interface for synthesizing GL batches,
injecting calibrated micro-anomalies, exploring balanced double-entry vouchers,
running SOX-404 forensic audit tests, and exporting ERP-ready datasets.
"""


import json
import threading
import tkinter as tk
from tkinter import messagebox, ttk


class SubledgersTabMixin:
    def _init_frontiers_ext_tab(self):
        """Tab 9: Subledgers (FA/Treasury), Multi-Core, ML Copula/TVAE, Multi-ERP, DLT & Multimodal PDFs."""
        container = ttk.Frame(self.tab_frontiers_ext)
        container.pack(fill=tk.BOTH, expand=True)

        left = ttk.LabelFrame(container, text="Frontier Simulations & Exporters", padding=10)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8), ipadx=6)

        right = ttk.LabelFrame(container, text="Frontier Execution Output", padding=10)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.txt_frontiers_ext = tk.Text(right, font=("Consolas", 9), relief="solid", bd=1)
        self.txt_frontiers_ext.pack(fill=tk.BOTH, expand=True)
        self.txt_frontiers_ext.insert(tk.END, "Select a frontier engine on the left to execute in background.")

        def _run(label, fn):
            def _worker():
                try:
                    res = fn()
                    text = f"=== {label} ===\n" + json.dumps(res, indent=2)
                    self.root.after(
                        0,
                        lambda: (
                            self.txt_frontiers_ext.delete("1.0", tk.END),
                            self.txt_frontiers_ext.insert(tk.END, text),
                        ),
                    )
                except Exception as exc:
                    err_txt = f"Error in {label}: {exc}"
                    self.root.after(0, lambda: messagebox.showerror(label, err_txt))

            threading.Thread(target=_worker, daemon=True).start()

        ttk.Button(
            left,
            text="Fixed Assets (IAS 16/36 + Zombie)",
            command=lambda: _run("Fixed Assets", lambda: self.state.run_subledger_assets("COMPONENT", True)),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Treasury (IFRS 9 EIR & Swap)",
            command=lambda: _run("Treasury IFRS 9", lambda: self.state.run_subledger_treasury(True)),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Multi-Core Benchmark (600)",
            command=lambda: _run("Multi-Core", lambda: self.state.run_multicore_benchmark(600)),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="ML Gaussian Copula Sample",
            command=lambda: _run("Gaussian Copula", lambda: self.state.run_ml_synthesize(25, "gaussian_copula")),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="ML Tabular VAE Adversarial",
            command=lambda: _run("Tabular VAE", lambda: self.state.run_ml_synthesize(20, "tvae")),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Export Workday EIB XML",
            command=lambda: _run("Workday EIB", lambda: self.state.run_erp_export("workday")),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Export D365 / NetSuite / Oracle",
            command=lambda: _run("D365 OData JSON", lambda: self.state.run_erp_export("d365")),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="DLT Merkle Notarization (EVM)",
            command=lambda: _run("DLT Merkle", lambda: self.state.run_dlt_notarize("evm")),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Generate Multimodal Invoice PDF",
            command=lambda: _run(
                "Multimodal PDF", lambda: self.state.run_document_generate("GHOST_LINE_ITEM", "INVOICE_PDF")
            ),
        ).pack(fill=tk.X, pady=3)
        ttk.Button(
            left,
            text="Generate Waybill PDF",
            command=lambda: _run("Waybill PDF", lambda: self.state.run_document_generate("NO_MISMATCH", "WAYBILL_PDF")),
        ).pack(fill=tk.X, pady=3)

    def _initial_load(self):
        """Initial background pre-population so app starts ready without freezing UI."""

        def _worker():
            try:
                summary = self.state.generate(count=500, anomaly_rate=0.05, seed=42)
                self.root.after(0, lambda: self._on_generation_completed(summary))
            except Exception as exc:
                err_msg = str(exc)
                self.root.after(
                    0,
                    lambda: self.lbl_system_status.config(
                        text=f"Status: Init Warning ({err_msg[:45]})", foreground="#dc2626"
                    ),
                )

        threading.Thread(target=_worker, daemon=True).start()
