from app.engines.pipeline import run_recommendation_pipeline


def make_playbook(playbook_id, title):
    return {
        "id": playbook_id,
        "title": title,
        "problem_type": "capacity_limit",
        "problem_labels": ["capacity_limit"],
        "cost_level": 0,
        "cost_estimated": 0,
        "time_needed": "3 jam/minggu",
        "skill_needed": "medium",
        "team_size": "solo,small_team,large_team",
        "metric": "Jumlah langkah kerja",
        "steps": ["Langkah 1", "Langkah 2"],
    }


def make_request(history=None):
    return {
        "mode": "initial",
        "business_context": {"business_id": "business-1"},
        "constraints": {
            "hours_per_week": 10,
            "team_size": 1,
            "digital_skill": "medium",
        },
        "financial_readiness": {
            "recommended_budget": 100000,
            "growth_level": 1,
        },
        "diagnosis": {
            "primary_problem": "capacity_limit",
            "problem_labels": ["capacity_limit"],
        },
        "experiment_history": history or [],
        "playbooks": [
            make_playbook("PB-001", "Strategi Satu"),
            make_playbook("PB-002", "Strategi Dua"),
            make_playbook("PB-003", "Strategi Tiga"),
        ],
    }


def returned_ids(result):
    return [item["playbook_id"] for item in result["recommendations"]]


def test_without_history_all_playbooks_can_be_recommended():
    result = run_recommendation_pipeline(make_request())

    assert sorted(returned_ids(result)) == ["PB-001", "PB-002", "PB-003"]


def test_completed_playbook_is_not_recommended_again():
    history = [
        {"experiment_id": "e1", "playbook_id": "PB-001", "status": "completed"}
    ]

    result = run_recommendation_pipeline(make_request(history))

    assert "PB-001" not in returned_ids(result)
    assert sorted(returned_ids(result)) == ["PB-002", "PB-003"]


def test_active_playbook_is_not_recommended_again():
    history = [
        {"experiment_id": "e1", "playbook_id": "PB-002", "status": "active"}
    ]

    result = run_recommendation_pipeline(make_request(history))

    assert "PB-002" not in returned_ids(result)


def test_stopped_playbook_can_be_recommended_again():
    history = [
        {"experiment_id": "e1", "playbook_id": "PB-003", "status": "stopped"}
    ]

    result = run_recommendation_pipeline(make_request(history))

    assert "PB-003" in returned_ids(result)


def test_history_without_playbook_id_is_ignored():
    history = [{"experiment_id": "e1", "status": "completed"}]

    result = run_recommendation_pipeline(make_request(history))

    assert len(returned_ids(result)) == 3


def test_excluded_playbook_is_listed_in_diagnostics():
    history = [
        {"experiment_id": "e1", "playbook_id": "PB-001", "status": "completed"}
    ]

    result = run_recommendation_pipeline(make_request(history))
    rejected = result["diagnostics"]["rejected_candidates"]

    assert any(
        item["playbook_id"] == "PB-001"
        and "sudah pernah dijalankan" in item["reasons"][0]
        for item in rejected
    )


def test_all_playbooks_already_run_returns_no_candidates():
    history = [
        {"experiment_id": f"e{i}", "playbook_id": f"PB-00{i}", "status": "completed"}
        for i in (1, 2, 3)
    ]

    result = run_recommendation_pipeline(make_request(history))

    assert result["status"] == "no_eligible_candidates"
    assert result["returned_count"] == 0
