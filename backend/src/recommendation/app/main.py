import os
import secrets

from fastapi import FastAPI, HTTPException, Header, Depends

from .engines.pipeline import run_recommendation_pipeline
from .schemas.recommendation import (
    RecommendationRequest,
    RecommendationResponse,
)

app = FastAPI(
    title="Elevate Puan Recommendation Engine",
    description=(
        "Stateless recommendation service. Next.js prepares and validates "
        "business data; this service evaluates the supplied candidates."
    ),
    version="1.1.0",
)


@app.get("/")
def root():
    return {
        "success": True,
        "message": "Elevate Puan Recommendation Engine is running.",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "recommendation-engine",
    }


def verify_engine_token(
    x_engine_token: str | None = Header(default=None),
):
    expected_token = os.getenv("ENGINE_TOKEN", "").strip()

    require_token = os.getenv("REQUIRE_ENGINE_TOKEN", "false").strip().lower() == "true"

    if not expected_token:
        if require_token:
            raise HTTPException(
                status_code=503,
                detail="Engine authentication is not configured.",
            )
        return

    if not x_engine_token or not secrets.compare_digest(
        x_engine_token.encode("utf-8"),
        expected_token.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid engine token.",
        )


@app.post(
    "/recommendations",
    response_model=RecommendationResponse,
    summary="Generate experiment recommendations",
    dependencies=[Depends(verify_engine_token)],
)

def generate_recommendations(
    request: RecommendationRequest,
) -> RecommendationResponse:
    """Validate the request, run the deterministic engine, and return results.

    This endpoint intentionally does not access Supabase, call Gemini, or
    persist proposals. Those responsibilities belong to the Next.js layer.
    """
    try:
        semantic_scores = request.semantic_scores

        semantic_enabled = (
            os.getenv("ENABLE_SEMANTIC_EMBEDDING", "false").strip().lower() == "true"
        )

        # Hitung semantic scores hanya jika model diaktifkan,
        # belum ada skor eksternal, dan cerita pengguna tersedia.
        if (
            semantic_enabled
            and request.mode == "initial"
            and semantic_scores is None
            and request.story_text
            and request.story_text.strip()
        ):
            # Lazy import agar backend existing tidak membutuhkan
            # Sentence Transformer ketika fitur dinonaktifkan.
            from .semantic.embedding import calculate_semantic_scores

            playbooks = [playbook.model_dump() for playbook in request.playbooks]

            semantic_scores = calculate_semantic_scores(
                request.story_text,
                playbooks,
            )

        result = run_recommendation_pipeline(
            request=request,
            semantic_scores=semantic_scores,
            max_results=3,
        )

        return RecommendationResponse.model_validate(result)

    except ValueError as exc:
        # Business/input errors that pass the structural schema but cannot
        # be processed by the engine are reported as a client error.
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        # Keep internal implementation details out of the public response.
        raise HTTPException(
            status_code=500,
            detail="Recommendation engine gagal memproses permintaan.",
        ) from exc
