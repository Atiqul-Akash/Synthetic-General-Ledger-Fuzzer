"""SAP-style FB08 / F.80 document reversals (stornos), negative postings, and aging helpers."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable, Optional

import numpy as np

from gl_fuzzer.models.journal import DebitCredit, DocumentType, JournalEntry, LineItem


class ReversalGenerator:
    """Generates linked SAP-style FB08/F.80 reversal documents (standard flip-side or XNEGP negative)."""

    def __init__(self, rng: Optional[np.random.Generator] = None) -> None:
        self.rng = rng if rng is not None else np.random.default_rng(42)

    def reverse_entry(
        self,
        original: JournalEntry,
        reason: str = "01",
        negative_posting: bool = False,
        reversal_date: Optional[str] = None,
    ) -> JournalEntry:
        """Create a balanced reversal document linked to `original` via STBLG/STJAH."""
        orig_dt = date.fromisoformat(original.posting_date)
        if reversal_date is None:
            offset_days = 1 if reason == "01" else 15
            rev_dt = orig_dt + timedelta(days=offset_days)
            reversal_date = rev_dt.isoformat()
        else:
            rev_dt = date.fromisoformat(reversal_date)

        rev_doc_num = f"99{int(self.rng.integers(1000000, 9999999))}"
        rev_entry_id = f"DOC_REV_{int(self.rng.integers(0, 0xFFFFFFFF)):08X}"

        rev_lines: list[LineItem] = []
        for idx, line in enumerate(original.lines, start=1):
            if negative_posting:
                dc = line.debit_credit
                amt = -line.amount
                amt_local = -line.amount_local if line.amount_local is not None else None
                amt_group = -line.amount_group if line.amount_group is not None else None
                pk = line.posting_key
            else:
                dc = DebitCredit.CREDIT if line.debit_credit == DebitCredit.DEBIT else DebitCredit.DEBIT
                amt = line.amount
                amt_local = line.amount_local
                amt_group = line.amount_group
                pk = "50" if dc == DebitCredit.CREDIT else "40"

            rev_lines.append(
                LineItem(
                    line_id=f"{rev_entry_id}-{idx:03d}",
                    entry_id=rev_entry_id,
                    line_number=idx,
                    account_code=line.account_code,
                    account_name=line.account_name,
                    debit_credit=dc,
                    amount=amt,
                    currency=line.currency,
                    posting_key=pk,
                    cost_center=line.cost_center,
                    profit_center=line.profit_center,
                    vendor_id=line.vendor_id,
                    customer_id=line.customer_id,
                    trading_partner=line.trading_partner,
                    line_text=f"Reversal of {original.document_number} ({reason})",
                    tax_code=line.tax_code,
                    amount_local=amt_local,
                    currency_local=line.currency_local,
                    amount_group=amt_group,
                    currency_group=line.currency_group,
                    exchange_rate_local=line.exchange_rate_local,
                    exchange_rate_group=line.exchange_rate_group,
                    clearing_doc=original.document_number,
                    clearing_date=reversal_date,
                )
            )

        # Link original -> reversal (mutates original's STBLG/STJAH)
        original.reversal_doc_number = rev_doc_num
        original.reversal_fiscal_year = rev_dt.year
        original.reversal_reason = reason

        return JournalEntry(
            entry_id=rev_entry_id,
            batch_id=original.batch_id,
            company_code=original.company_code,
            fiscal_year=rev_dt.year,
            fiscal_period=rev_dt.month,
            document_type=DocumentType.AB,
            document_number=rev_doc_num,
            posting_date=reversal_date,
            document_date=reversal_date,
            entry_time=original.entry_time,
            created_at=f"{reversal_date}T{original.entry_time}Z",
            created_by="AUTO_FB08_REV",
            reference=original.document_number,
            header_text=f"Storno {original.document_number} (Reason {reason})",
            business_cycle=original.business_cycle,
            lines=rev_lines,
            reversal_doc_number=original.document_number,
            reversal_fiscal_year=original.fiscal_year,
            reversal_reason=reason,
            is_negative_posting=negative_posting,
        )


def compute_aging_schedule(
    entries: Iterable[JournalEntry],
    as_of_date: str,
) -> dict[str, Decimal]:
    """Compute AR/AP open-item aging buckets (0-30, 31-60, 61-90, 90+ days) for uncleared lines."""
    ref = date.fromisoformat(as_of_date)
    buckets: dict[str, Decimal] = {
        "0-30": Decimal("0.00"),
        "31-60": Decimal("0.00"),
        "61-90": Decimal("0.00"),
        "90+": Decimal("0.00"),
    }
    for entry in entries:
        if entry.reversal_doc_number is not None:
            continue
        post_dt = date.fromisoformat(entry.posting_date)
        age = max(0, (ref - post_dt).days)
        bucket = "0-30" if age <= 30 else "31-60" if age <= 60 else "61-90" if age <= 90 else "90+"
        for line in entry.lines:
            if line.clearing_doc is None and (line.vendor_id or line.customer_id):
                buckets[bucket] += abs(line.amount)
    return buckets
