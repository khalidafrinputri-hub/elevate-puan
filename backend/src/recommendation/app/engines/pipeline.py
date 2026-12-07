# Menyatukan modul Recommendation Engine:
# Normalizer -> Eligibility -> Feasibility -> Scoring -> Ranking

import math
from typing import Any

from .normalizer import (
    normalize_playbook,
    normalize_constraints,
)

from .eligibility import filter_eligible_playbooks
from .feasibility import evaluate_feasibility
from .scoring import score_candidate
from .ranking import rank_candidates
from .relevance import compute_relevance_with_reason
from ..schemas.recommendation import RecommendationResponse


def _to_dict(value: Any) -> dict:
    """Menerima payload berupa dict maupun Pydantic model."""
    if hasattr(value, "model_dump"):
        return value.model_dump()

    if isinstance(value, dict):
        return value

    raise TypeError("Request harus berupa dict atau Pydantic model.")


def _get_diagnosis_labels(request: dict) -> list[str]:
    """Mengambil ID problem label sesuai mode rekomendasi."""
    mode = request.get("mode")

    if mode == "initial":
        diagnosis = request.get("diagnosis") or {}
        return diagnosis.get("problem_labels") or []

    if mode == "next_growth":
        diagnosis = request.get("next_growth_diagnosis") or {}
        return diagnosis.get("problem_labels") or []

    return []


# Status eksperimen yang dianggap "sudah dijalankan".
# Eksperimen yang dihentikan atau kedaluwarsa tidak dihitung,
# sehingga strateginya masih boleh dicoba lagi.
RAN_STATUSES = {"active", "running", "completed"}


def _get_ran_playbook_ids(request: dict) -> set[str]:
    """Mengambil ID playbook yang sedang atau sudah dijalankan user."""
    ids = set()

    for item in request.get("experiment_history") or []:
        playbook_id = item.get("playbook_id")
        status = item.get("status")

        if not playbook_id or status not in RAN_STATUSES:
            continue

        ids.add(str(playbook_id))

    return ids


def _failed_checks(checks: dict, status: str) -> list[str]:
    """Nama pemeriksaan feasibility (skill, team, time) yang berstatus tertentu."""
    return [name for name, check in checks.items() if check.get("status") == status]


def _required_hours(playbook: dict):
    """Jam per minggu yang dibutuhkan Playbook (batas atas bila berupa rentang)."""
    analysis = playbook.get("time_analysis") or {}
    hours = analysis.get("max_hours_per_week")
    return hours if hours is not None else analysis.get("hours_per_week")


def _get_recommended_budget(financial):
    """
    Mengambil recommended_budget dengan validasi.
    Nilai harus berupa angka finite dan tidak negatif.
    """

    raw_budget = financial.get("recommended_budget")

    if isinstance(raw_budget, bool) or raw_budget is None:
        raise ValueError("Recommended budget tidak valid.")

    try:
        budget = float(raw_budget)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Recommended budget harus berupa angka.")

    if not math.isfinite(budget) or budget < 0:
        raise ValueError("Recommended budget tidak boleh negatif atau non-finite.")

    return budget


def _validate_semantic_scores(semantic_scores):
    """
    Memastikan semantic_scores berupa dict dengan skor
    numerik finite dalam rentang 0 sampai 1.
    None berarti skor belum tersedia.
    """

    if semantic_scores is None:
        return {}

    if not isinstance(semantic_scores, dict):
        raise ValueError("semantic_scores harus berupa dictionary.")

    validated = {}

    for playbook_id, raw_score in semantic_scores.items():

        if not isinstance(playbook_id, str) or not playbook_id.strip():
            raise ValueError("ID Playbook pada semantic_scores tidak valid.")

        if raw_score is None:
            validated[playbook_id] = None
            continue

        if isinstance(raw_score, bool):
            raise ValueError("Semantic score harus berupa angka.")

        try:
            score = float(raw_score)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Semantic score harus berupa angka.")

        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Semantic score harus berada pada rentang 0 sampai 1.")

        validated[playbook_id] = score

    return validated


