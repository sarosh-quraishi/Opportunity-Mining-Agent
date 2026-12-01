"""WTP signal detection tests."""

from app.commercial.wtp_signal import detect_wtp_signal
from app.commercial.schemas import WillingnessToPaySignal


def test_wtp_signal_detects_enterprise_payment_hypothesis():
    card = {
        "opportunity_id": "opp_1",
        "title": "RBAC dashboard",
        "pricing_hypothesis": "Hypothesis: teams may pay after validation.",
        "evidence_ids": ["ev_1", "ev_2", "ev_3"],
    }
    evidence = [
        {
            "evidence_id": "ev_1",
            "title": "Need enterprise SSO and audit logs",
            "body": "Security team needs RBAC before production deployment.",
            "comment_count": 6,
        },
        {"evidence_id": "ev_2", "title": "Permission issue", "body": "RBAC", "comment_count": 2},
        {"evidence_id": "ev_3", "title": "Compliance workflow", "body": "audit", "comment_count": 1},
    ]

    signal = WillingnessToPaySignal(**detect_wtp_signal(card, evidence))

    assert signal.opportunity_id == "opp_1"
    assert signal.strength in {"medium", "strong"}
    assert "Payment hypothesis" in signal.signal_summary


def _card(ids):
    return {"opportunity_id": "opp_2", "title": "Workflow helper", "evidence_ids": ids}


def test_bounty_label_is_a_strong_direct_signal():
    evidence = [
        {"evidence_id": "a", "title": "Add export", "body": "", "labels": ["💎 Bounty", "enhancement"]},
        {"evidence_id": "b", "title": "Export too", "body": "", "comments": [{"body": "I would pay for this"}]},
    ]
    signal = WillingnessToPaySignal(**detect_wtp_signal(_card(["a", "b"]), evidence))
    assert signal.signal_type == "bounty"
    assert signal.strength == "strong"
    assert "1 item(s) with a bounty, 1 with explicit willingness to pay" in signal.reason


def test_would_pay_in_a_comment_is_medium_even_with_few_comments():
    evidence = [{"evidence_id": "a", "title": "x", "body": "", "comment_count": 0,
                 "comments": [{"body": "Honestly I'd be willing to pay for a hosted version."}]}]
    signal = WillingnessToPaySignal(**detect_wtp_signal(_card(["a"]), evidence))
    assert signal.signal_type == "explicit_payment"
    assert signal.strength == "medium"


def test_bug_bounty_program_text_is_not_a_bounty():
    evidence = [{"evidence_id": "a", "title": "Crash", "labels": ["bug"],
                 "body": "Please report vulnerabilities through our bug bounty program."}]
    signal = detect_wtp_signal(_card(["a"]), evidence)
    assert signal["signal_type"] != "bounty"


def test_llm_pricing_hypothesis_is_not_explicit_payment():
    """The card's own pricing text must not count as a user saying they'd pay."""
    card = {**_card(["a"]), "pricing_hypothesis": "Pro version at $9/mo; paid plan for teams."}
    evidence = [{"evidence_id": "a", "title": "x", "body": "slow"}]
    signal = detect_wtp_signal(card, evidence)
    assert signal["signal_type"] not in {"explicit_payment", "bounty"}
    assert "Direct payment" not in signal["reason"]
