"""Modern, user-friendly local Web GUI for the Synthetic General Ledger Fuzzer."""

from __future__ import annotations

import threading
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from gl_fuzzer.anomalies.anomalous_pairings import AnomalousPairingsMutator
from gl_fuzzer.anomalies.benford_skew import BenfordSkewMutator
from gl_fuzzer.anomalies.ghost_entries import GhostEntriesMutator
from gl_fuzzer.anomalies.pipeline import AnomalyPipeline
from gl_fuzzer.anomalies.round_tripping import CircularRoundTrippingMutator
from gl_fuzzer.anomalies.smurfing import SmurfingMutator
from gl_fuzzer.exporters.acdoca_exporter import SAPACDOCAExporter
from gl_fuzzer.exporters.csv_exporter import CSVGLExporter
from gl_fuzzer.exporters.manifest_exporter import ManifestExporter
from gl_fuzzer.exporters.parquet_exporter import ParquetGLExporter
from gl_fuzzer.exporters.sap_bseg_exporter import SAPBSEGExporter
from gl_fuzzer.generators.base_engine import BaseSynthesisEngine
from gl_fuzzer.models.coa import ChartOfAccounts
from gl_fuzzer.models.journal import Batch, DocumentType
from gl_fuzzer.models.manifest import AnomalyRecord, GroundTruthManifest
from gl_fuzzer.paths import get_app_data_dir
from gl_fuzzer.verification.audit_metrics import ForensicAuditEvaluator
from gl_fuzzer.verification.invariants import InvariantVerifier


