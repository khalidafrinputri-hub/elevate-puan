
import sys
from types import ModuleType
from unittest.mock import patch

import numpy as np
import pytest

# Simulasi Sentence Transformer tanpa memuat model asli.
fake_module = ModuleType("sentence_transformers")
fake_module.SentenceTransformer = None

with patch.dict(sys.modules, {
    "sentence_transformers": fake_module
}):
    from app.semantic import embedding


@pytest.fixture
def setup_cache(monkeypatch):
    calls = []

    def fake_encode(texts):
        calls.append(tuple(texts))

        vectors = [
            [0.0, 1.0] if "produk" in text.lower()
            else [1.0, 0.0]
            for text in texts
        ]

        return np.array(vectors, dtype=float)

    monkeypatch.setattr(
        embedding,
        "encode_texts",
        fake_encode,
    )

    embedding.get_catalog_embeddings.cache_clear()

    yield calls

    embedding.get_catalog_embeddings.cache_clear()


def sample_playbooks():
    return [
        {
            "id": "PB-001",
            "when_to_use": "Promosi usaha",
            "summary": "Menjangkau pelanggan baru",
        },
        {
            "id": "PB-002",
            "when_to_use": "Produk stagnan",
            "summary": "Mengembangkan variasi produk",
        },
    ]


def test_catalog_cache_hit(setup_cache):
    playbooks = sample_playbooks()

    first = embedding.calculate_semantic_scores(
        "Produk saya stagnan",
        playbooks,
    )

    second = embedding.calculate_semantic_scores(
        "Produk saya stagnan",
        playbooks,
    )

    assert first == second
    assert len(setup_cache) == 3

    info = embedding.get_catalog_embeddings.cache_info()

    assert info.hits == 1
    assert info.misses == 1


def test_catalog_cache_invalidation(setup_cache):
    playbooks = sample_playbooks()

    embedding.calculate_semantic_scores(
        "Produk saya stagnan",
        playbooks,
    )

    playbooks[0]["summary"] = "Mengembangkan produk"

    embedding.calculate_semantic_scores(
        "Produk saya stagnan",
        playbooks,
    )

    info = embedding.get_catalog_embeddings.cache_info()

    assert info.misses == 2
    assert len(setup_cache) == 4


def test_different_user_story(setup_cache):
    playbooks = sample_playbooks()

    first = embedding.calculate_semantic_scores(
        "Produk stagnan",
        playbooks,
    )

    second = embedding.calculate_semantic_scores(
        "Promosi usaha",
        playbooks,
    )

    assert first != second
    assert len(setup_cache) == 3


def test_score_contract(setup_cache):
    result = embedding.calculate_semantic_scores(
        "Produk stagnan",
        sample_playbooks(),
    )

    assert set(result) == {"PB-001", "PB-002"}

    assert all(
        isinstance(score, float)
        and 0 <= score <= 1
        for score in result.values()
    )


def test_empty_story(setup_cache):
    assert embedding.calculate_semantic_scores(
        "",
        sample_playbooks(),
    ) == {}

    assert len(setup_cache) == 0


def test_empty_catalog(setup_cache):
    assert embedding.calculate_semantic_scores(
        "Produk stagnan",
        [],
    ) == {}

    assert len(setup_cache) == 0
