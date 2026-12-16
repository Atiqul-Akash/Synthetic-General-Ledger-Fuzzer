"""Fuzzing, remediation, APT, MDM & agent routes."""

from __future__ import annotations

from typing import Any


def handle_post_fuzz(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_fuzzing_campaign(payload)


def handle_post_apt(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_apt_campaign(payload)


def handle_post_mdm(state: Any) -> dict[str, Any]:
    return state.run_mdm_audit()


def handle_post_remediate(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.generate_remediation(payload)


def handle_post_remediate_verify(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_remediate_verify(payload)


def handle_post_agent(state: Any, payload: dict[str, Any]) -> dict[str, Any]:
    return state.run_agent_dialogue(payload)
