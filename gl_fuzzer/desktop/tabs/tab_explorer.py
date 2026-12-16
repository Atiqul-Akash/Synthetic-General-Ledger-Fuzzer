"""Desktop GUI ExplorerTabMixin."""

from __future__ import annotations

"""Enterprise General Ledger Fuzzer - Native Desktop GUI (Tkinter/ttk).

Provides a modern, zero-confusion desktop interface for synthesizing GL batches,
injecting calibrated micro-anomalies, exploring balanced double-entry vouchers,
running SOX-404 forensic audit tests, and exporting ERP-ready datasets.
"""


import tkinter as tk
from tkinter import ttk


class ExplorerTabMixin:
    def _init_explorer_tab(self):
        # Filter & Search Toolbar
        filter_bar = ttk.Frame(self.tab_explorer)
        filter_bar.pack(fill=tk.X, pady=(0, 8))

        # Cycle filter
        ttk.Label(filter_bar, text="Business Cycle:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self.filter_cycle_var = tk.StringVar(value="ALL")
        cycle_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.filter_cycle_var,
            values=["ALL", "P2P", "O2C", "R2R"],
            state="readonly",
            width=8,
        )
        cycle_combo.pack(side=tk.LEFT, padx=(0, 12))
        cycle_combo.bind("<<ComboboxSelected>>", lambda e: self._filter_entries())

        # Anomaly Status filter
        ttk.Label(filter_bar, text="Status:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self.filter_status_var = tk.StringVar(value="ALL")
        status_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.filter_status_var,
            values=["ALL", "Clean Only", "Anomalies Only"],
            state="readonly",
            width=14,
        )
        status_combo.pack(side=tk.LEFT, padx=(0, 12))
        status_combo.bind("<<ComboboxSelected>>", lambda e: self._filter_entries())

        # Search box
        ttk.Label(filter_bar, text="Search:", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self.search_text_var = tk.StringVar()
        search_entry = ttk.Entry(filter_bar, textvariable=self.search_text_var, width=22)
        search_entry.pack(side=tk.LEFT, padx=(0, 6))

        def _on_search_key(event):
            if self._search_debounce_job is not None:
                self.root.after_cancel(self._search_debounce_job)
            self._search_debounce_job = self.root.after(200, self._filter_entries)

        search_entry.bind("<KeyRelease>", _on_search_key)

        ttk.Button(filter_bar, text="Clear Filter", command=self._clear_filters).pack(side=tk.LEFT)

        self.lbl_explorer_count = ttk.Label(filter_bar, text="Showing 0 entries", style="Muted.TLabel")
        self.lbl_explorer_count.pack(side=tk.RIGHT)

        # Paned Window: Top is Entry List, Bottom is Line Item Voucher Breakdown
        paned = ttk.PanedWindow(self.tab_explorer, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)

        # Top Frame: Entries Table
        top_frame = ttk.LabelFrame(
            paned, text="Journal Entry Headers (Click row to inspect double-entry debit/credit voucher)", padding=4
        )
        paned.add(top_frame, weight=3)

        columns = ("doc_num", "cycle", "doc_type", "date", "time", "user", "debits", "credits", "balanced", "anomaly")
        self.tree_entries = ttk.Treeview(top_frame, columns=columns, show="headings", selectmode="browse")

        self.tree_entries.heading("doc_num", text="Document #")
        self.tree_entries.heading("cycle", text="Cycle")
        self.tree_entries.heading("doc_type", text="Type")
        self.tree_entries.heading("date", text="Posting Date")
        self.tree_entries.heading("time", text="Time")
        self.tree_entries.heading("user", text="User")
        self.tree_entries.heading("debits", text="Total Debits")
        self.tree_entries.heading("credits", text="Total Credits")
        self.tree_entries.heading("balanced", text="Balanced")
        self.tree_entries.heading("anomaly", text="Anomaly Tag")

        self.tree_entries.column("doc_num", width=110, anchor=tk.CENTER)
        self.tree_entries.column("cycle", width=60, anchor=tk.CENTER)
        self.tree_entries.column("doc_type", width=50, anchor=tk.CENTER)
        self.tree_entries.column("date", width=90, anchor=tk.CENTER)
        self.tree_entries.column("time", width=70, anchor=tk.CENTER)
        self.tree_entries.column("user", width=90, anchor=tk.W)
        self.tree_entries.column("debits", width=100, anchor=tk.E)
        self.tree_entries.column("credits", width=100, anchor=tk.E)
        self.tree_entries.column("balanced", width=75, anchor=tk.CENTER)
        self.tree_entries.column("anomaly", width=160, anchor=tk.W)

        scroll_y1 = ttk.Scrollbar(top_frame, orient=tk.VERTICAL, command=self.tree_entries.yview)
        self.tree_entries.configure(yscrollcommand=scroll_y1.set)
        self.tree_entries.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y1.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree_entries.bind("<<TreeviewSelect>>", self._on_entry_selected)

        # Bottom Frame: Voucher Line Items Table
        bottom_frame = ttk.LabelFrame(
            paned, text="Selected Voucher Double-Entry Lines (Strict Cent-Balanced Verification)", padding=4
        )
        paned.add(bottom_frame, weight=2)

        line_cols = (
            "line_num",
            "account_code",
            "account_name",
            "dc",
            "amount",
            "posting_key",
            "entity_party",
            "line_text",
        )
        self.tree_lines = ttk.Treeview(bottom_frame, columns=line_cols, show="headings", selectmode="browse")

        self.tree_lines.heading("line_num", text="Line #")
        self.tree_lines.heading("account_code", text="GL Account")
        self.tree_lines.heading("account_name", text="Account Name")
        self.tree_lines.heading("dc", text="D/C")
        self.tree_lines.heading("amount", text="Amount (USD)")
        self.tree_lines.heading("posting_key", text="PK")
        self.tree_lines.heading("entity_party", text="Vendor / Customer / Partner")
        self.tree_lines.heading("line_text", text="Line Item Text")

        self.tree_lines.column("line_num", width=50, anchor=tk.CENTER)
        self.tree_lines.column("account_code", width=90, anchor=tk.CENTER)
        self.tree_lines.column("account_name", width=180, anchor=tk.W)
        self.tree_lines.column("dc", width=50, anchor=tk.CENTER)
        self.tree_lines.column("amount", width=110, anchor=tk.E)
        self.tree_lines.column("posting_key", width=40, anchor=tk.CENTER)
        self.tree_lines.column("entity_party", width=170, anchor=tk.W)
        self.tree_lines.column("line_text", width=220, anchor=tk.W)

        scroll_y2 = ttk.Scrollbar(bottom_frame, orient=tk.VERTICAL, command=self.tree_lines.yview)
        self.tree_lines.configure(yscrollcommand=scroll_y2.set)
        self.tree_lines.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y2.pack(side=tk.RIGHT, fill=tk.Y)

    def _clear_filters(self):
        self.filter_cycle_var.set("ALL")
        self.filter_status_var.set("ALL")
        self.search_text_var.set("")
        self._filter_entries()

    def _refresh_explorer_table(self):
        self._filter_entries()

    def _filter_entries(self):
        self.tree_entries.delete(*self.tree_entries.get_children())
        self.tree_lines.delete(*self.tree_lines.get_children())

        if not self.state.batch:
            self.lbl_explorer_count.config(text="Showing 0 entries")
            return

        cycle_filter = self.filter_cycle_var.get()
        status_filter = self.filter_status_var.get()
        search_query = self.search_text_var.get().strip().lower()

        matching_entries = []
        max_display = 250  # Keep UI responsive
        for entry in self.state.batch.entries:
            # Cycle filter
            if cycle_filter != "ALL" and entry.business_cycle != cycle_filter:
                continue

            # Status filter
            if status_filter == "Clean Only" and entry.is_anomaly:
                continue
            if status_filter == "Anomalies Only" and not entry.is_anomaly:
                continue

            # Search text across header fields and line items
            if search_query:
                line_chunks = [
                    f"{l.account_code} {l.vendor_id or ''} {l.customer_id or ''} {l.trading_partner or ''} {l.line_text or ''}"
                    for l in entry.lines
                ]
                haystack = (
                    f"{entry.document_number} {entry.entry_id} {entry.header_text} {entry.created_by} "
                    + " ".join(line_chunks)
                ).lower()
                if search_query not in haystack:
                    continue

            matching_entries.append(entry)

        # Guarantee all anomalous entries are displayed in preview before filling remainder with clean entries
        if status_filter == "ALL":
            anom_matches = [e for e in matching_entries if e.is_anomaly]
            clean_matches = [e for e in matching_entries if not e.is_anomaly]
            needed_clean = max(0, max_display - len(anom_matches))
            display_candidates = anom_matches + clean_matches[:needed_clean]
            display_candidates.sort(key=lambda e: (e.posting_date, getattr(e, "entry_time", "00:00:00") or "00:00:00"))
        else:
            display_candidates = matching_entries[:max_display]

        for entry in display_candidates:
            anom_tag = ", ".join(entry.anomaly_ids) if entry.is_anomaly else "CLEAN"
            balanced_text = "YES [PASS]" if entry.is_balanced else "NO [FAIL]"

            self.tree_entries.insert(
                "",
                tk.END,
                values=(
                    entry.document_number,
                    entry.business_cycle,
                    entry.document_type.value,
                    entry.posting_date,
                    entry.entry_time,
                    entry.created_by,
                    f"${entry.total_debits:,.2f}",
                    f"${entry.total_credits:,.2f}",
                    balanced_text,
                    anom_tag,
                ),
            )

        matching_total = len(matching_entries)
        total_total = len(self.state.batch.entries)
        anom_total = sum(1 for e in self.state.batch.entries if e.is_anomaly)
        self.lbl_explorer_count.config(
            text=f"Showing {len(display_candidates)} of {matching_total} matched (total batch: {total_total:,} entries | {anom_total} anomalies)"
        )

    def _on_entry_selected(self, event):
        selected_items = self.tree_entries.selection()
        if not selected_items:
            return

        selected_item = selected_items[0]
        values = self.tree_entries.item(selected_item, "values")
        if not values:
            return

        doc_num = values[0]
        # Fast O(1) matching entry lookup
        target_entry = self._entry_by_doc.get(doc_num)
        if not target_entry and self.state.batch:
            for e in self.state.batch.entries:
                if e.document_number == doc_num:
                    target_entry = e
                    break

        if not target_entry:
            return

        self.tree_lines.delete(*self.tree_lines.get_children())
        for line in target_entry.lines:
            party = line.vendor_id or line.customer_id or line.trading_partner or ""
            self.tree_lines.insert(
                "",
                tk.END,
                values=(
                    line.line_number,
                    line.account_code,
                    line.account_name,
                    line.debit_credit.value,
                    f"${line.amount:,.2f}",
                    line.posting_key,
                    party,
                    line.line_text,
                ),
            )

    # =========================================================================
    # TAB 3: SOX-404 FORENSIC AUDIT
    # =========================================================================
