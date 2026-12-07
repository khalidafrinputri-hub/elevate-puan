from functools import lru_cache

import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = (

    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)


# Memuat model satu kali dalam setiap proses Python.
@lru_cache(maxsize=1)
def get_model():
    return SentenceTransformer(MODEL_NAME, device="cpu")


# Menggabungkan teks berdasarkan struktur playbook Supabase.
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


# Mengubah teks menjadi embedding.
def encode_texts(texts):
    return get_model().encode(
        texts,
        batch_size=4,
        normalize_embeddings=True,
        show_progress_bar=False,
    )


# Menghitung semantic similarity untuk seluruh playbook.
def calculate_semantic_scores(story_text, playbooks):
    if not isinstance(story_text, str) or not story_text.strip():
        return {}

    if not playbooks:
        return {}

    playbook_ids = [str(p["id"]) for p in playbooks]

    playbook_texts = [
        build_playbook_text(p)
        for p in playbooks
    ]

    playbook_embeddings = encode_texts(playbook_texts)
    user_embedding = encode_texts([story_text.strip()])

    similarities = np.dot(
        playbook_embeddings,
        user_embedding.T,
    ).flatten()

    # Menyesuaikan rentang skor dengan pipeline existing.
    similarities = np.clip(similarities, 0.0, 1.0)

    return {
        playbook_id: float(score)
        for playbook_id, score in zip(
            playbook_ids, similarities
        )
    }
