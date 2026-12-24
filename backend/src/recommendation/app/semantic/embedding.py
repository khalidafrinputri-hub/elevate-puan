
from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer


MODEL_NAME = (
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)


# Cache model dalam satu proses Python.
@lru_cache(maxsize=1)
def get_model():
    return SentenceTransformer(
        MODEL_NAME,
        device="cpu",
    )


# Struktur teks tetap mengikuti hasil eksperimen sebelumnya.
def build_playbook_text(playbook):
    fields = [
        ("Kondisi yang cocok", "when_to_use"),
        ("Ringkasan strategi", "summary"),
    ]

    parts = []

    for label, key in fields:
        value = playbook.get(key)

        if value:
            parts.append(f"{label}: {value}")

    return ". ".join(parts)


# Konfigurasi embedding tetap sama.
def encode_texts(texts):
    return get_model().encode(
        texts,
        batch_size=4,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


# Cache embedding katalog berdasarkan isi teks.
# Perubahan teks katalog otomatis menghasilkan cache miss.
@lru_cache(maxsize=1)
def get_catalog_embeddings(playbook_texts):
    embeddings = encode_texts(list(playbook_texts))
    embeddings.setflags(write=False)
    return embeddings


# Menghasilkan semantic scores sesuai kontrak engine.
def calculate_semantic_scores(story_text, playbooks):
    if not isinstance(story_text, str) or not story_text.strip():
        return {}

    if not playbooks:
        return {}

    playbook_ids = [
        str(playbook["id"])
        for playbook in playbooks
    ]

    playbook_texts = tuple(
        build_playbook_text(playbook)
        for playbook in playbooks
    )

    playbook_embeddings = get_catalog_embeddings(
        playbook_texts
    )

    user_embedding = encode_texts(
        [story_text.strip()]
    )

    similarities = np.dot(
        playbook_embeddings,
        user_embedding.T,
    ).flatten()

    similarities = np.clip(
        similarities,
        0.0,
        1.0,
    )

    return {
        playbook_id: float(score)
        for playbook_id, score in zip(
            playbook_ids,
            similarities,
        )
    }
