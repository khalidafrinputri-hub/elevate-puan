
import csv
from pathlib import Path

import numpy as np

from embedding import encode_texts


# ==================================================
# 1. LOAD DATA PLAYBOOK SUPABASE
# ==================================================

csv_path = Path(
    input("Masukkan lokasi file CSV: ").strip().strip('"')
)

with csv_path.open(
    mode="r",
    encoding="utf-8-sig",
    newline=""
) as file:
    playbooks = list(csv.DictReader(file))

print(f"\nJumlah playbook: {len(playbooks)}")


# ==================================================
# 2. KOMBINASI KOLOM EMBEDDING
# ==================================================

VARIANTS = {
    "A": ["title", "problem_type", "when_to_use", "summary"],
    "B": ["when_to_use"],
    "C": ["title", "when_to_use"],
    "D": ["when_to_use", "summary"],
    "E": ["title", "when_to_use", "summary"],
}

FIELD_LABELS = {
    "title": "Judul strategi",
    "problem_type": "Kategori masalah",
    "when_to_use": "Kondisi yang cocok",
    "summary": "Ringkasan strategi",
}


def build_text(playbook, variant):
    return ". ".join(
        f"{FIELD_LABELS[field]}: {playbook[field]}"
        for field in VARIANTS[variant]
        if playbook.get(field)
    )


# ==================================================
# 3. PERSONA PENGUJIAN
# ==================================================

PERSONAS = [
    {
        "name": "Persona 1",
        "expected": "low_awareness",
        "story": (
            "Produk saya belum banyak dikenal. "
            "Orang yang melihat konten saya juga "
            "jarang tertarik untuk bertanya."
        ),
    },
    {
        "name": "Persona 2",
        "expected": "low_conversion",
        "story": (
            "Banyak calon pelanggan bertanya harga "
            "melalui WhatsApp, tetapi setelah dijawab "
            "mereka menghilang dan tidak jadi membeli."
        ),
    },
    {
        "name": "Persona 3",
        "expected": "weak_retention",
        "story": (
            "Pelanggan biasanya hanya membeli sekali "
            "dan jarang kembali melakukan pembelian ulang."
        ),
    },
    {
        "name": "Persona 4",
        "expected": "capacity_limit",
        "story": (
            "Pesanan mulai meningkat, tetapi saya "
            "kewalahan memproduksi barang dan sering "
            "terlambat menyelesaikan pesanan."
        ),
    },
    {
        "name": "Persona 5",
        "expected": "narrow_market",
        "story": (
            "Pembeli saya hanya berasal dari lingkungan "
            "sekitar dan kenalan sendiri. Saya kesulitan "
            "menjangkau kelompok pelanggan yang berbeda."
        ),
    },
    {
        "name": "Persona 6",
        "expected": "inconsistent_promo",
        "story": (
            "Saya sering tidak konsisten melakukan "
            "promosi. Kadang aktif membuat konten, "
            "tetapi kemudian berhenti selama berminggu-minggu."
        ),
    },
    {
        "name": "Persona 7",
        "expected": "product_stagnation",
        "story": (
            "Pelanggan mulai bosan dengan produk saya."
        ),
    },
    {
        "name": "Persona 8",
        "expected": "weak_finance_habits",
        "story": (
            "Saya belum rutin mencatat pemasukan dan "
            "pengeluaran. Uang pribadi dan uang usaha "
            "masih sering tercampur."
        ),
    },
]


# ==================================================
# 4. EMBEDDING CERITA PENGGUNA
# ==================================================

user_embeddings = encode_texts(
    [persona["story"] for persona in PERSONAS]
)

results = []


# ==================================================
# 5. PENGUJIAN SETIAP KOMBINASI
# ==================================================

for variant, fields in VARIANTS.items():

    print("\n" + "=" * 65)
    print(f"VERSI {variant}")
    print("Kolom:", " + ".join(fields))
    print("=" * 65)

    playbook_texts = [
        build_text(playbook, variant)
        for playbook in playbooks
    ]

    playbook_embeddings = encode_texts(playbook_texts)

    similarities = np.clip(
        user_embeddings @ playbook_embeddings.T,
        0.0,
        1.0,
    )

    top1_hits = 0
    top3_hits = 0
    top5_hits = 0
    reciprocal_ranks = []

    for index, persona in enumerate(PERSONAS):

        scores = similarities[index]

        ranked_indices = np.argsort(
            -scores,
            kind="stable",
        )

        expected = persona["expected"]

        ranked_categories = [
            playbooks[i]["problem_type"]
            for i in ranked_indices
        ]

        first_match_rank = next(
            (
                rank
                for rank, category in enumerate(
                    ranked_categories,
                    start=1,
                )
                if category == expected
            ),
            None,
        )

        top1_hits += int(expected in ranked_categories[:1])
        top3_hits += int(expected in ranked_categories[:3])
        top5_hits += int(expected in ranked_categories[:5])

        reciprocal_ranks.append(
            1 / first_match_rank
            if first_match_rank
            else 0
        )

        print(f"\n{persona['name']}")
        print(f"Cerita   : {persona['story']}")
        print(f"Expected : {expected}")
        print(f"Match pertama di ranking: {first_match_rank}")

        for rank, i in enumerate(
            ranked_indices[:3],
            start=1,
        ):
            playbook = playbooks[i]

            match = (
                "MATCH"
                if playbook["problem_type"] == expected
                else "-"
            )

            print(
                f"  {rank}. {playbook['id']} | "
                f"{playbook['problem_type']} | "
                f"{scores[i]:.4f} | {match}"
            )

            print(f"     {playbook['title']}")

    total = len(PERSONAS)

    results.append({
        "variant": variant,
        "top1": top1_hits / total,
        "top3": top3_hits / total,
        "top5": top5_hits / total,
        "mrr": float(np.mean(reciprocal_ranks)),
    })


# ==================================================
# 6. RINGKASAN PERBANDINGAN
# ==================================================

print("\n" + "=" * 65)
print("RINGKASAN HASIL COMPARATIVE TESTING")
print("=" * 65)

print(
    f"{'Versi':<10}"
    f"{'Top 1':<12}"
    f"{'Top 3':<12}"
    f"{'Top 5':<12}"
    f"{'MRR':<12}"
)

for result in results:
    print(
        f"{result['variant']:<10}"
        f"{result['top1']:<12.1%}"
        f"{result['top3']:<12.1%}"
        f"{result['top5']:<12.1%}"
        f"{result['mrr']:<12.4f}"
    )

best = max(
    results,
    key=lambda result: result["mrr"],
)

print(
    f"\nVersi dengan MRR tertinggi: {best['variant']}"
)

print(
    "Hasil ini hanya evaluasi semantic similarity, "
    "bukan rekomendasi akhir ElevatePuan."
)
