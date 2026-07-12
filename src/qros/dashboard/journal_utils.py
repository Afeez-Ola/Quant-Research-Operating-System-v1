"""Pure helpers for converting research journal rows to agent models."""

from __future__ import annotations

from typing import Any

from qros.agent.models import Action, AnomalyType, ResearchIdea


def journal_entry_to_idea(entry: Any) -> ResearchIdea:
    """Convert a warehouse journal row back into a ``ResearchIdea``."""

    metadata = getattr(entry, "metadata_json", None) or {}
    anomaly = getattr(entry, "anomaly_type", None) or AnomalyType.NONE.value
    try:
        anomaly_type = AnomalyType(anomaly)
    except ValueError:
        anomaly_type = AnomalyType.NONE
    return ResearchIdea(
        symbol=entry.symbol,
        action=Action(entry.action),
        anomaly_type=anomaly_type,
        thesis=entry.thesis,
        entry_price=float(metadata.get("entry_price") or 0),
        target_price=float(metadata.get("target_price") or 0),
        stop_loss=float(metadata.get("stop_loss") or 0),
        confidence=float(entry.confidence),
        rationale=entry.rationale,
    )
