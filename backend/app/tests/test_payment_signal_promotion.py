"""Direct payment signals: noise filtering and classifier promotion."""

from app.commercial.wtp_signal import direct_payment_signal, payment_noise
from app.nodes.issue_classify import issue_classify, promote_payment_signals


def _issue(eid, title, body="", labels=None, comments=None, value="low_value"):
    return {"evidence_id": eid, "title": title, "body": body, "labels": labels or [],
            "comments": comments or [], "value_class": value, "value_level": value,
            "category": "feature request", "should_extract_pain": value == "high_value"}


def test_real_signals():
    assert direct_payment_signal(_issue("a", "Add OIDC", labels=["💎 Bounty"])) == "bounty"
    assert direct_payment_signal(_issue("b", "[Bounty $850] ci: sync jobs", labels=["bounty"])) == "bounty"
    assert direct_payment_signal(
        _issue("c", "Export", comments=[{"body": "We'd happily pay for this feature"}])) == "explicit_payment"


def test_noise_is_not_a_payment_signal():
    farms = [
        _issue("a", "MISSION_001 — First Real USDC Bounty", labels=["bounty"]),
        _issue("b", "[50 MRG] Actions: list and send_goal stubs", labels=["bounty"]),
    ]
    meta = [
        _issue("c", "[experiment] Family health vault - willingness-to-pay landing", body="would pay?"),
        _issue("d", "Pricing", body="Build a landing page to see who would pay"),
    ]
    for item in farms:
        assert payment_noise(item) == "token/crypto bounty farm"
        assert direct_payment_signal(item) is None
    for item in meta:
        assert "discusses" in payment_noise(item)
        assert direct_payment_signal(item) is None


def test_paid_version_product_name_is_not_would_pay():
    assert direct_payment_signal(_issue("a", "Issue with Quick Actions - Image Kit (Paid version)")) is None


def test_promotion_makes_payment_issues_high_value_and_first():
    issues = [
        _issue("plain", "Docs typo", value="high_value"),
        _issue("pay", "Export", comments=[{"body": "I would pay for this"}]),
        _issue("farm", "[50 MRG] stubs", labels=["bounty"]),
        _issue("bounty", "OIDC login", labels=["bounty"]),
    ]
    out = promote_payment_signals(issues)
    assert [i["evidence_id"] for i in out] == ["bounty", "pay", "plain", "farm"]
    assert out[0]["value_class"] == "high_value" and out[0]["should_extract_pain"] is True
    assert out[0]["category"] == "direct payment signal: bounty attached"
    assert "classifier said: feature request" in out[1]["reason"]
    assert out[3]["value_class"] == "low_value"   # noise is left as classified


def test_issue_classify_promotes_only_when_profile_asks(monkeypatch):
    issue = _issue("pay", "Export to CSV", comments=[{"body": "Would pay for this"}])
    base = {"raw_issues": [issue], "errors": []}

    plain = issue_classify(base)
    assert plain["classified_issues"][0]["value_class"] == "low_value"

    promoted = issue_classify({**base, "benchmark_profile": {"promote_payment_signals": True}})
    assert promoted["classified_issues"][0]["value_class"] == "high_value"
    assert [i["evidence_id"] for i in promoted["high_value_issues"]] == ["pay"]


def test_bounty_board_repo_is_noise():
    item = {**_issue("a", "BCOS v2: Reusable GitHub Action for any repo", labels=["bounty"]),
            "repo_name": "rustchain-bounties",
            "source_url": "https://github.com/Scottcjn/rustchain-bounties/issues/2291"}
    assert payment_noise(item).startswith("bounty-board repo")
    assert direct_payment_signal(item) is None