def run_recommendation_pipeline(
    request: Any,
    semantic_scores: dict[str, float] | None = None,
    max_results: int = 3,
) -> dict[str, Any]:
    """Menjalankan keseluruhan Recommendation Engine."""

    payload = _to_dict(request)

    if payload.get("mode") not in ("initial", "next_growth"):
        raise ValueError("Mode rekomendasi tidak valid.")

    if (
        isinstance(max_results, bool)
        or not isinstance(max_results, int)
        or max_results < 1
    ):
        raise ValueError("max_results harus berupa integer minimal 1.")

    semantic_scores = _validate_semantic_scores(semantic_scores)

    # =========================================
    # 1. AMBIL DATA INPUT
    # =========================================

    business_context = payload.get("business_context") or {}
    constraints_input = payload.get("constraints") or {}
    financial = payload.get("financial_readiness") or {}

    diagnosis_labels = _get_diagnosis_labels(payload)

    recommended_budget = _get_recommended_budget(financial)

    # =========================================
    # 2. NORMALISASI
    # =========================================

    constraints = normalize_constraints(constraints_input)

    playbooks = [
        normalize_playbook(playbook)
        for playbook in payload.get("playbooks", [])
    ]

    # =========================================
    # 2B. KECUALIKAN PLAYBOOK YANG SUDAH DIJALANKAN
    # =========================================

    ran_ids = _get_ran_playbook_ids(payload)
    already_run = []

    if ran_ids:
        remaining = []

        for playbook in playbooks:
            if str(playbook.get("id")) in ran_ids:
                already_run.append({
                    "playbook_id": playbook.get("id"),
                    "title": playbook.get("title"),
                    "eligible": False,
                    "reasons": [
                        "Playbook ini sudah pernah dijalankan oleh user."
                    ],
                })
            else:
                remaining.append(playbook)

        playbooks_for_eligibility = remaining
    else:
        playbooks_for_eligibility = playbooks

    # =========================================
    # 3. ELIGIBILITY
    # =========================================

    eligibility_result = filter_eligible_playbooks(
        playbooks=playbooks_for_eligibility,
        diagnosis_labels=diagnosis_labels,
        recommended_budget=recommended_budget,
        growth_level=financial.get("growth_level"),
    )

    eligible_playbooks = eligibility_result["eligible"]
    rejected_candidates = list(eligibility_result["rejected"]) + already_run
    eligibility_review = eligibility_result["needs_review"]

    # =========================================
    # 3B. RELEVANSI TEKS
    # =========================================
    # Bila pemanggil tidak memberi semantic_scores sendiri, nilai komponen
    # "relevansi semantik" dihitung dari kecocokan kata antara situasi user
    # (business_context.user_context) dan isi playbook. Bila teks user terlalu
    # sedikit atau tidak ada yang cocok, skor tidak dibedakan (seperti sebelumnya).

    relevance_used = False
    relevance_reason = "external_scores" if semantic_scores else "no_text"

    if not semantic_scores:
        text_scores, relevance_reason = compute_relevance_with_reason(
            business_context.get("user_context"),
            eligible_playbooks,
            corpus=playbooks,
        )

        if text_scores:
            semantic_scores = text_scores
            relevance_used = True

    # =========================================
    # 4. FEASIBILITY & SCORING
    # =========================================

    scored_candidates = []
    validated_playbooks = []
    feasibility_review = []

    for playbook in eligible_playbooks:

        # -------------------------------------
        # 4A. FEASIBILITY
        # -------------------------------------

        feasibility = evaluate_feasibility(
            playbook=playbook,
            constraints=constraints,
        )

        if feasibility["status"] == "needs_review":
            feasibility_review.append({
                "playbook_id": playbook.get("id"),
                "title": playbook.get("title"),
                "status": "needs_review",
                "needs_review_checks": _failed_checks(feasibility["checks"], "needs_review"),
                "checks": feasibility["checks"],
            })
            continue

        if not feasibility["is_feasible"]:
            rejected_candidates.append({
                "playbook_id": playbook.get("id"),
                "title": playbook.get("title"),
                "eligible": True,
                "feasible": False,
                "failed_checks": _failed_checks(feasibility["checks"], "not_feasible"),
                "required_hours_per_week": _required_hours(playbook),
                "available_hours_per_week": constraints.get("hours_per_week"),
                "reasons": [
                    check["reason"]
                    for check in feasibility["checks"].values()
                    if check.get("reason")
                    and check.get("status") == "not_feasible"
                ],
            })
            continue

        # Hanya simpan kandidat yang lolos Feasibility.
        validated_playbooks.append(playbook)

        # -------------------------------------
        # 4B. SCORING
        # -------------------------------------

        score_result = score_candidate(
            playbook=playbook,
            diagnosis_labels=diagnosis_labels,
            business_stage=business_context.get("business_stage"),
            recommended_budget=recommended_budget,
            feasibility=feasibility,
            semantic_similarity=semantic_scores.get(
                playbook.get("id")
            ),
        )

        scored_candidates.append(score_result)

    # =========================================
    # 5. RANKING
    # =========================================

    ranking_result = rank_candidates(
        scored_candidates=scored_candidates,
        playbooks=validated_playbooks,
        max_results=max_results,
    )

    # =========================================
    # 6. OUTPUT
    # =========================================

    # Validasi kontrak output sebelum hasil dikirim ke pemanggil.
    response_payload = {
        "status": ranking_result["status"],
        "mode": payload["mode"],
        "recommendations": ranking_result["recommendations"],
        "eligible_candidate_count": len(eligible_playbooks),
        "feasible_candidate_count": len(scored_candidates),
        "returned_count": ranking_result["returned_count"],
        "diagnostics": {
            "total_playbooks": len(playbooks),
            "relevance_used": relevance_used,
            "relevance_reason": relevance_reason,
            "rejected_candidates": rejected_candidates,
            "feasibility_review": feasibility_review,
            "eligibility_review": eligibility_review,
        },
    }

    return RecommendationResponse.model_validate(
        response_payload
    ).model_dump()
