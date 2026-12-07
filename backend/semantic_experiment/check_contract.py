
import csv
import json
import math
from pathlib import Path

from embedding import calculate_semantic_scores

csv_path = Path(
    input("Masukkan lokasi file CSV: ").strip().strip('"')
)

with csv_path.open(
    mode="r",
    encoding="utf-8-sig",
    newline=""
) as file:
    playbooks = list(csv.DictReader(file))

story_text = "Pelanggan mulai bosan dengan produk saya."

scores = calculate_semantic_scores(
    story_text,
    playbooks,
)

checks = {
    "Output bertipe dictionary":
        isinstance(scores, dict),

    "Seluruh ID playbook unik":
        len({p["id"] for p in playbooks}) == len(playbooks),

    "Jumlah skor sesuai jumlah playbook":
        len(scores) == len(playbooks),

    "Seluruh ID sesuai data Supabase":
        set(scores.keys()) == {p["id"] for p in playbooks},

    "Seluruh ID bertipe string":
        all(isinstance(key, str) for key in scores),

    "Seluruh skor bertipe float":
        all(isinstance(score, float) for score in scores.values()),

    "Seluruh skor finite":
        all(math.isfinite(score) for score in scores.values()),

    "Seluruh skor berada dalam rentang 0-1":
        all(0 <= score <= 1 for score in scores.values()),

    "Cerita kosong menghasilkan dictionary kosong":
        calculate_semantic_scores("", playbooks) == {},

    "Cerita berisi spasi menghasilkan dictionary kosong":
        calculate_semantic_scores("   ", playbooks) == {},

    "Playbook kosong menghasilkan dictionary kosong":
        calculate_semantic_scores(story_text, []) == {},

    "Output kompatibel dengan JSON":
        json.loads(json.dumps(scores, allow_nan=False)) == scores,
}

print("\n=== CONTRACT VALIDATION ===")

for name, passed in checks.items():
    status = "LULUS" if passed else "GAGAL"
    print(f"[{status}] {name}")

print("\n=== CONTOH OUTPUT JSON ===")

top_scores = dict(
    sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )[:5]
)

print(json.dumps(top_scores, indent=4))

passed_count = sum(checks.values())

print("\n=== HASIL AKHIR ===")
print(f"Pengujian lulus: {passed_count}/{len(checks)}")

assert all(checks.values()), "Contract validation gagal"

print("SEMANTIC SCORE CONTRACT: LULUS")
