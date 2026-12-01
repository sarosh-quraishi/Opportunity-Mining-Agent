"""Solo-founder fit scoring node."""

from __future__ import annotations

from app.commercial.solo_fit import score_solo_fits
from app.graph.state import GraphState


def solo_fit_score(state: GraphState) -> GraphState:
    cards = state.get("validated_cards") or []
    evidence_items = state.get("evidence_items") or []
    return {**state, "solo_fits": score_solo_fits(cards, evidence_items)}
