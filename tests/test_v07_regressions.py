"""Comprehensive v0.7.0 regression suite covering all bug fixes, offline web/CLI/frontier wiring, and Windows bootstrapping."""

from __future__ import annotations

import http.client
import json
import socketserver
import tempfile
import threading
import urllib.request
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

import bootstrap
import gl_fuzzer
from gl_fuzzer.anomalies.base_mutator import MutationContext
from gl_fuzzer.anomalies.pipeline import AnomalyPipeline
from gl_fuzzer.anomalies.round_tripping import CircularRoundTrippingMutator
from gl_fuzzer.cli import _load_entries_from_file
from gl_fuzzer.cli import app as cli_app
from gl_fuzzer.connectors.base import ERPConnectionConfig
from gl_fuzzer.connectors.odata_connector import ODataV4Connector
from gl_fuzzer.documents.mismatch_injector import MultimodalMismatchInjector
from gl_fuzzer.documents.models import (
    DocumentArtifactType,
    DocumentItemLine,
    DocumentMismatchType,
    SyntheticInvoiceData,
)
from gl_fuzzer.documents.pdf_generator import FinancialPDFGenerator
from gl_fuzzer.exporters.streaming_parquet import StreamingParquetExporter
from gl_fuzzer.fuzzing import (
    CoverageOracle,
    FuzzingCampaign,
    MockEnterpriseERPApplication,
    RelationalLedgerTarget,
    TargetStatus,
)
from gl_fuzzer.generators.base_engine import BaseSynthesisEngine
from gl_fuzzer.generators.distributions import BusinessCalendar
from gl_fuzzer.mdm.engine import MasterDataManager
from gl_fuzzer.mdm.models import VendorMaster
from gl_fuzzer.mdm.mutators import VendorSybilMutator
from gl_fuzzer.models.coa import ChartOfAccounts
from gl_fuzzer.models.currency import ExchangeRateProvider
from gl_fuzzer.models.journal import Batch, DebitCredit, DocumentType, JournalEntry, LineItem
from gl_fuzzer.paths import get_app_data_dir, get_asset_path
from gl_fuzzer.remediation.engine import RemediationAdvisor
from gl_fuzzer.remediation.healing_loop import HealingLoopRunner
from gl_fuzzer.subledgers.fixed_assets import (
    AssetClass,
    AssetComponent,
    DepreciationMethod,
    FixedAssetSubledger,
)
from gl_fuzzer.subledgers.fx_revaluation import ForeignCurrencyValuationEngine
from gl_fuzzer.subledgers.inventory import CostingMethod, MaterialMasterItem, WarehouseInventory
from gl_fuzzer.subledgers.order_fulfillment import SalesOrderFulfillmentEngine
from gl_fuzzer.subledgers.three_way_match import MatchResult, ThreeWayMatchingEngine
from gl_fuzzer.subledgers.treasury import (
    CovenantSuppressionMutator,
    DebtRolloverConcealment,
    FacilityType,
    HedgeIneffectivenessConcealment,
    TreasurySubledger,
)
from gl_fuzzer.tax import TaxJurisdiction, TaxLocalizationEngine
from gl_fuzzer.verification.invariants import InvariantVerifier
from gl_fuzzer.web_gui import GLWebRequestHandler


def test_version_v070():
    assert gl_fuzzer.__version__ == "0.9.2"


def test_default_coa_has_revaluation_and_qty_variance_accounts():
    coa = ChartOfAccounts.create_default()
    assert coa.get_account("31500") is not None
    assert coa.get_account("52200") is not None


def test_fuzzing_campaign_applies_mutations_and_records_weights():
    coa = ChartOfAccounts.create_default()
    target = MockEnterpriseERPApplication(coa=coa)
    camp = FuzzingCampaign(target=target, coa=coa)
    report = camp.run(iterations=3, entries_per_iteration=30)
    assert report.mutator_weights
    assert "SQL_INTEGRITY_VIOLATION" in CoverageOracle.TARGET_RULES
    assert "SQL_OPERATIONAL_CRASH" in CoverageOracle.TARGET_RULES
    # Mutations must exercise validation/bypass rules
    assert report.rule_coverage_percent > 0.0


