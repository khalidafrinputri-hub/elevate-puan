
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
    # LOW AWARENESS
    {
        "name": "Persona 01 - Keripik Singkong",
        "expected": "low_awareness",
        "story": (
            "Saya menjual keripik singkong rumahan. "
            "Banyak warga di sekitar lokasi usaha saya "
            "bahkan belum mengetahui bahwa usaha saya ada."
        ),
    },
    {
        "name": "Persona 02 - Aksesori Handmade",
        "expected": "low_awareness",
        "story": (
            "Saya membuat aksesori handmade dengan kualitas bagus, "
            "tetapi unggahan produk saya hanya dilihat sedikit orang. "
            "Merek saya belum dikenal oleh calon pembeli."
        ),
    },

    # LOW CONVERSION
    {
        "name": "Persona 03 - Toko Hijab",
        "expected": "low_conversion",
        "story": (
            "Toko online saya memiliki banyak pengunjung. "
            "Banyak orang memasukkan hijab ke keranjang, "
            "tetapi hanya sedikit yang menyelesaikan pembayaran."
        ),
    },
    {
        "name": "Persona 04 - Katering",
        "expected": "low_conversion",
        "story": (
            "Setiap minggu banyak orang meminta daftar menu "
            "dan penawaran harga katering. Namun sebagian besar "
            "tidak melanjutkan pemesanan."
        ),
    },

    # WEAK RETENTION
    {
        "name": "Persona 05 - Kedai Kopi",
        "expected": "weak_retention",
        "story": (
            "Kedai kopi saya cukup ramai dengan pengunjung baru. "
            "Sayangnya, hanya sedikit pengunjung lama yang datang "
            "kembali meskipun mereka pernah membeli."
        ),
    },
    {
        "name": "Persona 06 - Skincare",
        "expected": "weak_retention",
        "story": (
            "Banyak pelanggan sudah mencoba produk skincare saya. "
            "Setelah produknya habis, mereka justru membeli "
            "merek lain dan tidak kembali memesan."
        ),
    },

    # CAPACITY LIMIT
    {
        "name": "Persona 07 - Jahit Pakaian",
        "expected": "capacity_limit",
        "story": (
            "Saya harus menolak beberapa pesanan jahit karena "
            "semuanya masih saya kerjakan sendiri. Antrean pekerjaan "
            "semakin panjang dan pelanggan harus menunggu lama."
        ),
    },
    {
        "name": "Persona 08 - Bakery",
        "expected": "capacity_limit",
        "story": (
            "Permintaan roti meningkat menjelang akhir pekan. "
            "Kapasitas oven dan tenaga kerja saya terbatas, "
            "sehingga tidak semua pesanan bisa dipenuhi."
        ),
    },

    # NARROW MARKET
    {
        "name": "Persona 09 - Batik",
        "expected": "narrow_market",
        "story": (
            "Selama ini batik saya hanya dibeli oleh pelanggan "
            "dari satu komunitas. Saya ingin memperluas pasar "
            "ke segmen anak muda dan pelanggan di kota lain."
        ),
    },
    {
        "name": "Persona 10 - Sambal Kemasan",
        "expected": "narrow_market",
        "story": (
            "Produk sambal saya cukup dikenal di lingkungan sendiri, "
            "tetapi penjualan masih bergantung pada kelompok "
            "pembeli yang sama. Saya belum menjangkau segmen baru."
        ),
    },

    # INCONSISTENT PROMO
    {
        "name": "Persona 11 - Florist",
        "expected": "inconsistent_promo",
        "story": (
            "Saya hanya mengunggah promosi ketika sedang senggang. "
            "Tidak ada jadwal pemasaran yang teratur dan akun "
            "bisnis sering tidak aktif dalam waktu lama."
        ),
    },
    {
        "name": "Persona 12 - Fashion",
        "expected": "inconsistent_promo",
        "story": (
            "Promosi toko pakaian saya hanya dilakukan ketika "
            "penjualan sedang sepi. Saya tidak memiliki kalender "
            "promosi dan sering melewatkan rencana pemasaran."
        ),
    },

    # PRODUCT STAGNATION
    {
        "name": "Persona 13 - Minuman Herbal",
        "expected": "product_stagnation",
        "story": (
            "Saya sudah menjual minuman herbal dengan varian "
            "rasa yang sama selama dua tahun. Pelanggan mulai "
            "meminta pilihan rasa dan kemasan yang berbeda."
        ),
    },
    {
        "name": "Persona 14 - Kerajinan Tas",
        "expected": "product_stagnation",
        "story": (
            "Desain tas yang saya produksi tidak banyak berubah "
            "sejak awal usaha. Selera pelanggan sudah berkembang "
            "dan koleksi lama mulai kehilangan daya tarik."
        ),
    },

    # WEAK FINANCE HABITS
    {
        "name": "Persona 15 - Warung Makan",
        "expected": "weak_finance_habits",
        "story": (
            "Saya tidak mengetahui keuntungan bersih warung saya. "
            "Transaksi harian tidak dicatat dan uang hasil penjualan "
            "sering langsung digunakan untuk kebutuhan rumah."
        ),
    },
    {
        "name": "Persona 16 - Laundry",
        "expected": "weak_finance_habits",
        "story": (
            "Pendapatan laundry terlihat cukup besar, tetapi saya "
            "tidak mempunyai pembukuan biaya operasional. "
            "Saya kesulitan mengetahui kondisi keuangan usaha."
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
