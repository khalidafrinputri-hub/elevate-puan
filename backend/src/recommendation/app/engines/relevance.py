# Relevansi teks antara situasi user dan isi playbook.
#
# Cara kerja (sederhana dan dapat dijelaskan):
# 1. Teks situasi user (cerita, deskripsi usaha, jawaban Assessment) dan teks tiap
#    playbook (judul, ringkasan, kapan dipakai) dipecah menjadi kata penting.
# 2. Kata yang jarang muncul di katalog diberi bobot lebih besar (TF-IDF),
#    jadi "pembelian ulang" lebih menentukan daripada kata umum seperti "produk".
# 3. Kemiripan dihitung dengan cosine similarity (0 sampai 1), lalu dibagi dengan
#    kemiripan tertinggi di antara kandidat, sehingga kandidat paling relevan = 1.
#
# Ini pencocokan KATA, bukan pemahaman makna. Sinonim yang tidak berbagi kata
# tidak terdeteksi. Bila teks user terlalu sedikit atau tidak ada yang cocok,
# fungsi mengembalikan {} sehingga skor tidak dibedakan (bukan menebak).

import math
import re
from collections import Counter
from typing import Any

MIN_QUERY_TOKENS = 4
MIN_TOP_SIMILARITY = 0.05
TITLE_REPEAT = 2

STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "untuk", "dengan", "pada", "dalam", "atau",
    "ini", "itu", "saya", "aku", "kami", "kita", "anda", "kamu", "mereka", "ada",
    "adalah", "akan", "sudah", "belum", "masih", "juga", "agar", "supaya", "karena",
    "sebab", "tetapi", "tapi", "namun", "hanya", "saja", "lebih", "sangat", "cukup",
    "bisa", "dapat", "harus", "perlu", "ingin", "mau", "oleh", "bagi", "para",
    "tidak", "bukan", "jangan", "tanpa", "sebagai", "seperti", "yaitu", "yakni",
    "serta", "lalu", "kemudian", "setelah", "sebelum", "saat", "ketika", "jika",
    "bila", "apabila", "maka", "sehingga", "antara", "secara", "setiap", "semua",
    "banyak", "sedikit", "beberapa", "satu", "dua", "tiga", "usaha", "bisnis",
    "pemilik", "mulai", "sering", "kadang", "terus", "sekali", "sama", "lain",
    "hal", "cara", "bagian", "terlalu", "mengenai", "tentang", "sudah", "pun",
}

_PREFIXES = ("meng", "meny", "peng", "peny", "mem", "men", "pem", "pen", "ber", "ter", "per", "me", "pe", "di", "ke", "se")
_SUFFIXES = ("kan", "nya", "lah", "kah", "an", "i")


def _stem(word: str) -> str:
    """Pemotong awalan dan akhiran sederhana agar 'membeli' dan 'pembelian' bertemu di 'beli'."""
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 4:
            word = word[len(prefix):]
            break
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            break
    return word


def tokenize(text: Any) -> list[str]:
    if not isinstance(text, str):
        return []
    words = re.findall(r"[a-z]{3,}", text.casefold())
    return [_stem(w) for w in words if w not in STOPWORDS]


def _playbook_text(playbook: dict) -> str:
    title = str(playbook.get("title") or "")
    parts = [title] * TITLE_REPEAT
    parts.append(str(playbook.get("summary") or ""))
    parts.append(str(playbook.get("when_to_use") or ""))
    return " ".join(parts)


def compute_relevance_with_reason(
    user_text: Any,
    candidates: list[dict[str, Any]],
    corpus: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, float], str]:
    """
    Mengembalikan ({playbook_id: 0..1}, alasan).
    Alasan: "ok", "no_text" (teks user kosong), "too_short" (kata penting terlalu sedikit),
    "no_candidates" (tidak ada kandidat), atau "no_match" (tidak ada kata yang cocok).
    Skor kosong ({}) berarti relevansi tidak dapat dipakai membedakan kandidat.
    """
    if not isinstance(user_text, str) or not user_text.strip():
        return {}, "no_text"

    query_tokens = tokenize(user_text)

    if len(set(query_tokens)) < MIN_QUERY_TOKENS:
        return {}, "too_short"

    if not candidates:
        return {}, "no_candidates"

    corpus = corpus or candidates
    doc_tokens = {id(p): tokenize(_playbook_text(p)) for p in corpus}

    n_docs = len(corpus)
    df = Counter()
    for tokens in doc_tokens.values():
        df.update(set(tokens))

    def idf(term: str) -> float:
        return math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 1

    def vectorize(tokens: list[str]) -> dict[str, float]:
        counts = Counter(tokens)
        return {t: (1 + math.log(c)) * idf(t) for t, c in counts.items()}

    def cosine(a: dict[str, float], b: dict[str, float]) -> float:
        dot = sum(v * b.get(t, 0.0) for t, v in a.items())
        norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
        return dot / norm if norm else 0.0

    query_vec = vectorize(query_tokens)

    similarities = {}
    for playbook in candidates:
        playbook_id = playbook.get("id")
        if not playbook_id:
            continue
        tokens = doc_tokens.get(id(playbook)) or tokenize(_playbook_text(playbook))
        similarities[playbook_id] = cosine(query_vec, vectorize(tokens))

    top = max(similarities.values(), default=0.0)

    if top < MIN_TOP_SIMILARITY:
        return {}, "no_match"

    return {pid: round(sim / top, 4) for pid, sim in similarities.items()}, "ok"


def compute_relevance_scores(
    user_text: Any,
    candidates: list[dict[str, Any]],
    corpus: list[dict[str, Any]] | None = None,
) -> dict[str, float]:
    """Hanya skornya. Kosong ({}) bila relevansi tidak dapat dipakai membedakan kandidat."""
    return compute_relevance_with_reason(user_text, candidates, corpus)[0]