def test_sql_target_composite_pk_and_empty_line_rejection():
    coa = ChartOfAccounts.create_default()
    sql = RelationalLedgerTarget(coa=coa)

    empty_entry = JournalEntry(
        entry_id="EMPTY_1",
        batch_id="B1",
        company_code="1000",
        fiscal_year=2026,
        document_type=DocumentType.SA,
        document_number="DOC999",
        posting_date="2026-03-01",
        document_date="2026-03-01",
        created_at="2026-03-01T10:00:00Z",
        lines=[],
    )
    res_empty = sql.execute_entry(empty_entry)
    assert res_empty.status == TargetStatus.REJECTED_VALIDATION
    assert res_empty.error_code == "SAP_F5_019"

    def _valid(cid: str, cmp_code: str) -> JournalEntry:
        return JournalEntry(
            entry_id=cid,
            batch_id="B1",
            company_code=cmp_code,
            fiscal_year=2026,
            document_type=DocumentType.SA,
            document_number="SHARED001",
            posting_date="2026-03-01",
            document_date="2026-03-01",
            created_at="2026-03-01T10:00:00Z",
            lines=[
                LineItem(
                    line_id=f"{cid}-1",
                    entry_id=cid,
                    line_number=1,
                    account_code="64000",
                    debit_credit=DebitCredit.DEBIT,
                    amount=Decimal("100.00"),
                    cost_center="CC1",
                ),
                LineItem(
                    line_id=f"{cid}-2",
                    entry_id=cid,
                    line_number=2,
                    account_code="10100",
                    debit_credit=DebitCredit.CREDIT,
                    amount=Decimal("100.00"),
                ),
            ],
        )

    assert sql.execute_entry(_valid("E_A", "1000")).status == TargetStatus.ACCEPTED
    # Same document_number in company 2000 must succeed under composite PK (company_code, fiscal_year, document_number)
    assert sql.execute_entry(_valid("E_B", "2000")).status == TargetStatus.ACCEPTED


def test_three_way_match_zero_line_and_variance_precision():
    inv = WarehouseInventory.create_default()
    twm = ThreeWayMatchingEngine(inventory=inv)
    po = twm.create_purchase_order("VEND_100", "MAT-1001", Decimal("10"))
    gr, _ = twm.post_goods_receipt(po, Decimal("10"))
    # Even a tiny $0.01/unit price delta must post PPV (52100) without dropping AP balance
    ir, re_entry, match_status = twm.post_invoice_receipt(po, gr, Decimal("10"), po.po_unit_price + Decimal("0.01"))
    assert re_entry.is_balanced
    assert match_status == MatchResult.PRICE_VARIANCE
    assert any(l.account_code == "52100" for l in re_entry.lines)
    assert [l.line_number for l in re_entry.lines] == list(range(1, len(re_entry.lines) + 1))

    # Phantom invoice with zero GR must NOT emit $0.00 GR/IR clearing line
    po2 = twm.create_purchase_order("VEND_100", "MAT-1001", Decimal("5"))
    _, phantom_re, phantom_status = twm.post_invoice_receipt(
        po2, gr=None, invoiced_qty=Decimal("5"), invoiced_unit_price=po2.po_unit_price
    )
    assert phantom_status == MatchResult.PHANTOM_INVOICE
    assert phantom_re.is_balanced
    assert all(l.amount > Decimal("0.00") for l in phantom_re.lines)


def test_inventory_standard_cost_and_fifo_lots():
    inv = WarehouseInventory()
    inv.register_material(
        MaterialMasterItem(
            material_number="MAT-STD",
            description="Standard Cost Widget",
            moving_avg_price=Decimal("25.00"),
            standard_price=Decimal("25.00"),
            costing_method=CostingMethod.STANDARD_COST,
        )
    )
    inv.receive_goods("MAT-STD", Decimal("10"), Decimal("30.00"))
    assert inv.materials["MAT-STD"].moving_avg_price == Decimal("25.00")

    inv.register_material(
        MaterialMasterItem(
            material_number="MAT-FIFO",
            description="FIFO Part",
            moving_avg_price=Decimal("10.00"),
            standard_price=Decimal("10.00"),
            costing_method=CostingMethod.FIFO,
        )
    )
    inv.receive_goods("MAT-FIFO", Decimal("10"), Decimal("10.00"))
    inv.receive_goods("MAT-FIFO", Decimal("10"), Decimal("20.00"))
    assert len(inv.materials["MAT-FIFO"].fifo_layers) == 2
    mvt = inv.issue_goods("MAT-FIFO", Decimal("12"))
    # First 10 @ 10.00 + next 2 @ 20.00 = 140.00 total COGS
    assert mvt.total_valuation == Decimal("140.00")
    assert len(inv.materials["MAT-FIFO"].fifo_layers) == 1
    assert inv.materials["MAT-FIFO"].fifo_layers[0].quantity == Decimal("8")


