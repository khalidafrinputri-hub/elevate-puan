from app.engines.pipeline import run_recommendation_pipeline
from app.engines.relevance import compute_relevance_scores, compute_relevance_with_reason, tokenize


def pb(pid, title, summary="", when_to_use=""):
    return {
        "id": pid,
        "title": title,
        "summary": summary,
        "when_to_use": when_to_use,
        "problem_type": "weak_retention",
        "problem_labels": ["weak_retention"],
        "cost_level": 0,
        "cost_estimated": 0,
        "time_needed": "3 jam/minggu",
        "skill_needed": "medium",
        "team_size": "solo,small_team,large_team",
        "metric": "Jumlah pembelian ulang",
        "steps": ["Langkah 1", "Langkah 2"],
    }


CATALOG = [
    pb("PB-001", "Strategi Pengingat Pembelian Ulang",
       "Mengingatkan pelanggan lama agar membeli lagi.",
       "Pelanggan jarang kembali dan tidak ada pengingat pembelian."),
    pb("PB-002", "Penanganan Keluhan Pelanggan",
       "Menangani keluhan agar pelanggan tidak kecewa.",
       "Ada keluhan berulang dari pelanggan."),
    pb("PB-003", "Program Hadiah Pelanggan Tetap",
       "Memberi hadiah kecil kepada pelanggan tetap.",
       "Pelanggan tetap belum merasa dihargai."),
]

CERITA = "Pelanggan membeli sekali lalu jarang kembali, saya tidak punya cara mengingatkan mereka untuk membeli lagi."


def test_stemming_connects_word_variants():
    assert tokenize("membeli")[0] == tokenize("pembelian")[0]


def test_most_relevant_playbook_gets_highest_score():
    scores = compute_relevance_scores(CERITA, CATALOG)
    assert scores["PB-001"] == 1.0
    assert scores["PB-001"] > scores["PB-002"]
    assert scores["PB-001"] > scores["PB-003"]


def test_short_text_returns_no_scores():
    assert compute_relevance_scores("jualan", CATALOG) == {}
    assert compute_relevance_scores(None, CATALOG) == {}
    assert compute_relevance_scores("", CATALOG) == {}


def test_text_without_any_match_returns_no_scores():
    assert compute_relevance_scores("zzz qqq xxx www vvv", CATALOG) == {}


def test_scores_are_between_zero_and_one():
    scores = compute_relevance_scores(CERITA, CATALOG)
    assert all(0 <= value <= 1 for value in scores.values())


def make_request(user_context):
    return {
        "mode": "initial",
        "business_context": {"business_id": "b1", "user_context": user_context},
        "constraints": {"hours_per_week": 10, "team_size": 1, "digital_skill": "medium"},
        "financial_readiness": {"recommended_budget": 100000, "growth_level": 1},
        "diagnosis": {"primary_problem": "weak_retention", "problem_labels": ["weak_retention"]},
        "experiment_history": [],
        "playbooks": CATALOG,
    }


def test_pipeline_ranks_relevant_playbook_first_and_breaks_ties():
    result = run_recommendation_pipeline(make_request(CERITA))

    assert result["diagnostics"]["relevance_used"] is True
    assert result["recommendations"][0]["playbook_id"] == "PB-001"

    scores = [item["score"] for item in result["recommendations"]]
    assert len(set(scores)) == len(scores)


def test_pipeline_without_context_keeps_old_behavior():
    result = run_recommendation_pipeline(make_request(None))

    assert result["diagnostics"]["relevance_used"] is False
    assert len({item["score"] for item in result["recommendations"]}) == 1
    assert [item["playbook_id"] for item in result["recommendations"]] == ["PB-001", "PB-002", "PB-003"]


def test_explicit_semantic_scores_take_precedence():
    result = run_recommendation_pipeline(
        make_request(CERITA),
        semantic_scores={"PB-003": 1.0, "PB-001": 0.0, "PB-002": 0.0},
    )

    assert result["diagnostics"]["relevance_used"] is False
    assert result["recommendations"][0]["playbook_id"] == "PB-003"


def test_reason_explains_why_relevance_is_inactive():
    assert compute_relevance_with_reason(None, CATALOG)[1] == "no_text"
    assert compute_relevance_with_reason("   ", CATALOG)[1] == "no_text"
    assert compute_relevance_with_reason("jualan", CATALOG)[1] == "too_short"
    assert compute_relevance_with_reason("zzz qqq xxx www vvv", CATALOG)[1] == "no_match"
    assert compute_relevance_with_reason(CERITA, CATALOG)[1] == "ok"


def test_pipeline_reports_reason_in_diagnostics():
    assert run_recommendation_pipeline(make_request(CERITA))["diagnostics"]["relevance_reason"] == "ok"
    assert run_recommendation_pipeline(make_request(None))["diagnostics"]["relevance_reason"] == "no_text"
    assert run_recommendation_pipeline(make_request("jualan"))["diagnostics"]["relevance_reason"] == "too_short"
