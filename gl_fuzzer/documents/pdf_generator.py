"""Pure-Python zero-dependency PDF generator for synthetic financial invoices and waybills."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from gl_fuzzer.documents.models import (
    DocumentArtifactType,
    DocumentMismatchType,
    SyntheticDocumentResult,
    SyntheticInvoiceData,
)


class MinimalPDFBuilder:
    """Zero-dependency pure-Python PDF 1.4 document composer."""

    def __init__(self):
        self.objects: list[bytes] = []

    def _add_object(self, content: bytes) -> int:
        self.objects.append(content)
        return len(self.objects)

    @staticmethod
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    @staticmethod
    def _curr_prefix(currency: str) -> str:
        c = (currency or "USD").upper()
        return "$" if c == "USD" else f"{c} "

    @staticmethod
    def _assemble_pdf(page_streams: list[bytes], output_path: Path) -> int:
        """Compiles one or more Content streams into a multi-page PDF 1.4 file."""
        # Obj 1: Catalog, Obj 2: Pages, Obj 3: Courier-Bold, Obj 4: Courier
        num_pages = len(page_streams)
        page_obj_ids = [5 + i * 2 for i in range(num_pages)]
        kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)

        objs: list[bytes] = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            f"<< /Type /Pages /Kids [{kids_str}] /Count {num_pages} >>".encode("latin1"),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >>",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
        ]

        for i, stream_data in enumerate(page_streams):
            stream_id = page_obj_ids[i] + 1
            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Contents {stream_id} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>"
            ).encode("latin1")
            stream_obj = f"<< /Length {len(stream_data)} >>\nstream\n".encode("latin1") + stream_data + b"\nendstream"
            objs.append(page_obj)
            objs.append(stream_obj)

        header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        body = bytearray(header)
        offsets = []

        for idx, obj in enumerate(objs, 1):
            offsets.append(len(body))
            body.extend(f"{idx} 0 obj\n".encode("latin1"))
            body.extend(obj)
            body.extend(b"\nendobj\n")

        xref_offset = len(body)
        body.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin1"))
        for off in offsets:
            body.extend(f"{off:010d} 00000 n \n".encode("latin1"))

        trailer = (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n").encode(
            "latin1"
        )
        body.extend(trailer)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(body)

        return len(body)

    def build_invoice_pdf(self, invoice: SyntheticInvoiceData, output_path: Path) -> int:
        """Renders standard invoice layout (with multi-page overflow pagination) into PDF 1.4."""
        _esc = self._esc
        cpfx = self._curr_prefix(invoice.currency)
        items_per_page = 24
        item_chunks = [
            invoice.items[i : i + items_per_page] for i in range(0, max(1, len(invoice.items)), items_per_page)
        ]

        page_streams: list[bytes] = []
        total_pages = len(item_chunks)

        for p_idx, chunk in enumerate(item_chunks):
            cmds: list[str] = ["BT"]
            if p_idx == 0:
                cmds.extend(
                    [
                        "/F1 18 Tf",
                        "50 740 Td",
                        f"({_esc(invoice.vendor_name.upper())}) Tj",
                        "/F2 9 Tf",
                        "0 -16 Td",
                        f"(Tax ID / EIN: {_esc(invoice.vendor_tax_id)}) Tj",
                        "0 -12 Td",
                        f"(Bank Wire Routing: {_esc(invoice.vendor_routing)} | Account: {_esc(invoice.vendor_account)}) Tj",
                        "/F1 14 Tf",
                        "340 28 Td",
                        "(COMMERCIAL INVOICE) Tj",
                        "/F2 10 Tf",
                        "0 -16 Td",
                        f"(Invoice Number: {_esc(invoice.invoice_number)}) Tj",
                        "0 -14 Td",
                        f"(Invoice Date: {_esc(invoice.invoice_date)}) Tj",
                        "0 -14 Td",
                        "(Payment Terms: Net 30 Days) Tj",
                        "/F1 11 Tf",
                        "-340 -40 Td",
                        "(BILLED TO:) Tj",
                        "/F2 10 Tf",
                        "0 -14 Td",
                        f"({_esc(invoice.customer_name)}) Tj",
                        "/F1 10 Tf",
                        "0 -30 Td",
                    ]
                )
            else:
                cmds.extend(
                    [
                        "/F1 12 Tf",
                        "50 740 Td",
                        f"(COMMERCIAL INVOICE CONT. - {_esc(invoice.invoice_number)} (Page {p_idx + 1}/{total_pages})) Tj",
                        "/F1 10 Tf",
                        "0 -28 Td",
                    ]
                )

            cmds.extend(
                [
                    "(#   Description                                      Qty    Unit Price        Total) Tj",
                    "/F2 9 Tf",
                    "0 -6 Td",
                    "(--------------------------------------------------------------------------------------------------) Tj",
                ]
            )

            for item in chunk:
                desc_pad = f"{item.description:<42}"[:42]
                u_str = f"{cpfx}{item.unit_price:.2f}"
                t_str = f"{cpfx}{item.total_price:.2f}"
                line_str = f"{item.item_no:<3} {desc_pad} {item.quantity:>4}  {u_str:>12}  {t_str:>13}"
                cmds.extend(
                    [
                        "0 -16 Td",
                        f"({_esc(line_str)}) Tj",
                    ]
                )

            if p_idx == total_pages - 1:
                sub_str = f"{cpfx}{invoice.subtotal:.2f}"
                tax_str = f"{cpfx}{invoice.tax_amount:.2f}"
                tot_str = f"{cpfx}{invoice.total_amount:.2f}"
                cmds.extend(
                    [
                        "0 -10 Td",
                        "(--------------------------------------------------------------------------------------------------) Tj",
                        "/F2 10 Tf",
                        "240 -18 Td",
                        f"(Subtotal:      {sub_str:>13}) Tj",
                        "0 -14 Td",
                        f"(Sales Tax:     {tax_str:>13}) Tj",
                        "/F1 12 Tf",
                        "0 -18 Td",
                        f"(TOTAL DUE:     {tot_str:>13} {invoice.currency}) Tj",
                        "/F2 8 Tf",
                        "-240 -50 Td",
                        "(Please remit payment according to wire instructions above. Electronic processing standard RFC-4180.) Tj",
                    ]
                )
            cmds.append("ET")
            page_streams.append("\n".join(cmds).encode("latin1", errors="replace"))

        return self._assemble_pdf(page_streams, output_path)

    def build_waybill_pdf(
        self,
        waybill_number: str,
        so_or_po_ref: str,
        material_number: str,
        quantity: Decimal,
        shipping_date: str,
        origin: str,
        destination: str,
        output_path: Path,
    ) -> int:
        """Renders a logistics Bill of Lading / Waybill document into PDF 1.4."""
        _esc = self._esc
        cmds = [
            "BT",
            "/F1 16 Tf",
            "50 740 Td",
            "(LOGISTICS DELIVERY WAYBILL / BILL OF LADING) Tj",
            "/F2 10 Tf",
            "0 -24 Td",
            f"(Waybill Document:   {_esc(waybill_number)}) Tj",
            "0 -16 Td",
            f"(Order Reference:    {_esc(so_or_po_ref)}) Tj",
            "0 -16 Td",
            f"(Dispatch Date:      {_esc(shipping_date)}) Tj",
            "0 -16 Td",
            f"(Origin Plant:       {_esc(origin)}) Tj",
            "0 -16 Td",
            f"(Destination:        {_esc(destination)}) Tj",
            "0 -24 Td",
            "(--------------------------------------------------------------------------------) Tj",
            "/F1 10 Tf",
            "0 -16 Td",
            f"(Material SKU: {_esc(material_number)}    Dispatched Qty: {quantity}) Tj",
            "/F2 9 Tf",
            "0 -24 Td",
            "(Carrier Certification: Goods inspected and loaded in sealed container.) Tj",
            "ET",
        ]
        stream_data = "\n".join(cmds).encode("latin1", errors="replace")
        return self._assemble_pdf([stream_data], output_path)


class FinancialPDFGenerator:
    """Generates synthetic financial PDFs linked directly to GL voucher datasets."""

    def __init__(self):
        self.builder = MinimalPDFBuilder()

    def generate_invoice_pdf(
        self,
        invoice_data: SyntheticInvoiceData,
        output_file: Path,
    ) -> SyntheticDocumentResult:
        """Compiles invoice metadata and writes standard PDF document to disk."""
        size_bytes = self.builder.build_invoice_pdf(invoice_data, output_file)

        is_mismatched = invoice_data.mismatch_type != DocumentMismatchType.NO_MISMATCH
        summary = invoice_data.mismatch_details or (
            "Compliant invoice document matching GL entry." if not is_mismatched else ""
        )

        return SyntheticDocumentResult(
            document_type=DocumentArtifactType.INVOICE_PDF,
            file_path=output_file,
            file_size_bytes=size_bytes,
            invoice_data=invoice_data,
            is_mismatched=is_mismatched,
            mismatch_type=invoice_data.mismatch_type,
            mismatch_summary=summary,
        )

    def generate_waybill_pdf(
        self,
        waybill_number: str,
        so_or_po_ref: str,
        material_number: str,
        quantity: Decimal,
        shipping_date: str,
        output_file: Path,
        origin: str = "PLANT-1000-US",
        destination: str = "CUST-DOCK-01",
    ) -> SyntheticDocumentResult:
        """Generates a compliant logistics Waybill / Goods Movement PDF artifact."""
        size_bytes = self.builder.build_waybill_pdf(
            waybill_number=waybill_number,
            so_or_po_ref=so_or_po_ref,
            material_number=material_number,
            quantity=quantity,
            shipping_date=shipping_date,
            origin=origin,
            destination=destination,
            output_path=output_file,
        )
        return SyntheticDocumentResult(
            document_type=DocumentArtifactType.WAYBILL_PDF,
            file_path=output_file,
            file_size_bytes=size_bytes,
            is_mismatched=False,
            mismatch_type=DocumentMismatchType.NO_MISMATCH,
            mismatch_summary=f"Waybill {waybill_number} matching {so_or_po_ref} ({material_number} x {quantity}).",
        )