def test_fixed_assets_component_ddb_and_oci_accounts():
    sub = FixedAssetSubledger()
    asset, _ = sub.register_asset(
        description="ROU Factory Line",
        cost=Decimal("120000.00"),
        useful_life_months=60,
        capitalization_date="2026-01-01",
        asset_class=AssetClass.ROU_LEASE,
        depreciation_method=DepreciationMethod.COMPONENT,
        components=[
            AssetComponent(
                component_id="COMP_DDB",
                description="High-Wear Spindle",
                cost=Decimal("60000.00"),
                useful_life_months=60,
                depreciation_method=DepreciationMethod.DOUBLE_DECLINING,
            ),
            AssetComponent(
                component_id="COMP_SL",
                description="Frame",
                cost=Decimal("60000.00"),
                useful_life_months=60,
                depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            ),
        ],
    )
    dep = sub.calculate_monthly_depreciation(asset.asset_id, "2026-01-31")
    # COMP_DDB = 60000*(2/60) = 2000; COMP_SL = 60000/60 = 1000 -> total 3000 (not 2000)
    assert dep is not None and dep.total_debits == Decimal("3000.00")

    rev = sub.revalue_asset(asset.asset_id, Decimal("130000.00"), "2026-06-30")
    assert rev is not None and rev.is_balanced
    assert any(l.account_code == "17100" for l in rev.lines)
    assert any(l.account_code == "31500" for l in rev.lines)


def test_treasury_mutators_fiscal_period_and_fx_reval_non_usd():
    ts = TreasurySubledger()
    fac, _ = ts.issue_facility(
        "FAC-1",
        FacilityType.TERM_LOAN,
        Decimal("100000"),
        Decimal("100000"),
        Decimal("0.05"),
        36,
        "2026-01-01",
        "2029-01-01",
    )
    e_cov = CovenantSuppressionMutator.mutate(ts, fac.facility_id, Decimal("10000"), "2027-08-15")
    e_hdg = HedgeIneffectivenessConcealment.mutate(ts, "IRS-1", Decimal("5000"), "2027-08-15")
    e_rol = DebtRolloverConcealment.mutate(ts, fac.facility_id, "2027-08-15")
    for e in (e_cov, e_hdg, e_rol):
        assert e is not None
        assert (e.fiscal_year, e.fiscal_period) == (2027, 8)

    fx_prov = ExchangeRateProvider(seed=42)
    fcv = ForeignCurrencyValuationEngine(fx_provider=fx_prov, base_currency="EUR", seed=42)
    re_entry = JournalEntry(
        entry_id="RE_FX_1",
        batch_id="B1",
        company_code="2000",
        document_type=DocumentType.RE,
        document_number="5100000099",
        posting_date="2026-03-10",
        document_date="2026-03-10",
        created_at="2026-03-10T10:00:00Z",
        lines=[
            LineItem(
                line_id="L1",
                entry_id="RE_FX_1",
                line_number=1,
                account_code="14000",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("1000.00"),
                currency="USD",
                currency_local="EUR",
                exchange_rate_local=Decimal("0.920000"),
                amount_local=Decimal("920.00"),
            ),
            LineItem(
                line_id="L2",
                entry_id="RE_FX_1",
                line_number=2,
                account_code="20000",
                debit_credit=DebitCredit.CREDIT,
                amount=Decimal("1000.00"),
                currency="USD",
                currency_local="EUR",
                exchange_rate_local=Decimal("0.920000"),
                amount_local=Decimal("920.00"),
                vendor_id="V1",
            ),
        ],
    )
    items = fcv.extract_open_foreign_items(Batch(batch_id="B1", created_at="2026-03-10T10:00:00Z", entries=[re_entry]))
    assert len(items) == 1
    res = fcv.evaluate_item(items[0], date(2026, 6, 30))
    # USD->EUR rate is != 1.0 identity rate
    assert res.closing_rate != Decimal("1.000000")


