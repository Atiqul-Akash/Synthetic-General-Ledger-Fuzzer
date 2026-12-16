"""Desktop GUI SynthesisTabMixin."""

from __future__ import annotations

"""Enterprise General Ledger Fuzzer - Native Desktop GUI (Tkinter/ttk).

Provides a modern, zero-confusion desktop interface for synthesizing GL batches,
injecting calibrated micro-anomalies, exploring balanced double-entry vouchers,
running SOX-404 forensic audit tests, and exporting ERP-ready datasets.
"""


import random
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any


class SynthesisTabMixin:
    def _init_synthesis_tab(self):
        # Quick Presets Bar
        preset_frame = ttk.LabelFrame(self.tab_synthesis, text="Quick Presets (Zero-Confusion Setup)", padding=10)
        preset_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Button(
            preset_frame,
            text="✨ Standard Benchmark (1,000 / 5%)",
            command=lambda: self._apply_preset(1000, 0.05, [True, True, True, True, True]),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            preset_frame,
            text="⚡ Quick Smoke Test (200 / 2%)",
            command=lambda: self._apply_preset(200, 0.02, [True, True, False, False, False]),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            preset_frame,
            text="🔥 Forensic Stress Test (3,000 / 10%)",
            command=lambda: self._apply_preset(3000, 0.10, [True, True, True, True, True]),
        ).pack(side=tk.LEFT, padx=4)

        ttk.Button(
            preset_frame,
            text="🛡️ Clean Baseline (1,000 / 0%)",
            command=lambda: self._apply_preset(1000, 0.00, [False, False, False, False, False]),
        ).pack(side=tk.LEFT, padx=4)

        # Main Configuration Layout: 2 Columns
        content_frame = ttk.Frame(self.tab_synthesis)
        content_frame.pack(fill=tk.BOTH, expand=True)

        left_col = ttk.LabelFrame(content_frame, text="Generation Parameters & Anomaly Engine", padding=12)
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        right_col = ttk.LabelFrame(content_frame, text="Real-Time Ledger Status & Invariant Verification", padding=12)
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))

        # Left Column: Controls
        # 1. Entry Count
        ttk.Label(left_col, text="Journal Entry Count:", font=("Segoe UI", 10, "bold")).pack(anchor=tk.W, pady=(0, 2))
        ttk.Label(
            left_col, text="Number of complete double-entry transaction vouchers to synthesize.", style="Muted.TLabel"
        ).pack(anchor=tk.W)
        self.entry_count_var = tk.IntVar(value=1000)
        count_spin = ttk.Spinbox(
            left_col, from_=100, to=50000, increment=500, textvariable=self.entry_count_var, width=15
        )
        count_spin.pack(anchor=tk.W, pady=(2, 10))

        # 2. Anomaly Rate
        ttk.Label(left_col, text="Overall Anomaly Rate:", font=("Segoe UI", 10, "bold")).pack(anchor=tk.W, pady=(0, 2))
        self.rate_label_var = tk.StringVar(value="5.0% (calibrated noise for ML / forensic models)")
        ttk.Label(left_col, textvariable=self.rate_label_var, style="Muted.TLabel").pack(anchor=tk.W)

        self.anomaly_rate_var = tk.DoubleVar(value=0.05)
        rate_scale = ttk.Scale(
            left_col,
            from_=0.0,
            to=0.25,
            variable=self.anomaly_rate_var,
            command=self._on_rate_slider_change,
        )
        rate_scale.pack(fill=tk.X, pady=(2, 10))

        # 3. Seed
        ttk.Label(left_col, text="Random Seed (Reproducibility):", font=("Segoe UI", 10, "bold")).pack(
            anchor=tk.W, pady=(0, 2)
        )
        seed_box = ttk.Frame(left_col)
        seed_box.pack(anchor=tk.W, pady=(2, 12))
        self.seed_var = tk.StringVar(value="42")
        ttk.Entry(seed_box, textvariable=self.seed_var, width=12).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(seed_box, text="🎲 Randomize", command=self._randomize_seed).pack(side=tk.LEFT)

        # 4. Anomaly Mutators Checklist
        ttk.Label(left_col, text="Active Micro-Anomaly Mutators:", font=("Segoe UI", 10, "bold")).pack(
            anchor=tk.W, pady=(0, 4)
        )

        self.anom_smurfing_var = tk.BooleanVar(value=True)
        self.anom_ghost_var = tk.BooleanVar(value=True)
        self.anom_benford_var = tk.BooleanVar(value=True)
        self.anom_pairings_var = tk.BooleanVar(value=True)
        self.anom_roundtrip_var = tk.BooleanVar(value=True)

        cb1 = ttk.Checkbutton(
            left_col,
            text="Smurfing: Split approval invoices just under $10,000 DOA limit",
            variable=self.anom_smurfing_var,
        )
        cb1.pack(anchor=tk.W, pady=2)

        cb2 = ttk.Checkbutton(
            left_col,
            text="Ghost Entries: Off-hours / weekend postings by deactivated users",
            variable=self.anom_ghost_var,
        )
        cb2.pack(anchor=tk.W, pady=2)

        cb3 = ttk.Checkbutton(
            left_col,
            text="Benford Skew: Non-conformant first digits violating natural distributions",
            variable=self.anom_benford_var,
        )
        cb3.pack(anchor=tk.W, pady=2)

        cb4 = ttk.Checkbutton(
            left_col,
            text="Anomalous Pairings: Direct Cash to Revenue, bypassing AR/AP ledger",
            variable=self.anom_pairings_var,
        )
        cb4.pack(anchor=tk.W, pady=2)

        cb5 = ttk.Checkbutton(
            left_col,
            text="Round-Tripping: Circular intercompany transfers (Entity A -> B -> C -> A)",
            variable=self.anom_roundtrip_var,
        )
        cb5.pack(anchor=tk.W, pady=2)

        # Enterprise Features Configuration
        ttk.Separator(left_col, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=6)
        ttk.Label(left_col, text="Enterprise Engine Modules:", font=("Segoe UI", 10, "bold")).pack(
            anchor=tk.W, pady=(0, 2)
        )

        ent_box = ttk.Frame(left_col)
        ent_box.pack(fill=tk.X, pady=2)
        ttk.Label(ent_box, text="Tax Jurisdiction:").pack(side=tk.LEFT, padx=(0, 6))
        self.tax_jurisdiction_var = tk.StringVar(value="GLOBAL")
        tax_combo = ttk.Combobox(
            ent_box,
            textvariable=self.tax_jurisdiction_var,
            values=["GLOBAL", "US_CA", "EU_DE", "UK", "IN_GST"],
            state="readonly",
            width=10,
        )
        tax_combo.pack(side=tk.LEFT)

        self.enable_wht_var = tk.BooleanVar(value=False)
        cb_wht = ttk.Checkbutton(
            left_col, text="Withholding Tax: Deduct statutory WHT on disbursements", variable=self.enable_wht_var
        )
        cb_wht.pack(anchor=tk.W, pady=2)

        self.enable_subledgers_var = tk.BooleanVar(value=False)
        cb_sub = ttk.Checkbutton(
            left_col,
            text="Subledgers & 3-Way Match: PO Variance & Inventory Stock",
            variable=self.enable_subledgers_var,
        )
        cb_sub.pack(anchor=tk.W, pady=2)

        # Primary Generate Button
        self.btn_generate = tk.Button(
            left_col,
            text="🚀 Generate & Synthesize GL Dataset",
            bg="#2563eb",
            fg="#ffffff",
            font=("Segoe UI", 11, "bold"),
            relief="flat",
            padx=16,
            pady=8,
            cursor="hand2",
            command=self._start_generation_thread,
        )
        self.btn_generate.pack(fill=tk.X, pady=(12, 6))

        # Progress bar
        self.progress_bar = ttk.Progressbar(left_col, mode="indeterminate")
        self.progress_label_var = tk.StringVar(value="Ready to synthesize.")
        ttk.Label(left_col, textvariable=self.progress_label_var, style="Muted.TLabel").pack(anchor=tk.W)

        # Right Column: Live Status & KPI Cards
        kpi_container = ttk.Frame(right_col)
        kpi_container.pack(fill=tk.BOTH, expand=True)

        self.kpi_batch_id = tk.StringVar(value="--")
        self.kpi_total_entries = tk.StringVar(value="0")
        self.kpi_total_lines = tk.StringVar(value="0")
        self.kpi_total_debits = tk.StringVar(value="$0.00")
        self.kpi_total_credits = tk.StringVar(value="$0.00")
        self.kpi_balance_status = tk.StringVar(value="Awaiting Generation")
        self.kpi_anomalous_entries = tk.StringVar(value="0 (0.0%)")
        self.kpi_sha256 = tk.StringVar(value="--")

        self._create_kpi_card(kpi_container, "Batch Run Identifier", self.kpi_batch_id)
        self._create_kpi_card(kpi_container, "Total Journal Entries", self.kpi_total_entries)
        self._create_kpi_card(kpi_container, "Total Ledger Line Items", self.kpi_total_lines)
        self._create_kpi_card(kpi_container, "Total Sum(Debits)", self.kpi_total_debits)
        self._create_kpi_card(kpi_container, "Total Sum(Credits)", self.kpi_total_credits)

        # Balance Verification Card (Special High-Visibility)
        bal_frame = tk.Frame(kpi_container, bg="#f0fdf4", bd=1, relief="solid")
        bal_frame.pack(fill=tk.X, pady=4, padx=2)
        tk.Label(
            bal_frame, text="Double-Entry Invariant Check", bg="#f0fdf4", fg="#166534", font=("Segoe UI", 9, "bold")
        ).pack(anchor=tk.W, padx=8, pady=(4, 0))
        self.lbl_balance_card = tk.Label(
            bal_frame, textvariable=self.kpi_balance_status, bg="#f0fdf4", fg="#15803d", font=("Segoe UI", 12, "bold")
        )
        self.lbl_balance_card.pack(anchor=tk.W, padx=8, pady=(0, 6))

        self._create_kpi_card(kpi_container, "Anomalous Entries Injected", self.kpi_anomalous_entries)

        # Anomaly Breakdown Box
        ttk.Label(kpi_container, text="Injected Anomaly Breakdown:", font=("Segoe UI", 9, "bold")).pack(
            anchor=tk.W, pady=(8, 2)
        )
        self.txt_breakdown = tk.Text(kpi_container, height=4, width=38, font=("Consolas", 9), relief="solid", bd=1)
        self.txt_breakdown.pack(fill=tk.X, padx=2)
        self.txt_breakdown.insert(tk.END, "No batch loaded.")
        self.txt_breakdown.config(state=tk.DISABLED)

    def _create_kpi_card(self, parent, label_text: str, string_var: tk.StringVar):
        card = ttk.Frame(parent, padding=(6, 4))
        card.pack(fill=tk.X, pady=2)
        ttk.Label(card, text=label_text, style="Muted.TLabel").pack(anchor=tk.W)
        ttk.Label(card, textvariable=string_var, font=("Segoe UI", 11, "bold")).pack(anchor=tk.W)
        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=2)

    def _on_rate_slider_change(self, val):
        pct = float(val) * 100
        self.rate_label_var.set(f"{pct:.1f}% of total vouchers will contain injected micro-anomalies")

    def _randomize_seed(self):
        new_seed = random.randint(1000, 999999)
        self.seed_var.set(str(new_seed))

    def _apply_preset(self, count: int, rate: float, anomalies: list[bool]):
        self.entry_count_var.set(count)
        self.anomaly_rate_var.set(rate)
        self._on_rate_slider_change(rate)
        self.anom_smurfing_var.set(anomalies[0])
        self.anom_ghost_var.set(anomalies[1])
        self.anom_benford_var.set(anomalies[2])
        self.anom_pairings_var.set(anomalies[3])
        self.anom_roundtrip_var.set(anomalies[4])

    def _start_generation_thread(self):
        try:
            count = max(10, int(self.entry_count_var.get()))
        except Exception:
            count = 1000

        try:
            rate = max(0.0, min(1.0, float(self.anomaly_rate_var.get())))
        except Exception:
            rate = 0.05

        try:
            seed = int(self.seed_var.get().strip())
        except ValueError:
            seed = 42

        enabled = {
            "smurfing": bool(self.anom_smurfing_var.get()),
            "ghost": bool(self.anom_ghost_var.get()),
            "benford": bool(self.anom_benford_var.get()),
            "pairings": bool(self.anom_pairings_var.get()),
            "round_trip": bool(self.anom_roundtrip_var.get()),
        }

        tax_jur = self.tax_jurisdiction_var.get() if hasattr(self, "tax_jurisdiction_var") else "GLOBAL"
        if tax_jur == "GLOBAL":
            tax_jur = None
        enable_wht = bool(self.enable_wht_var.get()) if hasattr(self, "enable_wht_var") else False
        enable_subledgers = bool(self.enable_subledgers_var.get()) if hasattr(self, "enable_subledgers_var") else False

        self.btn_generate.config(state=tk.DISABLED)
        self.progress_bar.pack(fill=tk.X, pady=(6, 4))
        self.progress_bar.start(10)
        self.progress_label_var.set("Synthesizing baseline vouchers & injecting anomalies...")

        thread = threading.Thread(
            target=self._run_generation_worker,
            args=(count, rate, seed, enabled, tax_jur, enable_wht, enable_subledgers),
            daemon=True,
        )
        thread.start()

    def _run_generation_worker(
        self,
        count: int,
        rate: float,
        seed: int,
        enabled: dict[str, bool],
        tax_jurisdiction: str | None = None,
        enable_wht: bool = False,
        enable_subledgers: bool = False,
    ):
        try:
            summary = self.state.generate(
                count=count,
                anomaly_rate=rate,
                seed=seed,
                enabled_anomalies=enabled,
                tax_jurisdiction=tax_jurisdiction,
                enable_wht=enable_wht,
                enable_subledgers=enable_subledgers,
            )

            # Schedule UI update on main thread
            self.root.after(0, lambda: self._on_generation_completed(summary))

        except Exception as e:
            err_msg = str(e)
            self.root.after(0, lambda: self._on_generation_error(err_msg))

    def _on_generation_completed(self, summary: dict[str, Any]):
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.btn_generate.config(state=tk.NORMAL)
        self.progress_label_var.set("Dataset generation and invariant verification complete!")

        # Update KPI values
        self.kpi_batch_id.set(summary.get("batch_id", "--"))
        self.kpi_total_entries.set(f"{summary.get('total_entries', 0):,}")
        self.kpi_total_lines.set(f"{summary.get('total_lines', 0):,}")
        self.kpi_total_debits.set(f"${float(summary.get('total_debits', 0)):,.2f}")
        self.kpi_total_credits.set(f"${float(summary.get('total_credits', 0)):,.2f}")

        is_balanced = summary.get("is_globally_balanced", False)
        if is_balanced:
            self.kpi_balance_status.set("EXACT MATCH: Sum(Debits) == Sum(Credits) [PASS]")
            self.lbl_balance_card.config(bg="#f0fdf4", fg="#15803d")
            self.header_badge_var.set("Balance: INTACT (Zero Delta)")
            self.badge_label.config(bg="#15803d", fg="#ffffff")
        else:
            self.kpi_balance_status.set("UNBALANCED: Invariant Violation Detected! [FAIL]")
            self.lbl_balance_card.config(bg="#fef2f2", fg="#dc2626")
            self.header_badge_var.set("Balance: FAILED")
            self.badge_label.config(bg="#dc2626", fg="#ffffff")

        anom_count = summary.get("anomalous_entries_count", 0)
        anom_rate = summary.get("anomaly_rate", 0.0) * 100
        self.kpi_anomalous_entries.set(f"{anom_count:,} ({anom_rate:.1f}%)")

        # Update breakdown box
        breakdown = summary.get("anomaly_breakdown", {})
        self.txt_breakdown.config(state=tk.NORMAL)
        self.txt_breakdown.delete("1.0", tk.END)
        for anom_k, anom_v in breakdown.items():
            self.txt_breakdown.insert(tk.END, f"- {anom_k}: {anom_v} instances\n")
        if not breakdown:
            self.txt_breakdown.insert(tk.END, "Zero anomalies (Clean baseline).")
        self.txt_breakdown.config(state=tk.DISABLED)

        # Update O(1) document lookup cache
        if self.state.batch:
            self._entry_by_doc = {e.document_number: e for e in self.state.batch.entries}
        else:
            self._entry_by_doc = {}

        # Refresh Explorer table and Export table
        self._refresh_explorer_table()
        self._refresh_export_table()

    def _on_generation_error(self, err_msg: str):
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.btn_generate.config(state=tk.NORMAL)
        self.progress_label_var.set(f"Error during generation: {err_msg}")
        messagebox.showerror("Generation Error", f"Failed to synthesize dataset:\n{err_msg}")

    # =========================================================================
    # TAB 2: VOUCHER & LEDGER EXPLORER
    # =========================================================================
