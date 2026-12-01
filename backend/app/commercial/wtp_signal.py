"""Willingness-to-pay signal detection."""

from __future__ import annotations

import re
from typing import Any

from app.commercial.schemas import WillingnessToPaySignal


# Direct payment signals come first: they are the strongest evidence a solo
# founder can get from GitHub (someone put money on it, or said they would).
# Plain "bounty" is deliberately absent: security templates mention a "bug
# bounty program" in unrelated issues. Bounties are detected from labels and
# bounty-platform markers instead (see `bounty_hit`).
BOUNTY_MARKERS = ["algora.io", "algora bounty", "/bounty $", "issuehunt", "polar.sh", "💎 bounty", "opire"]
EXPLICIT_PAYMENT_TERMS = [
    "would pay",
    "willing to pay",
    "happy to pay",
    "gladly pay",
    "would happily pay",
    "pay for this",
    "pay for a",
    "would buy",
    "paid plan",
    "paid tier",
    "take my money",
]
# "paid version" / "pro version" are deliberately absent: they usually describe
# an existing product ("Image Kit (Paid version)"), not a wish to pay.

# Payment-looking text that isn't a buyer: crypto/token bounty farms (bounties
# paid in a project token, "missions", airdrops) and issues that *discuss*
# willingness to pay (pricing experiments, landing pages) rather than express it.
TOKEN_BOUNTY_TERMS = ["usdc", "usdt", "airdrop", "wallet address", "token reward", "mission_", "crypto bounty"]
# "[50 MRG]" / "[25 RTC]": an amount in a project token. Fiat and effort units
# ("[100 USD]", "[2 days]", "[3 pts]") are not tokens.
TOKEN_AMOUNT_RE = re.compile(
    r"\[\s*\d[\d,.]*\s*(?!(?:usd|eur|gbp|days?|hours?|hrs?|weeks?|mins?|pts|points?)\b)[a-z]{2,6}\s*\]"
)
META_WTP_TERMS = ["willingness-to-pay", "willingness to pay", "[experiment]", "landing page", "pricing experiment"]

# Inferred signals, matched over card text and evidence. Direct payment
# signals are NOT listed here: they must come from what users wrote (evidence),
# never from the LLM-written card (e.g. a pricing hypothesis saying "paid tier").
SIGNAL_TERMS = {
    "enterprise_need": ["enterprise", "sso", "rbac", "audit", "security", "compliance", "permission"],
    "hosted_managed_need": ["hosted", "managed", "cloud", "dashboard", "support"],
    "production_blocker": ["production", "blocker", "blocked", "deployment", "scale", "latency", "performance"],
    "manual_workaround": ["workaround", "manual", "spreadsheet", "script", "internal", "homegrown"],
}


def _comments_text(item: dict[str, Any]) -> str:
    comments = item.get("comments") or []
    if not isinstance(comments, list):
        return str(comments)
    return " ".join(str(c.get("body") or "") if isinstance(c, dict) else str(c) for c in comments)


def _item_text(item: dict[str, Any]) -> str:
    """Title, body, labels and comment bodies: "would pay" is often a comment."""
    parts = [str(item.get(key) or "") for key in ["title", "body", "labels"]]
    parts.append(_comments_text(item))
    return " ".join(parts).lower()


def _evidence_text(evidence: list[dict[str, Any]]) -> str:
    return " ".join(_item_text(item) for item in evidence)


def payment_noise(item: dict[str, Any]) -> str | None:
    """Why this item's payment-looking text is not buyer evidence, if it isn't."""
    title = str(item.get("title") or "").lower()
    text = _item_text(item)
    repo = f"{item.get('repo_name') or item.get('repo') or ''} {item.get('source_url') or ''}".lower()
    if "bounties" in repo or "bounty-board" in repo:
        return "bounty-board repo (bounties are its product, not demand)"
    if any(term in text for term in TOKEN_BOUNTY_TERMS) or TOKEN_AMOUNT_RE.search(title):
        return "token/crypto bounty farm"
    if any(term in text for term in META_WTP_TERMS):
        return "discusses willingness to pay rather than expressing it"
    return None


