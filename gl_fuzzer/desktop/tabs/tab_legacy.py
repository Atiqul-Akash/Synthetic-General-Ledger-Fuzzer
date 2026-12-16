"""Desktop GUI LegacyTabMixin."""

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




class LegacyTabMixin:
    def _init_legacy_tab(self):
        container = ttk.Frame(self.tab_legacy)
        container.pack(fill=tk.BOTH, expand=True)

        left_col = ttk.LabelFrame(container, text="Legacy Protocol & Fuzzing Parameters", padding=10)
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 6), ipadx=10)

        right_col = ttk.LabelFrame(container, text="Serialized Protocol Stream Output", padding=10)
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))

        ttk.Label(left_col, text="Target Protocol:", font=("Segoe UI", 10, "bold")).pack(anchor=tk.W)
        self.legacy_proto_var = tk.StringVar(value="ANSI_X12_810")
        proto_combo = ttk.Combobox(
            left_col,
            textvariable=self.legacy_proto_var,
            values=[
                "ANSI_X12_810",
                "ANSI_X12_850",
                "ANSI_X12_856",
                "EDIFACT_INVOIC",
                "EDIFACT_ORDERS",
                "COBOL_COPYBOOK_80",
                "COBOL_COPYBOOK_132",
                "EBCDIC_BINARY",
                "NACHA_ACH",
                "BAI2",
                "SWIFT_MT940",
            ],
            state="readonly",
            width=28,
        )
        proto_combo.pack(anchor=tk.W, pady=(2, 6))

        ttk.Label(left_col, text="Item / Record Count:").pack(anchor=tk.W)
        self.legacy_count_var = tk.IntVar(value=5)
        ttk.Spinbox(left_col, from_=1, to=100, textvariable=self.legacy_count_var, width=10).pack(anchor=tk.W, pady=(2, 6))

        ttk.Label(left_col, text="Transaction Dollar Amount:").pack(anchor=tk.W)
        self.legacy_amount_var = tk.DoubleVar(value=12500.50)
        ttk.Entry(left_col, textvariable=self.legacy_amount_var, width=15).pack(anchor=tk.W, pady=(2, 10))

        # Fuzzing checkboxes
        ttk.Label(left_col, text="Protocol Mutation / Fuzzing:", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=(2, 2))
        self.fuzz_delim_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Delimiter Swapping", variable=self.fuzz_delim_var).pack(anchor=tk.W)
        self.fuzz_env_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Envelope Truncation", variable=self.fuzz_env_var).pack(anchor=tk.W)
        self.fuzz_seg_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Segment Count Desync", variable=self.fuzz_seg_var).pack(anchor=tk.W)
        self.fuzz_buf_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Buffer Overflow", variable=self.fuzz_buf_var).pack(anchor=tk.W)
        self.fuzz_sign_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="COMP-3 Sign Corruption", variable=self.fuzz_sign_var).pack(anchor=tk.W)
        self.fuzz_hash_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="ACH Hash Total Desync", variable=self.fuzz_hash_var).pack(anchor=tk.W)
        self.fuzz_width_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Fixed-Width Overflow", variable=self.fuzz_width_var).pack(anchor=tk.W)
        self.fuzz_null_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_col, text="Null Byte Injection", variable=self.fuzz_null_var).pack(anchor=tk.W)

        self.btn_gen_legacy = tk.Button(
            left_col,
            text="⚡ Serialize & Fuzz Stream",
            bg="#0284c7",
            fg="#ffffff",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=10,
            pady=6,
            cursor="hand2",
            command=self._start_legacy_protocol_thread,
        )
        self.btn_gen_legacy.pack(fill=tk.X, pady=(10, 4))

        self.btn_save_legacy = ttk.Button(
            left_col,
            text="💾 Save Payload to File...",
            command=self._save_legacy_file,
        )
        self.btn_save_legacy.pack(fill=tk.X, pady=(2, 4))

        self.lbl_legacy_status = ttk.Label(left_col, text="Legacy engine idle.", style="Muted.TLabel")
        self.lbl_legacy_status.pack(anchor=tk.W, pady=(4, 0))

        # Right Column: Output
        self.txt_legacy_results = tk.Text(right_col, wrap=tk.NONE, font=("Consolas", 9), relief="solid", bd=1)
        self.txt_legacy_results.pack(fill=tk.BOTH, expand=True)
        self.txt_legacy_results.insert(tk.END, "Click 'Serialize & Fuzz Stream' to generate legacy payload.")

    def _start_legacy_protocol_thread(self):
        proto = self.legacy_proto_var.get()
        count = self.legacy_count_var.get()
        amount = self.legacy_amount_var.get()

        anoms = []
        if self.fuzz_delim_var.get(): anoms.append("DELIMITER_CORRUPTION")
        if self.fuzz_env_var.get(): anoms.append("ENVELOPE_TRUNCATION")
        if self.fuzz_seg_var.get(): anoms.append("SEGMENT_COUNT_DESYNC")
        if self.fuzz_buf_var.get(): anoms.append("BUFFER_OVERFLOW")
        if self.fuzz_sign_var.get(): anoms.append("EBCDIC_SIGN_CORRUPTION")
        if self.fuzz_hash_var.get(): anoms.append("HASH_TOTAL_DESYNC")
        if self.fuzz_width_var.get(): anoms.append("FIXED_WIDTH_OVERFLOW")
        if self.fuzz_null_var.get(): anoms.append("NULL_BYTE_INJECTION")

        self.btn_gen_legacy.config(state=tk.DISABLED)
        self.lbl_legacy_status.config(text="Serializing protocol stream...")

        def _worker():
            try:
                res = self.state.run_legacy_export(
                    protocol=proto,
                    count=count,
                    amount=amount,
                    anomalies=anoms,
                )
                self.root.after(0, lambda: self._on_legacy_protocol_completed(res))
            except Exception as e:
                err = str(e)
                self.root.after(0, lambda: self._on_legacy_protocol_error(err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_legacy_protocol_completed(self, data: Dict[str, Any]):
        self.btn_gen_legacy.config(state=tk.NORMAL)
        self.lbl_legacy_status.config(text=f"Generated {data.get('byte_size')} bytes ({data.get('record_count')} records).")
        self.txt_legacy_results.delete("1.0", tk.END)

        header = f"# PROTOCOL: {data.get('protocol')} | BYTES: {data.get('byte_size')} | ENCODING: {data.get('encoding')} | ANOMALIES: {data.get('anomalies')}\n"
        self.txt_legacy_results.insert(tk.END, header + ("=" * 80) + "\n" + data.get("preview", ""))
        self._last_legacy_data = data

    def _on_legacy_protocol_error(self, err: str):
        self.btn_gen_legacy.config(state=tk.NORMAL)
        self.lbl_legacy_status.config(text="Serialization failed.")
        messagebox.showerror("Legacy Protocol Error", f"Failed to serialize stream:\n{err}")

    def _save_legacy_file(self):
        if not hasattr(self, "_last_legacy_data") or not self._last_legacy_data:
            messagebox.showinfo("Export Notice", "Please generate a legacy stream first.")
            return
        proto = self._last_legacy_data.get("protocol", "legacy").lower()
        is_bin = self._last_legacy_data.get("is_binary", False)
        if is_bin:
            ext = ".bin"
        elif "x12" in proto or "edifact" in proto:
            ext = ".edi"
        else:
            ext = ".txt"
        dest = filedialog.asksaveasfilename(
            title="Save Protocol Stream",
            defaultextension=ext,
            initialfile=f"export_{proto}{ext}",
        )
        if dest:
            file_path_str = self._last_legacy_data.get("file_path")
            if file_path_str and Path(file_path_str).exists():
                import shutil
                shutil.copyfile(file_path_str, dest)
            else:
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(self._last_legacy_data.get("preview", ""))
            messagebox.showinfo("Export Successful", f"Saved to:\n{dest}")

