"""Solo-founder fit scoring."""

from app.commercial.schemas import SoloFit
from app.commercial.solo_fit import score_solo_fit
from app.nodes.report_write import _solo_fit_lines, _solo_ranking_lines


def _card(**overrides):
    card = {
        "opportunity_id": "opp_1",
        "title": "Cache warmer for CI",
        "target_user": "maintainers of mid-size repos",
        "best_product_form": "GitHub Action",
        "migration_cost": "low",
        "score_json": {"build_feasibility": 8, "distribution_feasibility": 7},
        "evidence_ids": ["a"],
    }
    card.update(overrides)
    return card


EVIDENCE = [{"evidence_id": "a", "title": "Slow cache", "labels": ["bounty"], "body": ""}]


def test_quick_solo_build_with_bounty():
    fit = SoloFit(**score_solo_fit(_card(), EVIDENCE))
    assert fit.verdict == "solo_quick"
    assert fit.bounty_issues == 1
    assert any("bounty" in r for r in fit.reasons)
    assert any("self-serve" in r for r in fit.reasons)
    assert fit.score >= 65


def test_enterprise_framing_blocks_quick_even_if_buildable():
    card = _card(target_user="enterprise security teams needing SSO and SOC 2 compliance")
    fit = score_solo_fit(card, EVIDENCE)
    assert fit["verdict"] != "solo_quick"
    assert any("high-touch" in b and "compliance" in b and "enterprise identity" in b
               for b in fit["blockers"])


def test_enterprise_words_in_evidence_only_do_not_penalise():
    evidence = [{"evidence_id": "a", "title": "x", "body": "enterprise RBAC SSO audit", "labels": []}]
    fit = score_solo_fit(_card(), evidence)
    assert not any("high-touch" in b for b in fit["blockers"])


def test_slow_build_is_never_quick():
    card = _card(score_json={"build_feasibility": 5, "distribution_feasibility": 10})
    fit = score_solo_fit(card, EVIDENCE)
    assert fit["verdict"] != "solo_quick"
    assert any("weeks-scale" in b for b in fit["blockers"])


def test_short_acronyms_need_word_boundaries():
    """'sso' inside 'lesson' or 'cli' inside 'client' must not match."""
    card = _card(title="Lesson planner client", best_product_form="hosted web app")
    fit = score_solo_fit(card, [])
    assert not fit["blockers"] or not any("enterprise identity" in b for b in fit["blockers"])
    assert not any("self-serve" in r for r in fit["reasons"])


def test_missing_scores_default_to_middle():
    fit = score_solo_fit({"opportunity_id": "o", "evidence_ids": []}, [])
    assert 0 <= fit["score"] <= 100
    assert fit["verdict"] in {"solo_possible", "not_solo"}


def test_report_ranks_by_solo_fit():
    cards = [{"opportunity_id": "low", "title": "Low | pipe"}, {"opportunity_id": "high", "title": "High"}]
    fits = {"low": {"score": 20, "verdict": "not_solo"},
            "high": {"score": 80, "verdict": "solo_quick", "bounty_issues": 2}}
    lines = _solo_ranking_lines(cards, fits)
    rows = [line for line in lines if line.startswith("| 1 ") or line.startswith("| 2 ")]
    assert rows[0].startswith("| 1 | High | 80 | quick solo build | bounty x2 |")
    assert "Low \\| pipe" in rows[1]
    assert _solo_fit_lines(None) == []
    assert _solo_fit_lines({"score": 80, "verdict": "solo_quick", "reasons": ["r"], "blockers": ["b"]})[1:4] == [
        "- Score: 80 (quick solo build)", "- For: r", "- Against: b"]