def test_tax_engine_in_gst_multiline_and_three_currency_triad():
    assert TaxJurisdiction.from_code("IN") == TaxJurisdiction.IN_GST
    eng = TaxLocalizationEngine(default_jurisdiction=TaxJurisdiction.IN_GST)
    entry = JournalEntry(
        entry_id="MULTI_TAX_1",
        batch_id="B1",
        company_code="1000",
        document_type=DocumentType.KR,
        document_number="KR_MULTI_1",
        posting_date="2026-05-10",
        document_date="2026-05-10",
        created_at="2026-05-10T10:00:00Z",
        lines=[
            LineItem(
                line_id="L1",
                entry_id="MULTI_TAX_1",
                line_number=1,
                account_code="62000",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("60.00"),
                currency="EUR",
                exchange_rate_local=Decimal("0.850000"),
                exchange_rate_group=Decimal("1.100000"),
                amount_local=Decimal("51.00"),
                amount_group=Decimal("66.00"),
            ),
            LineItem(
                line_id="L2",
                entry_id="MULTI_TAX_1",
                line_number=2,
                account_code="64000",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("40.00"),
                currency="EUR",
                exchange_rate_local=Decimal("0.850000"),
                exchange_rate_group=Decimal("1.100000"),
                amount_local=Decimal("34.00"),
                amount_group=Decimal("44.00"),
            ),
            LineItem(
                line_id="L3",
                entry_id="MULTI_TAX_1",
                line_number=3,
                account_code="20000",
                debit_credit=DebitCredit.CREDIT,
                amount=Decimal("100.00"),
                currency="EUR",
                exchange_rate_local=Decimal("0.850000"),
                exchange_rate_group=Decimal("1.100000"),
                amount_local=Decimal("85.00"),
                amount_group=Decimal("110.00"),
            ),
        ],
    )
    updated = eng.apply_tax_to_entry(entry, jurisdiction=TaxJurisdiction.IN_GST, is_purchase=True)
    # 18% of (60 + 40) = 18.00; total AP = 118.00
    assert updated.is_balanced is True
    assert updated.is_balanced_local is True
    assert updated.is_balanced_group is True
    assert updated.total_debits == Decimal("118.00")
    tax_line = updated.lines[-1]
    assert tax_line.amount == Decimal("18.00")
    assert tax_line.amount_group == Decimal("19.80")

    # Tax return period filtering + 22300 support + exclude 61xxx/65xxx
    payroll = JournalEntry(
        entry_id="PAY_61",
        batch_id="B1",
        company_code="1000",
        document_number="PAY1",
        posting_date="2026-05-12",
        document_date="2026-05-12",
        created_at="2026-05-12T00:00:00Z",
        lines=[
            LineItem(
                line_id="P1",
                entry_id="PAY_61",
                line_number=1,
                account_code="61000",
                debit_credit=DebitCredit.DEBIT,
                amount=Decimal("9000.00"),
            ),
            LineItem(
                line_id="P2",
                entry_id="PAY_61",
                line_number=2,
                account_code="10100",
                debit_credit=DebitCredit.CREDIT,
                amount=Decimal("9000.00"),
            ),
        ],
    )
    out_of_period = updated.model_copy(deep=True)
    out_of_period.posting_date = "2026-11-10"
    ret = eng.generate_tax_return([updated, payroll, out_of_period], TaxJurisdiction.IN_GST, "2026-Q2")
    assert ret.entries_count == 1
    assert ret.taxable_purchases == Decimal("100.00")
    assert ret.input_tax_deductible == Decimal("18.00")


def test_base_engine_with_subledgers_large_batch_replenishes():
    coa = ChartOfAccounts.create_default()
    inv = WarehouseInventory.create_default()
    twm = ThreeWayMatchingEngine(inventory=inv, coa=coa)
    sfe = SalesOrderFulfillmentEngine(inventory=inv, coa=coa)
    engine = BaseSynthesisEngine(coa=coa, seed=77, inventory=inv, three_way_match=twm, sales_fulfillment=sfe)
    batch = engine.generate_batch(target_entry_count=150)
    assert len(batch.entries) == 150
    rep = InvariantVerifier.verify_batch(batch)
    assert rep.is_globally_balanced
    assert rep.unbalanced_entries_count == 0


def test_streaming_parquet_and_cli_loader_roundtrip(tmp_path: Path):
    engine = BaseSynthesisEngine(seed=42)
    batch = engine.generate_batch(target_entry_count=20)
    for l in batch.entries[0].lines:
        l.amount_local = l.amount * Decimal("2")
        l.currency_local = "CAD"
        l.amount_group = l.amount * Decimal("3")
        l.currency_group = "EUR"
        l.segment = "SEG_NA"
    out_pq = tmp_path / "stream.parquet"
    with StreamingParquetExporter(out_pq, is_acdoca=False) as exp:
        exp.append_entries(batch.entries)
    loaded = _load_entries_from_file(out_pq)
    assert len(loaded) == len(batch.entries)
    assert loaded[0].lines[0].amount_local == batch.entries[0].lines[0].amount * Decimal("2")
    assert loaded[0].lines[0].segment == "SEG_NA"


