"""Benchmark topic profile tests."""

from app.eval.topic_profiles import list_profiles, resolve_profile


def test_resolve_profile_by_alias():
    profile = resolve_profile(topic="RAG evaluation")

    assert profile.profile_id == "rag_evaluation"
    assert profile.queries
    assert any("langfuse" in query for query in profile.queries)


def test_resolve_profile_falls_back_to_generic():
    profile = resolve_profile(topic="vector database")

    assert profile.profile_id == "generic"
    assert any("{topic}" in query for query in profile.queries)
    assert any("vector database" in query for query in profile.render_queries("vector database"))


def test_list_profiles_includes_benchmark_profiles():
    profiles = list_profiles()

    assert "rag_evaluation" in profiles
    assert "mcp_tools" in profiles
    assert "generic" in profiles


def test_solopreneur_profile_targets_payment_and_bounty_signals():
    profile = list_profiles()["solopreneur"]
    queries = profile.render_queries("obsidian")
    assert all(query.startswith("obsidian ") for query in queries)
    assert any('"would pay"' in query for query in queries)
    assert any("label:bounty" in query for query in queries)
    assert resolve_profile(topic="indie hacker").profile_id == "solopreneur"


def test_only_solopreneur_profile_is_global_first():
    profiles = list_profiles()
    assert profiles["solopreneur"].global_first is True
    assert not any(p.global_first for pid, p in profiles.items() if pid != "solopreneur")


def test_only_solopreneur_profile_promotes_payment_signals():
    profiles = list_profiles()
    assert profiles["solopreneur"].promote_payment_signals is True
    assert not any(p.promote_payment_signals for pid, p in profiles.items() if pid != "solopreneur")
