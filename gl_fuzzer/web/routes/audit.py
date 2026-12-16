"""Audit & tax routes."""

from __future__ import annotations

from typing import Any


def handle_post_audit(state: Any) -> dict[str, Any]:
    return state.run_audit()


def handle_post_tax(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_tax_report(payload)