def test_round_trip_arbitrary_n_entities_and_anomaly_calibration():
    coa = ChartOfAccounts.create_default()
    cal = BusinessCalendar()
    import numpy as np

    ctx = MutationContext(coa=coa, calendar=cal, rng=np.random.default_rng(1))
    batch = BaseSynthesisEngine(coa=coa, seed=1).generate_batch(target_entry_count=40)

    mut = CircularRoundTrippingMutator(entities=["1000", "2000", "3000", "4000"])
    recs = mut.mutate(batch, ctx, injection_rate=0.20)
    assert recs and len(recs[0].parameters["cycle_path"]) == 5
    assert recs[0].parameters["hop_count"] == 4
    assert len(recs[0].affected_entry_ids) == 8

    small_batch = BaseSynthesisEngine(coa=coa, seed=5).generate_batch(target_entry_count=50)
    recs_small = AnomalyPipeline(coa=coa, seed=5).inject_anomalies(small_batch, overall_anomaly_rate=0.02)
    anom_entries = sum(1 for e in small_batch.entries if e.is_anomaly)
    assert anom_entries <= 6
    assert len(recs_small) >= 1


def test_mdm_documents_remediation_connectors():
    # Sybil suffix collision check
    v = VendorMaster(
        vendor_id="V_TST",
        name="Precision Tooling & Equipment Inc",
        tax_id="12-3456789",
        bank_routing_number="021000021",
        bank_account_number="123456789",
    )
    syb, _ = VendorSybilMutator.mutate(v)
    assert syb.name != v.name

    mdm = MasterDataManager.create_default(seed=42)
    mdm.tamper_vendor_bank("VEND_002", tamper_date="2026-06-01")
    scr = mdm.screen_mdm_anomalies()
    assert scr["bank_tamperings_found"] >= 1
    assert scr["policy_drifts_found"] >= 1
    assert scr["findings"]

    # Multimodal docs (GHOST_LINE_ITEM, POST_DATED_SIGNATURE, Waybill, multi-page)
    entry = BaseSynthesisEngine(seed=10).generate_batch(target_entry_count=5).entries[0]
    with tempfile.TemporaryDirectory() as tmp:
        inj = MultimodalMismatchInjector(seed=10)
        res_g, e_g = inj.generate_invoice_for_entry(
            entry.model_copy(deep=True), Path(tmp) / "ghost.pdf", DocumentMismatchType.GHOST_LINE_ITEM
        )
        assert res_g.is_mismatched and "GHOST_LINE_ITEM" in e_g.anomaly_ids
        res_p, e_p = inj.generate_invoice_for_entry(
            entry.model_copy(deep=True), Path(tmp) / "post.pdf", DocumentMismatchType.POST_DATED_SIGNATURE
        )
        assert res_p.is_mismatched and "POST_DATED_SIGNATURE" in e_p.anomaly_ids
        wb_res = FinancialPDFGenerator().generate_waybill_pdf(
            "WB-1", "SO-1", "MAT-1", Decimal("10"), "2026-04-01", Path(tmp) / "wb.pdf"
        )
        assert wb_res.document_type == DocumentArtifactType.WAYBILL_PDF and wb_res.file_path.exists()
        # Multi-page (>24 line items)
        items = [
            DocumentItemLine(
                item_no=i + 1,
                description=f"Item {i + 1}",
                quantity=Decimal("1"),
                unit_price=Decimal("10"),
                total_price=Decimal("10"),
            )
            for i in range(30)
        ]
        inv_multi = SyntheticInvoiceData(
            invoice_number="INV-MP",
            invoice_date="2026-05-01",
            vendor_name="V",
            vendor_tax_id="1",
            vendor_routing="1",
            vendor_account="1",
            customer_name="C",
            currency="EUR",
            items=items,
            subtotal=Decimal("300"),
            total_amount=Decimal("300"),
        )
        mp_path = Path(tmp) / "multi.pdf"
        FinancialPDFGenerator().generate_invoice_pdf(inv_multi, mp_path)
        assert b"/Count 2" in mp_path.read_bytes()

    # Remediation SQLite trigger works end-to-end
    patch_shrink = RemediationAdvisor.advise_for_finding(
        {"finding_type": "INVENTORY_SHRINKAGE_CONCEALMENT", "description": "shrinkage"}
    )
    assert HealingLoopRunner.verify_patch(patch_shrink).is_healed is True

    # OData unreachable fallback stays safe
    odata = ODataV4Connector(ERPConnectionConfig(host="192.0.2.1", port=8000))
    assert odata.connect() is True and odata.test_connection()["mode"] == "odata_v4_sandbox"