class GLAppState:
    """Singleton state storing current generated batch, manifest, and export files."""

    def __init__(self):
        self._lock = threading.RLock()
        self.batch: Batch | None = None
        self.manifest: GroundTruthManifest | None = None
        self.anomaly_records: list[AnomalyRecord] = []
        self.output_dir: Path = get_app_data_dir("web_gui_output")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.exported_files: dict[str, Path] = {}

    def generate(
        self,
        count: int = 1000,
        anomaly_rate: float = 0.05,
        seed: int | None = 42,
        enabled_anomalies: dict[str, bool] | None = None,
        tax_jurisdiction: str | None = None,
        enable_wht: bool = False,
        enable_subledgers: bool = False,
        multi_currency: bool = False,
        seasonality: bool = False,
        fagl_fcv: bool = False,
    ) -> dict[str, Any]:
        """Synthesizes a new batch, fuzzes it, verifies invariants, and writes exports."""
        with self._lock:
            coa = ChartOfAccounts.create_default()

            tax_eng = None
            if tax_jurisdiction:
                from gl_fuzzer.tax import TaxJurisdiction, TaxLocalizationEngine

                jur_enum = TaxJurisdiction.from_code(tax_jurisdiction)
                tax_eng = TaxLocalizationEngine(default_jurisdiction=jur_enum)

            inv = None
            twm = None
            sfe = None
            if enable_subledgers:
                from gl_fuzzer.subledgers import SalesOrderFulfillmentEngine, ThreeWayMatchingEngine, WarehouseInventory

                inv = WarehouseInventory.create_default()
                twm = ThreeWayMatchingEngine(inventory=inv, coa=coa)
                sfe = SalesOrderFulfillmentEngine(inventory=inv, coa=coa)

            engine = BaseSynthesisEngine(
                coa=coa,
                seed=seed,
                tax_engine=tax_eng,
                inventory=inv,
                three_way_match=twm,
                sales_fulfillment=sfe,
            )

            batch_id = f"WEB_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
            self.batch = engine.generate_batch(batch_id=batch_id, target_entry_count=count)

            enabled = enabled_anomalies or {
                "smurfing": True,
                "ghost": True,
                "benford": True,
                "pairings": True,
                "round_trip": True,
            }

            active_mutators = []
            if enabled.get("smurfing", True):
                active_mutators.append(SmurfingMutator())
            if enabled.get("ghost", True):
                active_mutators.append(GhostEntriesMutator())
            if enabled.get("benford", True):
                active_mutators.append(BenfordSkewMutator())
            if enabled.get("pairings", True):
                active_mutators.append(AnomalousPairingsMutator())
            if enabled.get("round_trip", True):
                active_mutators.append(CircularRoundTrippingMutator())

            pipeline = AnomalyPipeline(coa=coa, mutators=active_mutators, seed=seed)
            self.anomaly_records = pipeline.inject_anomalies(self.batch, overall_anomaly_rate=anomaly_rate)

            if enable_wht:
                from gl_fuzzer.tax.withholding import WithholdingTaxEngine

                wht_eng = WithholdingTaxEngine()
                for e in self.batch.entries:
                    if e.document_type == DocumentType.KZ:
                        wht_eng.apply_wht_to_payment_entry(e)

            chunk_helper = None
            if multi_currency or seasonality:
                from gl_fuzzer.generators.streaming_engine import ChunkedSynthesisEngine

                chunk_helper = ChunkedSynthesisEngine(
                    coa=coa,
                    seed=seed,
                    multi_currency=bool(multi_currency),
                    macro_seasonality=bool(seasonality),
                )
                chunk_helper._apply_multi_currency_and_seasonality(self.batch.entries)

            if fagl_fcv:
                from datetime import date as _date

                from gl_fuzzer.models.currency import ExchangeRateProvider
                from gl_fuzzer.subledgers.fx_revaluation import ForeignCurrencyValuationEngine

                fx_prov = getattr(chunk_helper, "fx_provider", None) or ExchangeRateProvider(seed=seed)
                fcv_eng = ForeignCurrencyValuationEngine(coa=coa, fx_provider=fx_prov, base_currency="USD", seed=seed)
                val_date = _date(2026, 12, 31)
                open_items = fcv_eng.extract_open_foreign_items(self.batch)
                if open_items:
                    eval_results = [fcv_eng.evaluate_item(it, val_date) for it in open_items]
                    adj_entry = fcv_eng.create_revaluation_entry(self.batch.batch_id, eval_results, val_date)
                    if adj_entry:
                        self.batch.entries.append(adj_entry)
                        rev_entry = fcv_eng.create_reversal_entry(adj_entry)
                        if rev_entry:
                            self.batch.entries.append(rev_entry)
                else:
                    self.batch.entries.extend(
                        fcv_eng.generate_synthetic_fcv_run(
                            batch_id=self.batch.batch_id, company_code="1000", post_auto_reversal=True
                        )
                    )

            # Sort all batch entries chronologically for realistic general ledger posting order
            self.batch.entries.sort(key=lambda e: (e.posting_date, e.entry_time))

            # Invariant Verification
            inv_report = InvariantVerifier.verify_batch(self.batch)

            anom_entry_ids = set()
            for r in self.anomaly_records:
                anom_entry_ids.update(r.affected_entry_ids)

            anom_breakdown = dict(Counter(rec.anomaly_type.value for rec in self.anomaly_records))

            self.manifest = GroundTruthManifest(
                dataset_id=batch_id,
                generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                seed=seed,
                total_batches=1,
                total_entries=len(self.batch.entries),
                total_lines=self.batch.total_line_count,
                clean_entries_count=len(self.batch.entries) - len(anom_entry_ids),
                anomalous_entries_count=len(anom_entry_ids),
                anomaly_rate=round(len(anom_entry_ids) / len(self.batch.entries), 4) if self.batch.entries else 0.0,
                anomaly_breakdown=anom_breakdown,
                anomalies=self.anomaly_records,
            )

            # Auto-export files for instant download
            p_path = self.output_dir / "gl_feed.parquet"
            _, p_hash = ParquetGLExporter.export(self.batch.entries, p_path)
            self.manifest.dataset_sha256 = p_hash
            self.exported_files["gl_feed.parquet"] = p_path

            c_path = self.output_dir / "gl_feed.csv"
            CSVGLExporter.export(self.batch.entries, c_path)
            self.exported_files["gl_feed.csv"] = c_path

            sap_results = SAPBSEGExporter.export(self.batch.entries, self.output_dir / "sap")
            self.exported_files["SAP_BKPF.csv"] = sap_results["BKPF"][0]
            self.exported_files["SAP_BSEG.csv"] = sap_results["BSEG"][0]

            # Export SAP S/4HANA ACDOCA Universal Journal
            acdoca_p_path = self.output_dir / "acdoca_feed.parquet"
            SAPACDOCAExporter.export_parquet(self.batch.entries, acdoca_p_path)
            self.exported_files["acdoca_feed.parquet"] = acdoca_p_path

            acdoca_c_path = self.output_dir / "acdoca_feed.csv"
            SAPACDOCAExporter.export_csv(self.batch.entries, acdoca_c_path)
            self.exported_files["acdoca_feed.csv"] = acdoca_c_path

            m_path = self.output_dir / "ground_truth_manifest.json"
            ManifestExporter.export_json(self.manifest, m_path)
            self.exported_files["ground_truth_manifest.json"] = m_path

            return self.get_summary(inv_report)

    def get_summary(self, inv_report: Any | None = None) -> dict[str, Any]:
        """Returns JSON summary of current generation."""
        with self._lock:
            if not self.batch or not self.manifest:
                return {"status": "EMPTY"}

            if inv_report is None:
                inv_report = InvariantVerifier.verify_batch(self.batch)

            # Sample transactions for preview table (up to 500 entries, ensuring all anomalies are included)
            if len(self.batch.entries) <= 500:
                preview_source = self.batch.entries
            else:
                anom_entries = [e for e in self.batch.entries if e.is_anomaly]
                clean_entries = [e for e in self.batch.entries if not e.is_anomaly]
                needed_clean = max(0, 500 - len(anom_entries))
                preview_source = anom_entries + clean_entries[:needed_clean]
                preview_source.sort(key=lambda x: (x.posting_date, x.entry_time))

            sample_entries = []
            for e in preview_source:
                lines_data = []
                for l in e.lines:
                    lines_data.append(
                        {
                            "line_id": l.line_id,
                            "line_number": l.line_number,
                            "account_code": l.account_code,
                            "account_name": l.account_name,
                            "debit_credit": l.debit_credit.value,
                            "amount": f"{l.amount:.2f}",
                            "posting_key": l.posting_key,
                            "vendor_id": l.vendor_id or "",
                            "customer_id": l.customer_id or "",
                            "trading_partner": l.trading_partner or "",
                            "cost_center": l.cost_center or "",
                            "line_text": l.line_text,
                        }
                    )

                sample_entries.append(
                    {
                        "entry_id": e.entry_id,
                        "document_number": e.document_number,
                        "company_code": e.company_code,
                        "document_type": e.document_type.value,
                        "posting_date": e.posting_date,
                        "entry_time": e.entry_time,
                        "created_by": e.created_by,
                        "business_cycle": e.business_cycle,
                        "header_text": e.header_text,
                        "total_debits": f"{e.total_debits:.2f}",
                        "total_credits": f"{e.total_credits:.2f}",
                        "is_balanced": e.is_balanced,
                        "is_anomaly": e.is_anomaly,
                        "anomaly_ids": e.anomaly_ids,
                        "lines": lines_data,
                    }
                )

            return {
                "status": "READY",
                "batch_id": self.batch.batch_id,
                "total_entries": len(self.batch.entries),
                "total_lines": self.batch.total_line_count,
                "total_debits": f"{self.batch.total_debits:.2f}",
                "total_credits": f"{self.batch.total_credits:.2f}",
                "is_globally_balanced": inv_report.is_globally_balanced,
                "balance_delta": f"{self.batch.total_debits - self.batch.total_credits:.2f}",
                "clean_entries_count": self.manifest.clean_entries_count,
                "anomalous_entries_count": self.manifest.anomalous_entries_count,
                "anomaly_rate": self.manifest.anomaly_rate,
                "anomaly_breakdown": self.manifest.anomaly_breakdown,
                "sample_entries": sample_entries,
                "dataset_sha256": self.manifest.dataset_sha256,
            }

    def run_audit(self) -> dict[str, Any]:
        """Runs the 5 SOX 404 audit screening tests on current batch."""
        with self._lock:
            if not self.batch:
                return {"error": "No dataset generated yet"}

            benford = ForensicAuditEvaluator.evaluate_benford_compliance(self.batch.entries)
            doa = ForensicAuditEvaluator.detect_doa_split_clusters(self.batch.entries)
            off_hours = ForensicAuditEvaluator.detect_off_hours_and_ghost_entries(self.batch.entries)
            pairings = ForensicAuditEvaluator.detect_anomalous_pairings(self.batch.entries)
            ic = ForensicAuditEvaluator.detect_intercompany_cycles(self.batch.entries)

            return {
                "benford": benford,
                "doa": doa,
                "off_hours": off_hours,
                "pairings": pairings,
                "intercompany": ic,
            }

    def run_fuzzing_campaign(self, iterations: int = 3, count: int = 50, target: str = "mock") -> dict[str, Any]:
        """Runs dynamic security fuzzing feedback loop against target."""
        with self._lock:
            from gl_fuzzer.fuzzing import FuzzingCampaign, MockEnterpriseERPApplication, RelationalLedgerTarget

            coa = ChartOfAccounts.create_default()
            t = RelationalLedgerTarget(coa=coa) if target == "sqlite" else MockEnterpriseERPApplication(coa=coa)
            camp = FuzzingCampaign(target=t, coa=coa)
            report = camp.run(iterations=iterations, entries_per_iteration=count)
            return report.model_dump(mode="json")

    def run_tax_report(self, jurisdiction: str = "EU_DE", period: str = "2026-Q1") -> dict[str, Any]:
        """Runs tax return generation on current dataset."""
        with self._lock:
            from gl_fuzzer.tax import TaxJurisdiction, TaxLocalizationEngine

            if not self.batch or not self.batch.entries:
                return {"error": "No dataset generated yet"}
            jur_enum = TaxJurisdiction.from_code(jurisdiction)
            eng = TaxLocalizationEngine(default_jurisdiction=jur_enum)
            res = eng.generate_tax_return(self.batch.entries, jurisdiction=jur_enum, period_str=period)
            return res.model_dump(mode="json")

    def run_apt_campaign(
        self, campaign_type: str = "INVENTORY_MAP_CREEP_AND_OBSOLESCENCE", seed: int = 42
    ) -> dict[str, Any]:
        """Generates a multi-quarter APT adversarial narrative campaign."""
        with self._lock:
            from gl_fuzzer.campaigns import APTCampaignType, APTNarrativeOrchestrator

            coa = ChartOfAccounts.create_default()
            orch = APTNarrativeOrchestrator(coa=coa, seed=seed)
            try:
                ctype = APTCampaignType(campaign_type)
            except ValueError:
                ctype = APTCampaignType.INVENTORY_MAP_CREEP_AND_OBSOLESCENCE
            record, entries = orch.orchestrate_campaign(campaign_type=ctype)
            res = record.model_dump(mode="json")
            res["vouchers_count"] = len(entries)
            return res

    def run_mdm_audit(self, seed: int = 42, inject_anomalies: bool = True) -> dict[str, Any]:
        """Executes deep Master Data screening across vendors, customers, and employees."""
        with self._lock:
            from gl_fuzzer.mdm import MasterDataManager

            mdm = MasterDataManager.create_default(seed=seed)
            if inject_anomalies:
                mdm.inject_sybil_vendor("VEND_001")
                mdm.tamper_vendor_bank("VEND_002", tamper_date="2026-05-01")
                mdm.inject_employee_collusion("EMP_001")
            screening = mdm.screen_mdm_anomalies()
            findings_count = (
                screening.get("sybil_duplicates_found", 0)
                + screening.get("collusions_found", 0)
                + screening.get("bank_tamperings_found", 0)
                + screening.get("policy_drifts_found", 0)
            )
            return {
                "total_findings": findings_count,
                "screening": screening,
                "vendor_count": len(mdm.vendors),
                "customer_count": len(mdm.customers),
                "employee_count": len(mdm.employees),
            }

    def generate_remediation(self, rule_name: str = "RULE_WHT_EVASION") -> dict[str, Any]:
        """Generates automated remediation patches (SAP GGB0, ABAP BAdI, SQL, SOX controls)."""
        with self._lock:
            from gl_fuzzer.remediation import RemediationAdvisor

            patch = RemediationAdvisor.advise_for_finding(
                {
                    "finding_type": rule_name,
                    "description": f"Audit vulnerability detected for {rule_name}",
                }
            )
            return patch.model_dump(mode="json")

    def run_agent_dialogue(
        self,
        persona: str = "EXECUTIVE_CFO",
        scenario: str = "PROJECT_APOLLO",
        voucher: str = "VCH-2026-9081",
        amount: str = "$125,000.00",
        vendor: str = "Apex Strategic Advisory Partners",
        custom_objections: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generates conversational social engineering thread via Generative LLM Fraud Agent."""
        with self._lock:
            from gl_fuzzer.agents import (
                AgentPersona,
                MultiTurnDialogueSimulator,
            )
            from gl_fuzzer.documents.email_generator import EmailThreadGenerator

            try:
                p_enum = AgentPersona(persona.upper())
            except ValueError:
                p_enum = AgentPersona.EXECUTIVE_CFO

            sim = MultiTurnDialogueSimulator()
            thread = sim.simulate(
                persona=p_enum,
                scenario=scenario,
                target_voucher_id=voucher,
                custom_objections=custom_objections,
            )

            # Auto-export .eml file for download
            eml_path = self.output_dir / f"{thread.thread_id}.eml"
            EmailThreadGenerator.generate_from_social_engineering_thread(eml_path, thread)
            self.exported_files[f"{thread.thread_id}.eml"] = eml_path

            res = thread.model_dump(mode="json")
            res["eml_download"] = f"/api/download/{thread.thread_id}.eml"
            return res

    def run_legacy_export(
        self,
        protocol: str = "ANSI_X12_810",
        count: int = 5,
        amount: float = 12500.50,
        anomalies: list[str] | None = None,
    ) -> dict[str, Any]:
        """Generates valid or fuzzed legacy EDI / Mainframe / Banking stream."""
        with self._lock:
            from gl_fuzzer.legacy_protocols import (
                EDIEngine,
                LegacyProtocolType,
                MainframeEngine,
                ProtocolFuzzAnomaly,
            )

            try:
                proto_enum = LegacyProtocolType(protocol.upper())
            except ValueError:
                proto_enum = LegacyProtocolType.ANSI_X12_810

            applied_anoms = []
            if anomalies:
                for a in anomalies:
                    try:
                        applied_anoms.append(ProtocolFuzzAnomaly(a.upper()))
                    except ValueError:
                        pass

            if proto_enum in (
                LegacyProtocolType.ANSI_X12_810,
                LegacyProtocolType.ANSI_X12_850,
                LegacyProtocolType.ANSI_X12_856,
                LegacyProtocolType.EDIFACT_INVOIC,
                LegacyProtocolType.EDIFACT_ORDERS,
            ):
                result = EDIEngine.generate_edi_payload(
                    protocol=proto_enum,
                    document_id="DOC-2026-9001",
                    date_str="2026-04-14",
                    sender_id="SENDER01",
                    receiver_id="RECEIVER01",
                    amount=Decimal(str(amount)),
                    anomalies=applied_anoms,
                )
                ext = ".edi"
            else:
                mock_records = []
                for i in range(1, count + 1):
                    mock_records.append(
                        {
                            "doc_id": f"VCH{i:05d}",
                            "date": "20260414",
                            "account": f"1010{i:04d}",
                            "dr_cr": "CR" if i % 2 == 0 else "DR",
                            "amount": str(amount),
                            "routing": "021000021",
                            "description": f"EXPEDITED SETTLEMENT LINE {i}",
                            "vendor_id": f"VEND{i:04d}",
                            "name": "NORTHERN INDUSTRIAL CORP",
                        }
                    )
                result = MainframeEngine.generate_payload(
                    protocol=proto_enum,
                    records=mock_records,
                    anomalies=applied_anoms,
                )
                ext = ".bin" if result.is_binary else ".txt"

            out_filename = f"legacy_payload_{proto_enum.value.lower()}{ext}"
            file_path = self.output_dir / out_filename
            if result.is_binary:
                file_path.write_bytes(result.raw_payload)
                preview_text = f"[Binary Stream: {result.byte_size} bytes in {result.encoding} - Hex: {result.raw_payload[:64].hex()}]"
            else:
                file_path.write_text(result.raw_payload, encoding=result.encoding)
                preview_text = result.raw_payload[:3000]

            self.exported_files[out_filename] = file_path

            return {
                "protocol": proto_enum.value,
                "byte_size": result.byte_size,
                "record_count": result.record_count,
                "is_binary": result.is_binary,
                "encoding": result.encoding,
                "anomalies": [a.value for a in result.applied_anomalies],
                "preview": preview_text,
                "file_path": str(file_path),
                "download_url": f"/api/download/{out_filename}",
            }

    def run_remediate_verify(self, rule_name: str = "ZERO_WHT") -> dict[str, Any]:
        """Synthesizes a remediation patch and verifies attack blocking in closed-loop sandbox."""
        with self._lock:
            from gl_fuzzer.remediation import HealingLoopRunner, RemediationAdvisor

            patch = RemediationAdvisor.advise_for_finding(
                {
                    "finding_type": rule_name,
                    "description": f"Audit vulnerability detected for {rule_name}",
                }
            )
            verif = HealingLoopRunner.verify_patch(patch)
            return {
                "patch": patch.model_dump(mode="json"),
                "verification": verif.model_dump(mode="json"),
            }

    def run_subledger_assets(
        self,
        method: str = "STRAIGHT_LINE",
        inject_zombie: bool = False,
    ) -> dict[str, Any]:
        """Runs Fixed Asset lifecycle (IAS 16 / IAS 36) and optional Zombie depreciation."""
        with self._lock:
            from gl_fuzzer.subledgers.fixed_assets import (
                AssetClass,
                AssetComponent,
                DepreciationMethod,
                FixedAssetSubledger,
                ZombieAssetMutator,
            )

            sub = FixedAssetSubledger()
            try:
                dep_m = DepreciationMethod(method.upper())
            except ValueError:
                dep_m = DepreciationMethod.STRAIGHT_LINE

            comps = []
            if dep_m == DepreciationMethod.COMPONENT:
                comps = [
                    AssetComponent(
                        component_id="C1", description="Main Frame", cost=Decimal("80000.00"), useful_life_months=120
                    ),
                    AssetComponent(
                        component_id="C2",
                        description="Control Unit",
                        cost=Decimal("40000.00"),
                        useful_life_months=60,
                        depreciation_method=DepreciationMethod.DOUBLE_DECLINING,
                    ),
                ]
            asset, cap_entry = sub.register_asset(
                description="CNC Precision Press",
                cost=Decimal("120000.00"),
                useful_life_months=60,
                salvage_value=Decimal("10000.00"),
                capitalization_date="2026-01-01",
                asset_class=AssetClass.MACHINERY,
                depreciation_method=dep_m,
                total_estimated_units=Decimal("100000") if dep_m == DepreciationMethod.UNITS_OF_PRODUCTION else None,
                components=comps,
            )
            generated = [cap_entry] if cap_entry else []
            dep_entry = sub.calculate_monthly_depreciation(
                asset.asset_id,
                "2026-01-31",
                units_produced=Decimal("2500") if dep_m == DepreciationMethod.UNITS_OF_PRODUCTION else None,
            )
            if dep_entry:
                generated.append(dep_entry)
            if inject_zombie and asset:
                ret_entry = sub.retire_asset(asset.asset_id, Decimal("25000.00"), "2026-06-30")
                if ret_entry:
                    generated.append(ret_entry)
                zom = ZombieAssetMutator.mutate(sub, asset.asset_id, "2026-07-31")
                if zom:
                    generated.append(zom)

            return {
                "asset_id": asset.asset_id if asset else None,
                "method": dep_m.value,
                "carrying_value": str(asset.carrying_value) if asset else "0.00",
                "accumulated_depreciation": str(asset.accumulated_depreciation) if asset else "0.00",
                "status": asset.status.value if asset else "NONE",
                "entries_count": len(generated),
                "all_balanced": all(e.is_balanced for e in generated),
                "sample_entry_ids": [e.entry_id for e in generated],
            }

    def run_subledger_treasury(self, inject_breach: bool = False) -> dict[str, Any]:
        """Runs IFRS 9 Treasury Debt EIR amortization, IRS swap MTM, and covenant check."""
        with self._lock:
            from gl_fuzzer.subledgers.treasury import (
                CovenantSuppressionMutator,
                FacilityType,
                TreasurySubledger,
            )

            ts = TreasurySubledger()
            fac, e_issue = ts.issue_facility(
                facility_id="FAC-BOND-01",
                facility_type=FacilityType.CORPORATE_BOND,
                principal=Decimal("1000000.00"),
                issuance_price=Decimal("960000.00"),
                coupon_rate=Decimal("0.055"),
                tenor_months=60,
                issuance_date="2026-01-01",
                maturity_date="2031-01-01",
                effective_interest_rate=Decimal("0.064"),
            )
            e_int = ts.amortize_monthly_interest(fac.facility_id, "2026-01-31")
            swap = ts.register_interest_rate_swap("IRS-01", Decimal("500000.00"), Decimal("0.045"))
            e_swap = ts.mark_to_market_swap(
                swap.swap_id, Decimal("-18500.00"), "2026-01-31", effectiveness_ratio=Decimal("0.92")
            )
            cov = ts.evaluate_covenants(
                total_debt=Decimal("1000000.00"),
                ebitda=Decimal("220000.00") if inject_breach else Decimal("450000.00"),
                ebit=Decimal("180000.00") if inject_breach else Decimal("380000.00"),
                interest_expense=Decimal("64000.00"),
                total_liabilities=Decimal("1400000.00"),
                total_equity=Decimal("900000.00"),
            )
            vouchers = [v for v in (e_issue, e_int, e_swap) if v is not None]
            if inject_breach:
                fraud_e = CovenantSuppressionMutator.mutate(ts, fac.facility_id, Decimal("300000.00"), "2026-03-31")
                if fraud_e:
                    vouchers.append(fraud_e)
            return {
                "facility_id": fac.facility_id,
                "carrying_value": str(fac.carrying_value),
                "leverage_ratio": str(cov.leverage_ratio),
                "interest_coverage": str(cov.interest_coverage),
                "is_covenant_compliant": not cov.is_breached,
                "breached_rules": cov.breach_reasons,
                "vouchers_generated": len(vouchers),
                "all_balanced": all(v.is_balanced for v in vouchers),
            }

    def run_multicore_benchmark(self, entry_count: int = 800) -> dict[str, Any]:
        """Benchmarks single-core vs multi-core process pool synthesis throughput."""
        with self._lock:
            from gl_fuzzer.generators.parallel_engine import MultiCoreSynthesisEngine

            eng = MultiCoreSynthesisEngine(max_workers=2, base_seed=42)
            return eng.benchmark(entry_count=max(50, min(5000, int(entry_count))))

    def run_ml_synthesize(self, samples: int = 30, model_type: str = "gaussian_copula") -> dict[str, Any]:
        """Fits Gaussian Copula or Tabular VAE on ledger entries and synthesizes samples."""
        with self._lock:
            n_req = max(5, min(200, int(samples)))
            seed_entries = (
                self.batch.entries[:100]
                if self.batch and self.batch.entries
                else BaseSynthesisEngine(seed=42).generate_batch(target_entry_count=60).entries
            )
            if model_type == "tvae":
                from gl_fuzzer.ml_generative.tvae_engine import TabularVAESynthesizer

                tvae = TabularVAESynthesizer(seed=42)
                tvae.fit(epochs=8, batch_size=16)
                synth = tvae.synthesize_adversarial_vouchers(count=n_req)
                model_label = "TabularVAESynthesizer"
            else:
                from gl_fuzzer.ml_generative.gaussian_copula import GaussianCopulaSynthesizer

                cop = GaussianCopulaSynthesizer(seed=42)
                cop.fit(seed_entries)
                synth = cop.synthesize_journal_entries(count=n_req, perturb_latent=True)
                model_label = "GaussianCopulaSynthesizer"

            return {
                "model": model_label,
                "training_entries": len(seed_entries),
                "synthesized_count": len(synth),
                "all_balanced": all(e.is_balanced for e in synth),
                "sample_preview": [
                    {
                        "entry_id": e.entry_id,
                        "cycle": e.business_cycle,
                        "amount": f"{e.total_debits:.2f}",
                        "posting_date": e.posting_date,
                        "is_anomaly": e.is_anomaly,
                    }
                    for e in synth[:5]
                ],
            }

    def run_erp_export(self, erp_format: str = "workday") -> dict[str, Any]:
        """Exports current ledger entries to Workday, D365, NetSuite, or Oracle Cloud format."""
        with self._lock:
            if not self.batch or not self.batch.entries:
                self.generate(count=100, anomaly_rate=0.05, seed=42)
            entries = self.batch.entries[:200]
            fmt = erp_format.strip().lower()
            erp_dir = self.output_dir / "erp"
            erp_dir.mkdir(parents=True, exist_ok=True)
            if fmt == "workday":
                from gl_fuzzer.exporters.workday_exporter import WorkdayExporter

                res = WorkdayExporter.export(entries, erp_dir)
            elif fmt == "d365":
                from gl_fuzzer.exporters.d365_exporter import D365Exporter

                res = D365Exporter.export(entries, erp_dir)
            elif fmt == "netsuite":
                from gl_fuzzer.exporters.netsuite_exporter import NetSuiteExporter

                res = NetSuiteExporter.export(entries, erp_dir)
            else:
                from gl_fuzzer.exporters.oracle_fc_exporter import OracleFCExporter

                res = OracleFCExporter.export(entries, erp_dir)

            artifacts = []
            preview = ""
            first_download = ""
            for key, (fpath, digest) in res.items():
                self.exported_files[fpath.name] = fpath
                artifacts.append(
                    {
                        "key": key,
                        "filename": fpath.name,
                        "sha256": digest,
                        "download_url": f"/api/download/{fpath.name}",
                    }
                )
                if not first_download:
                    first_download = f"/api/download/{fpath.name}"
                    try:
                        preview = fpath.read_text(encoding="utf-8", errors="replace")[:1400]
                    except Exception:
                        preview = "(Binary artifact)"

            return {
                "erp_format": fmt,
                "entries_exported": len(entries),
                "artifacts": artifacts,
                "download_url": first_download,
                "preview": preview,
            }

    def run_dlt_notarize(self, driver: str = "evm") -> dict[str, Any]:
        """Computes SHA-256 Merkle tree commitment and executes DLT smart-contract simulation."""
        with self._lock:
            if not self.batch or not self.batch.entries:
                self.generate(count=100, anomaly_rate=0.05, seed=42)
            sample = self.batch.entries[:32]
            from gl_fuzzer.dlt.merkle_ledger import MerkleLedger

            ledger = MerkleLedger(sample)
            receipt = ledger.generate_triple_entry_receipt(0)
            proof_valid = MerkleLedger.verify_proof(receipt.entry_leaf_hash, receipt.proof_steps, receipt.root_hash)
            tree_ok = ledger.verify_entire_ledger()

            extra: dict[str, Any] = {}
            if driver == "fabric":
                from gl_fuzzer.dlt.fabric_driver import FabricLedgerSimulator

                fab = FabricLedgerSimulator()
                rwset = fab.simulate_create_voucher("WEB_VCH_01", Decimal("15000.00"))
                committed = fab.commit_transaction(rwset, enforce_endorsement=True)
                extra = {"driver": "HyperledgerFabric", "rwset_committed": committed, "channel": fab.channel_id}
            else:
                from gl_fuzzer.dlt.evm_driver import EVMSmartContractSimulator

                evm = EVMSmartContractSimulator()
                ok = evm.transfer("0xTREASURY_ESCROW", "0xSETTLEMENT_POOL", 1000)
                extra = {
                    "driver": "EVMSmartContract",
                    "transfer_ok": ok,
                    "settlement_balance": evm.balance_of("0xSETTLEMENT_POOL"),
                }

            return {
                "merkle_root": ledger.root_hash,
                "leaves_count": len(sample),
                "sample_receipt_valid": proof_valid,
                "entire_tree_verified": tree_ok,
                "driver_result": extra,
            }

    def run_document_generate(self, mismatch: str = "NO_MISMATCH", doc_kind: str = "INVOICE_PDF") -> dict[str, Any]:
        """Generates synthetic PDF invoice or waybill with optional multimodal fraud mismatch."""
        with self._lock:
            from gl_fuzzer.documents import (
                DocumentMismatchType,
                FinancialPDFGenerator,
                MultimodalMismatchInjector,
            )

            docs_dir = self.output_dir / "docs"
            docs_dir.mkdir(parents=True, exist_ok=True)
            if doc_kind.upper() == "WAYBILL_PDF":
                out_pdf = docs_dir / "waybill_sample.pdf"
                res = FinancialPDFGenerator().generate_waybill_pdf(
                    waybill_number="WB-2026-0042",
                    so_or_po_ref="SO-2026-1091",
                    material_number="MAT-1001",
                    quantity=Decimal("25"),
                    shipping_date="2026-04-12",
                    output_file=out_pdf,
                )
            else:
                if not self.batch or not self.batch.entries:
                    self.generate(count=50, anomaly_rate=0.0, seed=42)
                entry = self.batch.entries[0].model_copy(deep=True)
                try:
                    m_enum = DocumentMismatchType(mismatch.upper())
                except ValueError:
                    m_enum = DocumentMismatchType.NO_MISMATCH
                out_pdf = docs_dir / f"invoice_{m_enum.value.lower()}.pdf"
                res, _ = MultimodalMismatchInjector(seed=42).generate_invoice_for_entry(
                    entry=entry, output_pdf_path=out_pdf, mismatch=m_enum
                )
            self.exported_files[out_pdf.name] = out_pdf
            return {
                "document_type": res.document_type.value,
                "filename": out_pdf.name,
                "file_size_bytes": res.file_size_bytes,
                "is_mismatched": res.is_mismatched,
                "mismatch_type": res.mismatch_type.value,
                "mismatch_summary": res.mismatch_summary,
                "download_url": f"/api/download/{out_pdf.name}",
            }
