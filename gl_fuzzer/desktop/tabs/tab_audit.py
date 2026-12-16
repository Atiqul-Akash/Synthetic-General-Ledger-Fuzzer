"""Desktop GUI AuditTabMixin."""

from __future__ import annotations
"""Enterprise General Ledger Fuzzer - Native Desktop GUI (Tkinter/ttk).

Provides a modern, zero-confusion desktop interface for synthesizing GL batches,
injecting calibrated micro-anomalies, exploring balanced double-entry vouchers,
running SOX-404 forensic audit tests, and exporting ERP-ready datasets.
"""


from decimal import Decimal
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, Dict, List, Optional

from gl_fuzzer.paths import get_app_data_dir
from gl_fuzzer.web_gui import GLAppState




class AuditTabMixin:
    def _init_audit_tab(self):
        top_bar = ttk.Frame(self.tab_audit)
        top_bar.pack(fill=tk.X, pady=(0, 10))

        self.btn_run_audit = tk.Button(
            top_bar,
            text="🔍 Run SOX-404 Forensic Audit Screening",
            bg="#dc2626",
            fg="#ffffff",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            command=self._start_audit_thread,
        )
        self.btn_run_audit.pack(side=tk.LEFT)

        self.lbl_audit_status = ttk.Label(top_bar, text="Ready to audit.", style="Muted.TLabel")
        self.lbl_audit_status.pack(side=tk.LEFT, padx=12)

        # Audit Results Frame: 5 Diagnostic Cards
        self.audit_scroll_frame = ttk.Frame(self.tab_audit)
        self.audit_scroll_frame.pack(fill=tk.BOTH, expand=True)

        # Create 5 Cards for each test
        self.card_benford = self._create_audit_test_card(self.audit_scroll_frame, "SOX-404-DATA: Benford's Law First-Digit Screening")
        self.card_doa = self._create_audit_test_card(self.audit_scroll_frame, "SOX-404-P2P: Split Approval DOA Threshold Bypass ($9,500 - $9,999)")
        self.card_offhours = self._create_audit_test_card(self.audit_scroll_frame, "SOX-404-AUTH: Off-Hours, Weekend & Deactivated User Postings")
        self.card_pairings = self._create_audit_test_card(self.audit_scroll_frame, "SOX-404-COA: Anomalous & Prohibited Account Pairings")
        self.card_ic = self._create_audit_test_card(self.audit_scroll_frame, "SOX-404-INTERCO: Circular Round-Tripping (A -> B -> C -> A)")

    def _create_audit_test_card(self, parent, test_name: str) -> Dict[str, Any]:
        frame = tk.Frame(parent, bg="#ffffff", relief="solid", bd=1, padx=10, pady=8)
        frame.pack(fill=tk.X, pady=4)

        header_row = tk.Frame(frame, bg="#ffffff")
        header_row.pack(fill=tk.X)

        title_lbl = tk.Label(header_row, text=test_name, font=("Segoe UI", 10, "bold"), bg="#ffffff", fg="#0f172a")
        title_lbl.pack(side=tk.LEFT)

        badge_var = tk.StringVar(value="NOT RUN")
        badge_lbl = tk.Label(header_row, textvariable=badge_var, font=("Segoe UI", 9, "bold"), bg="#f1f5f9", fg="#64748b", padx=8, pady=2)
        badge_lbl.pack(side=tk.RIGHT)

        desc_var = tk.StringVar(value="Click 'Run SOX-404 Forensic Audit Screening' above to execute test.")
        desc_lbl = tk.Label(frame, textvariable=desc_var, font=("Segoe UI", 9), bg="#ffffff", fg="#475569", wraplength=950, justify=tk.LEFT)
        desc_lbl.pack(anchor=tk.W, pady=(4, 0))

        return {
            "frame": frame,
            "badge_var": badge_var,
            "badge_lbl": badge_lbl,
            "desc_var": desc_var,
        }

    def _start_audit_thread(self):
        if not self.state.batch:
            messagebox.showwarning("No Dataset", "Please generate a dataset first in Tab 1 before running audit.")
            return

        self.btn_run_audit.config(state=tk.DISABLED)
        self.lbl_audit_status.config(text="Running statistical and graph forensic tests...")

        thread = threading.Thread(target=self._run_audit_worker, daemon=True)
        thread.start()

    def _run_audit_worker(self):
        try:
            results = self.state.run_audit()
            self.root.after(0, lambda: self._on_audit_completed(results))
        except Exception as e:
            err_msg = str(e)
            self.root.after(0, lambda: self._on_audit_error(err_msg))

    def _on_audit_completed(self, results: Dict[str, Any]):
        self.btn_run_audit.config(state=tk.NORMAL)
        self.lbl_audit_status.config(text="Audit screening finished successfully.")

        # 1. Benford
        benford = results.get("benford", {})
        is_anom = benford.get("is_anomalous", False)
        if is_anom:
            self.card_benford["badge_var"].set("SIGNAL DETECTED [ALERT]")
            self.card_benford["badge_lbl"].config(bg="#fef2f2", fg="#dc2626")
        else:
            self.card_benford["badge_var"].set("COMPLIANT [PASS]")
            self.card_benford["badge_lbl"].config(bg="#f0fdf4", fg="#16a34a")
        self.card_benford["desc_var"].set(
            f"Chi-Square: {benford.get('chi2_statistic', 0):.2f} (Critical 15.51) | p-value: {benford.get('p_value', 0):.4e} | Conclusion: {benford.get('forensic_conclusion', 'N/A')}"
        )

        # 2. DOA
        doa = results.get("doa", {})
        has_violations = doa.get("has_doa_violations", False)
        clusters = doa.get("detected_clusters_count", 0)
        if has_violations:
            self.card_doa["badge_var"].set(f"{clusters} VIOLATIONS DETECTED [ALERT]")
            self.card_doa["badge_lbl"].config(bg="#fef2f2", fg="#dc2626")
        else:
            self.card_doa["badge_var"].set("NORMAL [PASS]")
            self.card_doa["badge_lbl"].config(bg="#f0fdf4", fg="#16a34a")
        self.card_doa["desc_var"].set(
            f"Detected {clusters} split invoice clusters in [$9,500, $9,999] billed to identical vendor accounts within 48h windows."
        )

        # 3. Off-Hours
        off = results.get("off_hours", {})
        off_flag = off.get("has_off_hours_anomalies", False)
        ghost_count = off.get("ghost_entries_count", 0)
        off_count = off.get("off_hours_entries_count", 0)
        weekend_count = off.get("weekend_entries_count", 0)
        if off_flag:
            self.card_offhours["badge_var"].set(f"{ghost_count} GHOST / {off_count} OFF-HOURS [ALERT]")
            self.card_offhours["badge_lbl"].config(bg="#fef2f2", fg="#dc2626")
        else:
            self.card_offhours["badge_var"].set("NORMAL [PASS]")
            self.card_offhours["badge_lbl"].config(bg="#f0fdf4", fg="#16a34a")
        self.card_offhours["desc_var"].set(
            f"Flagged {ghost_count} deactivated user postings, {off_count} postings between 22:00-05:00, and {weekend_count} Saturday/Sunday postings."
        )

        # 4. Pairings
        pair = results.get("pairings", {})
        pair_flag = pair.get("has_anomalous_pairings", False)
        viol_count = pair.get("violations_count", 0)
        if pair_flag:
            self.card_pairings["badge_var"].set(f"{viol_count} PROHIBITED PAIRINGS [ALERT]")
            self.card_pairings["badge_lbl"].config(bg="#fef2f2", fg="#dc2626")
        else:
            self.card_pairings["badge_var"].set("NORMAL [PASS]")
            self.card_pairings["badge_lbl"].config(bg="#f0fdf4", fg="#16a34a")
        self.card_pairings["desc_var"].set(
            f"Detected {viol_count} entries with prohibited account debit/credit combinations (e.g., direct Cash to Revenue bypassing AR ledger)."
        )

        # 5. Intercompany Cycles
        ic = results.get("intercompany", {})
        ic_flag = ic.get("has_cycles", False)
        cycle_count = ic.get("detected_cycles_count", 0)
        if ic_flag:
            self.card_ic["badge_var"].set(f"{cycle_count} CIRCULAR LOOPS DETECTED [ALERT]")
            self.card_ic["badge_lbl"].config(bg="#fef2f2", fg="#dc2626")
        else:
            self.card_ic["badge_var"].set("NORMAL [PASS]")
            self.card_ic["badge_lbl"].config(bg="#f0fdf4", fg="#16a34a")
        cycles_list = ic.get("cycles", [])
        cycles_preview = "; ".join([" -> ".join(c) for c in cycles_list[:3]]) if cycles_list else "None"
        self.card_ic["desc_var"].set(
            f"Identified {cycle_count} multi-hop circular cash round-tripping cycles across trading entities: {cycles_preview}"
        )

    def _on_audit_error(self, err_msg: str):
        self.btn_run_audit.config(state=tk.NORMAL)
        self.lbl_audit_status.config(text=f"Audit failed: {err_msg}")
        messagebox.showerror("Audit Error", f"Failed to execute forensic audit:\n{err_msg}")

    # =========================================================================
    # TAB 4: EXPORT & ARTIFACTS
    # =========================================================================
