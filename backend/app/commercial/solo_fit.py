"""Solo-founder fit: can one person build and sell this quickly?

Deterministic and explainable, so a ranking can be audited line by line. It
reuses what the pipeline already produced (the card's LLM-assigned
build/distribution feasibility and migration cost) and adds three things the
other stages don't weigh:

  * direct payment evidence from users (a bounty, "would pay"), which is the
    best proof a solo founder can get from GitHub;
  * a self-serve product form (plugin, CLI, action...), which can be sold
    without a sales call;
  * high-touch requirements (compliance, SSO/RBAC, on-prem, enterprise
    procurement), which a solo founder can't realistically sell into.

High-touch terms are read from the card only (how the opportunity is framed),
not from the evidence: security-adjacent issues mention "enterprise" or
"permission" constantly without the product needing an enterprise sale.
"""

from __future__ import annotations

from typing import Any

from app.commercial.schemas import SoloFit
from app.commercial.wtp_signal import direct_payment_counts

SELF_SERVE_FORMS = [
    "plugin",
    "extension",
    "cli",
    "command-line",
    "github action",
    "library",
    "package",
    "sdk",
    "template",
    "bot",
    "integration",
    "desktop app",
    "vs code",
    "browser",
]

HIGH_TOUCH = {
    "compliance": ["compliance", "soc 2", "soc2", "hipaa", "fedramp", "iso 27001", "gdpr"],
    "enterprise identity": ["sso", "saml", "rbac", "scim", "ldap", "active directory"],
    "on-prem": ["on-prem", "on prem", "air-gapped", "airgapped"],
    "enterprise sales": ["enterprise", "procurement", "vendor review", "security review"],
}

# Weights; the raw maximum is normalised to 100.
W_BUILD = 3          # build_feasibility 0..10
W_DISTRIBUTION = 2   # distribution_feasibility 0..10
MIGRATION_POINTS = {"low": 10, "medium": 5, "high": 0}
SELF_SERVE_POINTS = 10
BOUNTY_POINTS = 15
EXPLICIT_PAYMENT_POINTS = 10
HIGH_TOUCH_PENALTY = 10
HIGH_TOUCH_PENALTY_CAP = 30
RAW_MAX = 10 * W_BUILD + 10 * W_DISTRIBUTION + 10 + SELF_SERVE_POINTS + BOUNTY_POINTS

QUICK_MIN_SCORE = 65
QUICK_MIN_BUILD = 7      # "quick" means a weeks-scale build, not months
POSSIBLE_MIN_SCORE = 45


def _score_0_10(value: Any, default: float = 5.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(10.0, number))


def _card_text(card: dict[str, Any]) -> str:
    keys = ["title", "target_user", "pain_summary", "problem", "commercial_gap",
            "product_form", "best_product_form", "pricing_hypothesis"]
    parts = [str(card.get(key) or "") for key in keys]
    parts += [str(item) for item in card.get("mvp_features") or []]
    return " ".join(parts).lower()


def _contains_term(text: str, term: str) -> bool:
    # word-ish boundary for short acronyms ("sso" must not match "lesson")
    if len(term) <= 4:
        padded = f" {text} "
        return any(f"{sep1}{term}{sep2}" in padded
                   for sep1 in " (/,-" for sep2 in " )/,.-:;")
    return term in text


def score_solo_fit(card: dict[str, Any], evidence_items: list[dict[str, Any]]) -> dict[str, Any]:
    evidence_ids = {str(item) for item in card.get("evidence_ids") or []}
    related = [item for item in evidence_items if str(item.get("evidence_id")) in evidence_ids]
    scores = card.get("score_json") or {}
    text = _card_text(card)
    reasons: list[str] = []
    blockers: list[str] = []

    build = _score_0_10(scores.get("build_feasibility"))
    distribution = _score_0_10(scores.get("distribution_feasibility"))
    raw = build * W_BUILD + distribution * W_DISTRIBUTION
    reasons.append(f"build feasibility {build:g}/10, distribution feasibility {distribution:g}/10")

    migration = str(card.get("migration_cost") or "").lower().strip()
    raw += MIGRATION_POINTS.get(migration, 5)
    if migration in MIGRATION_POINTS:
        reasons.append(f"{migration} migration cost")

    form_text = f"{card.get('best_product_form') or ''} {card.get('product_form') or ''}".lower()
    self_serve = [form for form in SELF_SERVE_FORMS if _contains_term(form_text, form)]
    if self_serve:
        raw += SELF_SERVE_POINTS
        reasons.append(f"self-serve form ({', '.join(self_serve[:2])})")

    direct = direct_payment_counts(related)
    if direct["bounty"]:
        raw += BOUNTY_POINTS
        reasons.append(f"bounty attached on {direct['bounty']} issue(s)")
    elif direct["explicit_payment"]:
        raw += EXPLICIT_PAYMENT_POINTS
        reasons.append(f"users say they would pay on {direct['explicit_payment']} issue(s)")

    touch = [name for name, terms in HIGH_TOUCH.items() if any(_contains_term(text, t) for t in terms)]
    if touch:
        raw -= min(HIGH_TOUCH_PENALTY * len(touch), HIGH_TOUCH_PENALTY_CAP)
        blockers.append(f"high-touch sale: {', '.join(touch)}")

    score = int(round(max(0.0, min(100.0, raw / RAW_MAX * 100))))
    if build < QUICK_MIN_BUILD:
        blockers.append(f"build feasibility {build:g}/10 is below {QUICK_MIN_BUILD} (not a weeks-scale build)")

    if score >= QUICK_MIN_SCORE and build >= QUICK_MIN_BUILD and not touch:
        verdict = "solo_quick"
    elif score >= POSSIBLE_MIN_SCORE:
        verdict = "solo_possible"
    else:
        verdict = "not_solo"

    return SoloFit(
        opportunity_id=str(card.get("opportunity_id")),
        score=score,
        verdict=verdict,  # type: ignore[arg-type]
        reasons=reasons,
        blockers=blockers,
        bounty_issues=direct["bounty"],
        explicit_payment_issues=direct["explicit_payment"],
    ).model_dump()


def score_solo_fits(cards: list[dict[str, Any]], evidence_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [score_solo_fit(card, evidence_items) for card in cards]
