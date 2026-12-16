"""Generation & summary routes."""

from __future__ import annotations

from typing import Any


def handle_get_summary(state: Any) -> dict[str, Any]:
    return state.get_summary()


def handle_post_generate(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.generate(payload)
