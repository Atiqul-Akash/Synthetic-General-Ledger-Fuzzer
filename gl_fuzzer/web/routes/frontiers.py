"""Subledger, ML, ERP, DLT, legacy & document routes."""

from __future__ import annotations

from typing import Any


def handle_post_legacy(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_legacy_export(payload)


def handle_post_subledger_assets(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_subledger_assets(payload)


def handle_post_subledger_treasury(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_subledger_treasury(payload)


def handle_post_multicore_benchmark(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_multicore_benchmark(payload)


def handle_post_ml_generate(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_ml_synthesize(payload)


def handle_post_erp_export(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_erp_export(payload)


def handle_post_dlt_notarize(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_dlt_notarize(payload)


def handle_post_documents(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_document_generate(payload)
