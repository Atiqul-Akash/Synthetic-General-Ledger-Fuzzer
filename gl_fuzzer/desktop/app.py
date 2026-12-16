"""Desktop GUI main application window."""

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



from gl_fuzzer.desktop.tabs.tab_synthesis import SynthesisTabMixin
from gl_fuzzer.desktop.tabs.tab_explorer import ExplorerTabMixin
from gl_fuzzer.desktop.tabs.tab_audit import AuditTabMixin
from gl_fuzzer.desktop.tabs.tab_export import ExportTabMixin
from gl_fuzzer.desktop.tabs.tab_enterprise import EnterpriseTabMixin
from gl_fuzzer.desktop.tabs.tab_frontier import FrontierTabMixin
from gl_fuzzer.desktop.tabs.tab_agents import AgentsTabMixin
from gl_fuzzer.desktop.tabs.tab_legacy import LegacyTabMixin
from gl_fuzzer.desktop.tabs.tab_subledgers import SubledgersTabMixin


class DesktopGUI(
    SynthesisTabMixin,
    ExplorerTabMixin,
    AuditTabMixin,
    ExportTabMixin,
    EnterpriseTabMixin,
    FrontierTabMixin,
    AgentsTabMixin,
    LegacyTabMixin,
    SubledgersTabMixin,
):
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Synthetic General Ledger Fuzzer v0.7.0 — Made with <3 by Atiqul-Akash")
        self.root.geometry("1100x780")
        self.root.minsize(960, 680)

        # Application state
        self.state = GLAppState()
        self.state.output_dir = get_app_data_dir("desktop_gui_output")
        self.state.output_dir.mkdir(parents=True, exist_ok=True)
        self._entry_by_doc: Dict[str, Any] = {}
        self._search_debounce_job = None

        self._configure_styles()
        self._build_header()
        self._build_notebook()
        self._build_status_bar()

        # Pre-populate with a clean sample in background so user doesn't start with empty screen
        self.root.after(100, self._initial_load)

    def _configure_styles(self):
        self.style = ttk.Style()
        # Use clam or native theme
        available_themes = self.style.theme_names()
        if "clam" in available_themes:
            self.style.theme_use("clam")

        # Custom ttk styles
        self.style.configure(".", font=("Segoe UI", 10))
        self.style.configure("Header.TFrame", background="#0f172a")
        self.style.configure("Header.TLabel", background="#0f172a", foreground="#f8fafc", font=("Segoe UI", 14, "bold"))
        self.style.configure("HeaderSub.TLabel", background="#0f172a", foreground="#94a3b8", font=("Segoe UI", 9))

        self.style.configure("Card.TFrame", background="#ffffff", relief="groove")
        self.style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), background="#2563eb", foreground="#ffffff")
        self.style.configure("Success.TLabel", foreground="#16a34a", font=("Segoe UI", 10, "bold"))
        self.style.configure("Warning.TLabel", foreground="#d97706", font=("Segoe UI", 10, "bold"))
        self.style.configure("Danger.TLabel", foreground="#dc2626", font=("Segoe UI", 10, "bold"))
        self.style.configure("Muted.TLabel", foreground="#64748b", font=("Segoe UI", 9))
        self.style.configure("Section.TLabel", font=("Segoe UI", 11, "bold"), foreground="#1e293b")

        self.style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        self.style.configure("Treeview", rowheight=26, font=("Segoe UI", 9))

    def _build_header(self):
        header_frame = ttk.Frame(self.root, style="Header.TFrame", padding=(16, 12))
        header_frame.pack(fill=tk.X)

        title_box = ttk.Frame(header_frame, style="Header.TFrame")
        title_box.pack(side=tk.LEFT)

        title = ttk.Label(title_box, text="Synthetic General Ledger Fuzzer v0.7.0", style="Header.TLabel")
        title.pack(anchor=tk.W)

        subtitle = ttk.Label(
            title_box,
            text="High-Fidelity Synthetic GL Synthesis | Calibrated Micro-Anomalies | Made with <3 by Atiqul-Akash (GitHub: Atiqul-Akash)",
            style="HeaderSub.TLabel",
        )
        subtitle.pack(anchor=tk.W)

        # Invariant badge on top-right
        self.header_badge_var = tk.StringVar(value="Balance: Initializing...")
        self.badge_label = tk.Label(
            header_frame,
            textvariable=self.header_badge_var,
            bg="#1e293b",
            fg="#38bdf8",
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=4,
            relief="solid",
            bd=1,
        )
        self.badge_label.pack(side=tk.RIGHT)

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        self.tab_synthesis = ttk.Frame(self.notebook, padding=12)
        self.tab_explorer = ttk.Frame(self.notebook, padding=12)
        self.tab_audit = ttk.Frame(self.notebook, padding=12)
        self.tab_export = ttk.Frame(self.notebook, padding=12)
        self.tab_enterprise = ttk.Frame(self.notebook, padding=12)
        self.tab_frontier = ttk.Frame(self.notebook, padding=12)
        self.tab_agents = ttk.Frame(self.notebook, padding=12)
        self.tab_legacy = ttk.Frame(self.notebook, padding=12)
        self.tab_frontiers_ext = ttk.Frame(self.notebook, padding=12)

        self.notebook.add(self.tab_synthesis, text=" ⚙️ 1. Synthesis & Generation ")
        self.notebook.add(self.tab_explorer, text=" 📑 2. Voucher & Ledger Explorer ")
        self.notebook.add(self.tab_audit, text=" 🛡️ 3. SOX-404 Forensic Audit ")
        self.notebook.add(self.tab_export, text=" 📦 4. Export & Artifacts ")
        self.notebook.add(self.tab_enterprise, text=" ⚡ 5. Enterprise & Dynamic Fuzzing ")
        self.notebook.add(self.tab_frontier, text=" 🧬 6. APT, MDM & Remediation ")
        self.notebook.add(self.tab_agents, text=" 🤖 7. LLM Fraud Agents Studio ")
        self.notebook.add(self.tab_legacy, text=" 🏛️ 8. Legacy Mainframe & EDI ")
        self.notebook.add(self.tab_frontiers_ext, text=" 🔬 9. Subledgers, ML & DLT ")

        self._init_synthesis_tab()
        self._init_explorer_tab()
        self._init_audit_tab()
        self._init_export_tab()
        self._init_enterprise_tab()
        self._init_frontier_tab()
        self._init_agents_tab()
        self._init_legacy_tab()
        self._init_frontiers_ext_tab()



    def _build_status_bar(self):
        status_bar = ttk.Frame(self.root, padding=(12, 4))
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        ttk.Label(status_bar, text="Double-Entry Precision: Exact Decimal Cent Arithmetic", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, text=" | ", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, text="SOX-404 Compliant Audit Manifests", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, text=" | ", style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Label(status_bar, text="Made with <3 by Atiqul-Akash | GitHub: Atiqul-Akash", style="Muted.TLabel").pack(side=tk.LEFT)

        self.lbl_system_status = ttk.Label(status_bar, text="Status: Ready", font=("Segoe UI", 9, "bold"), foreground="#15803d")
        self.lbl_system_status.pack(side=tk.RIGHT)

    # =========================================================================
    # TAB 1: SYNTHESIS & GENERATION
    # =========================================================================


def start_desktop_gui():
    """Entry point for native desktop GUI."""
    root = tk.Tk()
    app = DesktopGUI(root)
    root.mainloop()
