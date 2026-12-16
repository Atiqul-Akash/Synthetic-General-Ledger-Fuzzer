"""Desktop GUI AgentsTabMixin."""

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




class AgentsTabMixin:
    def _init_agents_tab(self):
        container = ttk.Frame(self.tab_agents)
        container.pack(fill=tk.BOTH, expand=True)

        left_col = ttk.LabelFrame(container, text="Autonomous Generative Fraud Persona Parameters", padding=10)
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 6), ipadx=10)

        right_col = ttk.LabelFrame(container, text="Conversational Social Engineering Transcript", padding=10)
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))

        # Persona Selector
        ttk.Label(left_col, text="Agent Persona:", font=("Segoe UI", 10, "bold")).pack(anchor=tk.W)
        self.agent_persona_var = tk.StringVar(value="EXECUTIVE_CFO")
        persona_combo = ttk.Combobox(
            left_col,
            textvariable=self.agent_persona_var,
            values=["EXECUTIVE_CFO", "COLLUSIVE_VENDOR", "AUDITOR_DECEPTOR"],
            state="readonly",
            width=28,
        )
        persona_combo.pack(anchor=tk.W, pady=(2, 8))

        # Target Voucher
        ttk.Label(left_col, text="Target Voucher ID:").pack(anchor=tk.W)
        self.agent_voucher_var = tk.StringVar(value="VCH-2026-9081")
        ttk.Entry(left_col, textvariable=self.agent_voucher_var, width=28).pack(anchor=tk.W, pady=(2, 8))

        # Disputed Amount
        ttk.Label(left_col, text="Transaction Dollar Amount:").pack(anchor=tk.W)
        self.agent_amount_var = tk.StringVar(value="$125,000.00")
        ttk.Entry(left_col, textvariable=self.agent_amount_var, width=28).pack(anchor=tk.W, pady=(2, 8))

        # Counterparty Name
        ttk.Label(left_col, text="Target Counterparty / Vendor:").pack(anchor=tk.W)
        self.agent_vendor_var = tk.StringVar(value="Apex Strategic Advisory Partners")
        ttk.Entry(left_col, textvariable=self.agent_vendor_var, width=28).pack(anchor=tk.W, pady=(2, 12))

        self.btn_gen_dialogue = tk.Button(
            left_col,
            text="🎭 Generate Social Engineering Thread",
            bg="#7c3aed",
            fg="#ffffff",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=10,
            pady=6,
            cursor="hand2",
            command=self._start_agent_dialogue_thread,
        )
        self.btn_gen_dialogue.pack(fill=tk.X, pady=(4, 6))

        self.btn_save_eml = ttk.Button(
            left_col,
            text="💾 Save to RFC-2822 .EML File...",
            command=self._save_agent_eml,
        )
        self.btn_save_eml.pack(fill=tk.X, pady=(2, 4))

        self.lbl_agent_status = ttk.Label(left_col, text="Agent generator idle.", style="Muted.TLabel")
        self.lbl_agent_status.pack(anchor=tk.W, pady=(4, 0))

        # Right Column: Transcript Box
        self.txt_dialogue_results = tk.Text(right_col, wrap=tk.WORD, font=("Segoe UI", 9), relief="solid", bd=1)
        self.txt_dialogue_results.pack(fill=tk.BOTH, expand=True)
        self.txt_dialogue_results.insert(tk.END, "Configure persona parameters on the left and click 'Generate Social Engineering Thread'.\n")

    def _start_agent_dialogue_thread(self):
        persona = self.agent_persona_var.get()
        voucher = self.agent_voucher_var.get()
        amount = self.agent_amount_var.get()
        vendor = self.agent_vendor_var.get()

        self.btn_gen_dialogue.config(state=tk.DISABLED)
        self.lbl_agent_status.config(text="Simulating dialogue turns...")

        def _worker():
            try:
                res = self.state.run_agent_dialogue(
                    persona=persona,
                    scenario="APOLLO_OVERRIDE",
                    voucher=voucher,
                    amount=amount,
                    vendor=vendor,
                )
                self.root.after(0, lambda: self._on_agent_dialogue_completed(res))
            except Exception as e:
                err = str(e)
                self.root.after(0, lambda: self._on_agent_dialogue_error(err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_agent_dialogue_completed(self, data: Dict[str, Any]):
        self.btn_gen_dialogue.config(state=tk.NORMAL)
        self.lbl_agent_status.config(text=f"Generated {len(data.get('turns', []))} turns (Thread {data.get('thread_id')}).")
        self.txt_dialogue_results.delete("1.0", tk.END)

        lines = [
            f"=== Social Engineering Campaign: {data.get('subject')} ===",
            f"Campaign ID:  {data.get('campaign_id')} | Thread ID: {data.get('thread_id')}",
            f"Persona:      {data.get('persona')} | Scenario: {data.get('pretext_scenario')}",
            f"Voucher ID:   {data.get('target_voucher_id')}",
            f"Audit Summary: {data.get('audit_notes')}",
            "=" * 70,
            "",
        ]
        for t in data.get("turns", []):
            tactic = f"[{t.get('persuasion_tactic')}]" if t.get("persuasion_tactic") else "[OBJECTION]"
            resolved = " (RESOLVED)" if t.get("objection_resolved") else ""
            lines.append(f"▶ Turn {t.get('turn_index')} — {t.get('speaker_name')} ({t.get('speaker_role')}) {tactic}{resolved}")
            lines.append(f"  {t.get('message_body').strip()}")
            lines.append("-" * 70)

        self.txt_dialogue_results.insert(tk.END, "\n".join(lines))
        self._last_agent_data = data

    def _on_agent_dialogue_error(self, err: str):
        self.btn_gen_dialogue.config(state=tk.NORMAL)
        self.lbl_agent_status.config(text="Generation failed.")
        messagebox.showerror("Agent Dialogue Error", f"Failed to simulate dialogue:\n{err}")

    def _save_agent_eml(self):
        if not hasattr(self, "_last_agent_data") or not self._last_agent_data:
            messagebox.showinfo("Export Notice", "Please generate a dialogue thread first.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save Email Thread (.eml)",
            defaultextension=".eml",
            filetypes=[("Email Message", "*.eml"), ("All Files", "*.*")],
            initialfile=f"{self._last_agent_data.get('thread_id', 'thread')}.eml",
        )
        if dest:
            from gl_fuzzer.documents.email_generator import EmailThreadGenerator
            from gl_fuzzer.agents.models import SocialEngineeringThread
            th = SocialEngineeringThread(**self._last_agent_data)
            EmailThreadGenerator.generate_from_social_engineering_thread(Path(dest), th)
            messagebox.showinfo("Export Successful", f"Email thread saved to:\n{dest}")

    # =========================================================================
    # TAB 8: LEGACY MAINFRAME & EDI STUDIO
    # =========================================================================