def test_offline_web_gui_http_endpoints_and_security(tmp_path: Path):
    from gl_fuzzer import web_gui

    orig_out = web_gui.state.output_dir
    try:
        web_gui.state.output_dir = tmp_path
        web_gui.state.generate(
            count=40,
            anomaly_rate=0.05,
            seed=42,
            enable_wht=True,
            tax_jurisdiction="IN_GST",
            multi_currency=True,
            fagl_fcv=True,
        )

        class _SilentServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
            allow_reuse_address = True

        server = _SilentServer(("127.0.0.1", 0), GLWebRequestHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                html = r.read().decode("utf-8")
                assert r.status == 200
                assert "cdn.tailwindcss.com" not in html
                assert "cdn.jsdelivr.net" not in html
                assert "/static/app.css" in html
                assert "/static/charts.js" in html

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/static/app.css", timeout=5) as r:
                assert r.status == 200 and "text/css" in r.headers.get("Content-Type", "")

            # Path traversal must be rejected (404)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/download/..%2F..%2Fpyproject.toml")
            resp = conn.getresponse()
            assert resp.status == 404
            conn.close()

            # Test new v0.7 frontier HTTP endpoints
            for endpoint, body in [
                ("/api/remediate-verify", {"rule_name": "INVENTORY_SHRINKAGE_CONCEALMENT"}),
                ("/api/subledger-assets", {"method": "COMPONENT", "inject_zombie": True}),
                ("/api/subledger-treasury", {"inject_breach": True}),
                ("/api/ml-generate", {"model_type": "gaussian_copula", "samples": 10}),
                ("/api/erp-export", {"erp_format": "workday"}),
                ("/api/dlt-notarize", {"driver": "evm"}),
                ("/api/documents", {"mismatch": "GHOST_LINE_ITEM", "doc_kind": "INVOICE_PDF"}),
            ]:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}{endpoint}",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10) as r:
                    data = json.loads(r.read().decode("utf-8"))
                    assert r.status == 200 and "error" not in data
        finally:
            server.shutdown()
            server.server_close()
    finally:
        web_gui.state.output_dir = orig_out


def test_cli_v07_commands(tmp_path: Path):
    runner = CliRunner()
    res_fcv = runner.invoke(cli_app, ["fagl-fcv", "--out-dir", str(tmp_path / "fcv")])
    assert res_fcv.exit_code == 0
    assert (tmp_path / "fcv" / "fcv_feed.parquet").exists()

    for args in [
        ["apt-campaign", "--out-dir", str(tmp_path / "apt")],
        ["mdm-audit"],
        ["remediate", "--finding-type", "INVENTORY_SHRINKAGE_CONCEALMENT"],
        ["subledger-assets", "--method", "COMPONENT", "--zombie"],
        ["subledger-treasury", "--breach"],
        ["generate-docs", "--mismatch", "POST_DATED_SIGNATURE", "--out-dir", str(tmp_path / "docs")],
    ]:
        res = runner.invoke(cli_app, args)
        assert res.exit_code == 0, f"CLI failed for {args}: {res.output}"


def test_bootstrap_and_frozen_path_helpers():
    assert bootstrap.is_windows_store_stub(r"C:\Users\Demo\AppData\Local\Microsoft\WindowsApps\python.exe") is True
    assert bootstrap.is_windows_store_stub(r"C:\Python312\python.exe") is False
    py = bootstrap.find_working_python(Path(__file__).resolve().parent.parent, require_deps=True)
    assert py is not None and not bootstrap.is_windows_store_stub(py)

    assert get_asset_path("app.css").exists()
    assert get_asset_path("charts.js").exists()
    with patch("gl_fuzzer.paths._is_writable_dir", side_effect=[False, True]):
        d = get_app_data_dir("out")
        assert d.exists()
