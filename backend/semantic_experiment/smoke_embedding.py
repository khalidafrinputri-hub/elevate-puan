
import csv
from pathlib import Path

from embedding import (
    calculate_semantic_scores,
    build_playbook_text,
)


# Memuat snapshot playbook dari Supabase.
csv_path = Path(
    input("Masukkan lokasi file CSV: ").strip().strip('"')
)

with csv_path.open(
    mode="r",
    encoding="utf-8-sig",
    newline=""
) as file:
    playbooks = list(csv.DictReader(file))


print("\n=== INFORMASI DATA ===")
print(f"Jumlah playbook: {len(playbooks)}")
print(f"Jumlah kolom: {len(playbooks[0])}")

print("\n=== CONTOH TEKS EMBEDDING ===")
print(build_playbook_text(playbooks[0]))


# Cerita pengguna untuk pengujian awal.
story_text = "Pelanggan mulai bosan dengan produk saya."

print("\n=== CERITA PENGGUNA ===")
print(story_text)


# Menghitung semantic similarity.
scores = calculate_semantic_scores(
    story_text,
    playbooks,
)


# Mengurutkan hasil khusus untuk pengujian.
ranked = sorted(
    playbooks,
    key=lambda p: scores[p["id"]],
    reverse=True,
)


print("\n=== TOP 10 SEMANTIC SIMILARITY ===")

for rank, playbook in enumerate(ranked[:10], start=1):
    print(
        f"\nPeringkat {rank}"
        f"\nID       : {playbook['id']}"
        f"\nJudul    : {playbook['title']}"
        f"\nKategori : {playbook['problem_type']}"
        f"\nSkor     : {scores[playbook['id']]:.4f}"
    )


# Validasi kesesuaian dengan pipeline existing.
assert len(scores) == len(playbooks)
assert all(0 <= score <= 1 for score in scores.values())

print("\n=== VALIDASI ===")
print(f"Jumlah skor: {len(scores)}")
print(f"Skor minimum: {min(scores.values()):.4f}")
print(f"Skor maksimum: {max(scores.values()):.4f}")
print("Validasi rentang skor 0-1: LULUS")