def bounty_hit(item: dict[str, Any]) -> bool:
    """A bounty is attached: a label naming it, or a bounty-platform marker."""
    if payment_noise(item):
        return False
    labels = item.get("labels") or []
    label_text = " ".join(str(label) for label in labels) if isinstance(labels, list) else str(labels)
    label_text = label_text.lower()
    if "bounty" in label_text and "bug bounty" not in label_text:
        return True
    text = _item_text(item)
    return any(marker in text for marker in BOUNTY_MARKERS)


def explicit_payment_hit(item: dict[str, Any]) -> bool:
    if payment_noise(item):
        return False
    text = _item_text(item)
    return any(term in text for term in EXPLICIT_PAYMENT_TERMS)


def direct_payment_signal(item: dict[str, Any]) -> str | None:
    """'bounty', 'explicit_payment', or None for one evidence item."""
    if bounty_hit(item):
        return "bounty"
    if explicit_payment_hit(item):
        return "explicit_payment"
    return None


def direct_payment_counts(evidence: list[dict[str, Any]]) -> dict[str, int]:
    """How many evidence items carry each direct payment signal."""
    return {
        "bounty": sum(1 for item in evidence if bounty_hit(item)),
        "explicit_payment": sum(1 for item in evidence if explicit_payment_hit(item)),
    }


def _related_evidence(card: dict[str, Any], evidence_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evidence_ids = {str(item) for item in card.get("evidence_ids") or []}
    return [item for item in evidence_items if str(item.get("evidence_id")) in evidence_ids]


def detect_wtp_signal(card: dict[str, Any], evidence_items: list[dict[str, Any]]) -> dict[str, Any]:
    related = _related_evidence(card, evidence_items)
    evidence_ids = [str(item) for item in card.get("evidence_ids") or []]
    text = " ".join(
        [
            str(card.get("title") or ""),
            str(card.get("commercial_gap") or card.get("problem") or ""),
            str(card.get("pricing_hypothesis") or ""),
            _evidence_text(related),
        ]
    ).lower()
    matched: list[tuple[str, list[str]]] = []
    for signal_type, terms in SIGNAL_TERMS.items():
        hits = [term for term in terms if term in text]
        if hits:
            matched.append((signal_type, hits))
    comments = sum(int(item.get("comment_count") or 0) for item in related)
    direct = direct_payment_counts(related)
    direct_matched: list[tuple[str, list[str]]] = []
    if direct["bounty"]:
        direct_matched.append(("bounty", ["bounty attached"]))
    if direct["explicit_payment"]:
        evidence_text = _evidence_text(related)
        direct_matched.append(
            ("explicit_payment", [t for t in EXPLICIT_PAYMENT_TERMS if t in evidence_text])
        )
    matched = direct_matched + matched
    if direct["bounty"] or direct["explicit_payment"]:
        # Someone put money on it or said they would pay: stronger than any
        # keyword inference, whatever the comment count.
        signal_type = matched[0][0]
        strength = "strong" if direct["bounty"] + direct["explicit_payment"] >= 2 else "medium"
        reason = (
            f"Direct payment signal: {direct['bounty']} item(s) with a bounty, "
            f"{direct['explicit_payment']} with explicit willingness to pay. "
            f"Matched: {', '.join(hit for _, hits in matched for hit in hits[:3])}."
        )
    elif not matched:
        signal_type = "weak_signal"
        strength = "weak"
        reason = "No explicit enterprise, hosted, managed, security, support, or high-cost workaround signal was found."
    else:
        signal_type = matched[0][0]
        if len(matched) >= 2 and (comments >= 8 or len(evidence_ids) >= 5):
            strength = "strong"
        elif len(matched) >= 1 and (comments >= 3 or len(evidence_ids) >= 3):
            strength = "medium"
        else:
            strength = "weak"
        reason = f"Matched payment-hypothesis signals: {', '.join(hit for _, hits in matched for hit in hits[:3])}."
    summary = (
        "Payment hypothesis: evidence suggests a possible budgeted workflow pain, but willingness to pay still needs user validation."
        if strength != "weak"
        else "Payment hypothesis: current evidence proves pain more than budget urgency."
    )
    return WillingnessToPaySignal(
        opportunity_id=str(card.get("opportunity_id")),
        signal_type=signal_type,
        signal_summary=summary,
        strength=strength,  # type: ignore[arg-type]
        reason=reason,
        evidence_ids=evidence_ids,
    ).model_dump()


def detect_wtp_signals(cards: list[dict[str, Any]], evidence_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [detect_wtp_signal(card, evidence_items) for card in cards]
