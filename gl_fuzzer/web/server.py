"""Offline Web Studio HTTP server and request handler."""

from __future__ import annotations

import http.server
import json
import shutil
import socketserver
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

from gl_fuzzer.paths import get_asset_path
from gl_fuzzer.web.state import GLAppState

_TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "index.html"
HTML_TEMPLATE = _TEMPLATE_PATH.read_text(encoding="utf-8") if _TEMPLATE_PATH.exists() else ""
HTML_DASHBOARD = HTML_TEMPLATE


# Global app state instance
state = GLAppState()


class GLWebRequestHandler(http.server.BaseHTTPRequestHandler):
    """Custom HTTP handler serving SPA frontend and REST API."""

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            self._send_html(HTML_DASHBOARD)
        elif path.startswith("/static/"):
            static_name = Path(urllib.parse.unquote(path.replace("/static/", "", 1))).name
            asset_path = get_asset_path(static_name)
            if static_name.endswith((".css", ".js")) and asset_path.exists():
                ctype = (
                    "text/css; charset=utf-8"
                    if static_name.endswith(".css")
                    else "application/javascript; charset=utf-8"
                )
                payload = asset_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            else:
                self.send_error(404, "Static asset not found")
        elif path == "/api/status":
            self._send_json(state.get_summary())
        elif path.startswith("/api/download/"):
            raw_name = urllib.parse.unquote(path.replace("/api/download/", "", 1))
            filename = Path(raw_name).name
            file_path = state.exported_files.get(filename)
            if file_path and file_path.exists():
                try:
                    resolved = file_path.resolve()
                    base_resolved = state.output_dir.resolve()
                    if base_resolved in resolved.parents or resolved.parent == base_resolved:
                        self._send_file(resolved)
                        return
                except Exception:
                    pass
            self.send_error(404, f"File {filename} not found")
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            raw_len = self.headers.get("Content-Length", 0)
            content_length = int(raw_len)
        except (ValueError, TypeError):
            content_length = 0

        if content_length > 10 * 1024 * 1024:
            self.send_error(413, "Payload Too Large")
            return

        try:
            raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
            body = raw_body.decode("utf-8", errors="replace")
            payload = json.loads(body)
        except Exception:
            payload = {}

        try:
            if path == "/api/generate":
                try:
                    count = max(10, int(payload.get("count", 1000)))
                except Exception:
                    count = 1000
                try:
                    anomaly_rate = max(0.0, min(1.0, float(payload.get("anomaly_rate", 0.05))))
                except Exception:
                    anomaly_rate = 0.05
                seed = int(payload.get("seed", 42)) if payload.get("seed") is not None else None
                enabled_anomalies = payload.get("enabled_anomalies")

                summary = state.generate(
                    count=count,
                    anomaly_rate=anomaly_rate,
                    seed=seed,
                    enabled_anomalies=enabled_anomalies,
                    tax_jurisdiction=payload.get("tax_jurisdiction"),
                    enable_wht=bool(payload.get("enable_wht", False)),
                    enable_subledgers=bool(payload.get("enable_subledgers", False)),
                    multi_currency=bool(payload.get("multi_currency", False)),
                    seasonality=bool(payload.get("seasonality", False)),
                    fagl_fcv=bool(payload.get("fagl_fcv", False)),
                )
                self._send_json(summary)
            elif path == "/api/audit":
                audit_results = state.run_audit()
                self._send_json(audit_results)
            elif path == "/api/fuzz-loop":
                iterations = int(payload.get("iterations", 3))
                count = int(payload.get("count", 50))
                target = str(payload.get("target", "mock"))
                fuzz_results = state.run_fuzzing_campaign(iterations=iterations, count=count, target=target)
                self._send_json(fuzz_results)
            elif path == "/api/tax-report":
                jurisdiction = str(payload.get("jurisdiction", "EU_DE"))
                period = str(payload.get("period", "2026-Q1"))
                tax_results = state.run_tax_report(jurisdiction=jurisdiction, period=period)
                self._send_json(tax_results)
            elif path == "/api/campaign":
                c_type = str(payload.get("campaign_type", "INVENTORY_MAP_CREEP_AND_OBSOLESCENCE"))
                c_seed = int(payload.get("seed", 42)) if payload.get("seed") is not None else 42
                campaign_res = state.run_apt_campaign(campaign_type=c_type, seed=c_seed)
                self._send_json(campaign_res)
            elif path == "/api/mdm-audit":
                m_seed = int(payload.get("seed", 42)) if payload.get("seed") is not None else 42
                inject_anom = bool(payload.get("inject_anomalies", True))
                mdm_res = state.run_mdm_audit(seed=m_seed, inject_anomalies=inject_anom)
                self._send_json(mdm_res)
            elif path == "/api/remediation":
                rule_name = str(payload.get("rule_name", "RULE_WHT_EVASION"))
                remediation_res = state.generate_remediation(rule_name=rule_name)
                self._send_json(remediation_res)
            elif path == "/api/agent-dialogue":
                agent_res = state.run_agent_dialogue(
                    persona=str(payload.get("persona", "EXECUTIVE_CFO")),
                    scenario=str(payload.get("scenario", "PROJECT_APOLLO")),
                    voucher=str(payload.get("voucher", "VCH-2026-9081")),
                    amount=str(payload.get("amount", "$125,000.00")),
                    vendor=str(payload.get("vendor", "Apex Strategic Advisory Partners")),
                    custom_objections=payload.get("custom_objections"),
                )
                self._send_json(agent_res)
            elif path in ("/api/legacy-export", "/api/legacy-fuzz"):
                legacy_res = state.run_legacy_export(
                    protocol=str(payload.get("protocol", "ANSI_X12_810")),
                    count=int(payload.get("count", 5)),
                    amount=float(payload.get("amount", 12500.50)),
                    anomalies=payload.get("anomalies"),
                )
                self._send_json(legacy_res)
            elif path == "/api/remediate-verify":
                rem_res = state.run_remediate_verify(rule_name=str(payload.get("rule_name", "ZERO_WHT")))
                self._send_json(rem_res)
            elif path == "/api/subledger-assets":
                fa_res = state.run_subledger_assets(
                    method=str(payload.get("method", "STRAIGHT_LINE")),
                    inject_zombie=bool(payload.get("inject_zombie", False)),
                )
                self._send_json(fa_res)
            elif path == "/api/subledger-treasury":
                tr_res = state.run_subledger_treasury(inject_breach=bool(payload.get("inject_breach", False)))
                self._send_json(tr_res)
            elif path == "/api/multicore-benchmark":
                mc_res = state.run_multicore_benchmark(entry_count=int(payload.get("entry_count", 800)))
                self._send_json(mc_res)
            elif path == "/api/ml-generate":
                ml_res = state.run_ml_synthesize(
                    samples=int(payload.get("samples", 30)),
                    model_type=str(payload.get("model_type", "gaussian_copula")),
                )
                self._send_json(ml_res)
            elif path == "/api/erp-export":
                erp_res = state.run_erp_export(erp_format=str(payload.get("erp_format", "workday")))
                self._send_json(erp_res)
            elif path == "/api/dlt-notarize":
                dlt_res = state.run_dlt_notarize(driver=str(payload.get("driver", "evm")))
                self._send_json(dlt_res)
            elif path == "/api/documents":
                doc_res = state.run_document_generate(
                    mismatch=str(payload.get("mismatch", "NO_MISMATCH")),
                    doc_kind=str(payload.get("doc_kind", "INVOICE_PDF")),
                )
                self._send_json(doc_res)
            else:
                self.send_error(404, "Unknown API endpoint")

        except Exception as e:
            self._send_json({"error": str(e), "status": "ERROR"}, status=500)

    def _send_json(self, data: Any, status: int = 200):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def _send_html(self, html_content: str):
        payload = html_content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_file(self, file_path: Path):
        file_size = file_path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
        self.send_header("Content-Length", str(file_size))
        self.end_headers()
        with open(file_path, "rb") as f:
            shutil.copyfileobj(f, self.wfile, length=64 * 1024)

    def log_message(self, format, *args):
        # Suppress noisy standard HTTP logs
        return


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_web_gui(port: int = 8080, open_browser: bool = True, host: str = ""):
    """Starts the local web GUI server and opens browser."""
    # Pre-generate a 500 entry sample so the dashboard opens pre-populated
    if not state.batch:
        state.generate(count=500, anomaly_rate=0.06, seed=42)

    httpd = None
    original_port = port
    bind_host = host or ""
    for p in range(original_port, original_port + 10):
        try:
            httpd = ThreadedTCPServer((bind_host, p), GLWebRequestHandler)
            port = p
            break
        except OSError:
            continue

    if httpd is None:
        raise OSError(f"Could not bind to any port in range {original_port}-{original_port + 9}")

    display_host = host if host and host not in ("0.0.0.0", "") else "localhost"
    url = f"http://{display_host}:{port}"
    print(f"\n[GL Fuzzer Web GUI v0.7.0] Serving at {url} (100% offline-capable)")
    print("Press Ctrl+C in terminal to stop server.\n")

    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[GL Fuzzer Web GUI] Server stopped.")
        httpd.server_close()
