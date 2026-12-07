import csv
import os
import json
import time

from pathlib import Path
from collections import defaultdict
from copy import deepcopy

from fastapi.testclient import TestClient
from app.main import app

DOWNLOADS = Path.home() / "Downloads"


def read_csv(filename):
    with (DOWNLOADS / filename).open(
        encoding="utf-8-sig",
        newline="",
    ) as file:
        return list(csv.DictReader(file))


# ==========================================
# 1. MEMUAT DATA SUPABASE
# ==========================================

rows = read_csv("playbooks_rows-1.csv")

relations = read_csv("playbook_problem_labels_rows.csv")

labels = read_csv("problem_labels_rows.csv")

valid_labels = {row["id"] for row in labels}

labels_by_playbook = defaultdict(list)

for relation in relations:
    playbook_id = relation["playbook_id"]
    label_id = relation["problem_label_id"]

    assert label_id in valid_labels, f"Problem label tidak valid: {label_id}"

    labels_by_playbook[playbook_id].append(label_id)

playbook_ids = {row["id"] for row in rows}

assert len(playbook_ids) == len(rows), "Terdapat ID playbook duplikat."

assert playbook_ids == set(
    labels_by_playbook
), "ID katalog dan tabel relasi tidak cocok."

# ==========================================
# 2. MEMBENTUK PAYLOAD PLAYBOOK
# ==========================================


def number_or_none(value):
    if value is None or not str(value).strip():
        return None

    return float(value)


def text_or_none(value):
    if isinstance(value, str) and value.strip():
        return value.strip()

    return None


playbooks = []

for row in rows:
    playbook = {
        "id": row["id"],
        "title": row["title"],
        "problem_type": row["problem_type"],
        "problem_labels": list(dict.fromkeys(labels_by_playbook[row["id"]])),
        "business_stage": text_or_none(row.get("business_stage")),
        "when_to_use": text_or_none(row.get("when_to_use")),
        "when_not_to_use": text_or_none(row.get("when_not_to_use")),
        "summary": text_or_none(row.get("summary")),
        "steps": [
            row[f"step_{i}"].strip()
            for i in range(1, 8)
            if row.get(f"step_{i}", "").strip()
        ],
        "cost_level": number_or_none(row.get("cost_level")),
        "cost_estimated": number_or_none(row.get("cost_estimated")),
        "cost_note": text_or_none(row.get("cost_note")),
        "time_needed": text_or_none(row.get("time_needed")),
        "skill_needed": text_or_none(row.get("skill_needed")),
        "team_size": text_or_none(row.get("team_size")),
        "metric": text_or_none(row.get("metric")),
        "risks": text_or_none(row.get("risks")),
        "source": text_or_none(row.get("source")),
    }

    playbooks.append(playbook)

print("=" * 65)
print("VALIDASI DATA SUPABASE")
print("=" * 65)
print("Total playbook :", len(playbooks))
print("Total relasi   :", len(relations))
print("Problem labels :", len(valid_labels))
print("Validasi ID    : LULUS")

# ==========================================
# 3. PAYLOAD PENGUJIAN
# ==========================================

payload = {
    "mode": "initial",
    "story_text": (
        "Pelanggan mulai bosan dengan produk saya. "
        "Produk yang saya jual sudah lama tidak "
        "mengalami perubahan atau variasi baru."
    ),
    "business_context": {
        "business_id": "semantic-test-001",
        "business_stage": None,
    },
    "constraints": {
        "hours_per_week": 10,
        "team_size": 1,
        "digital_skill": "medium",
    },
    "financial_readiness": {
        "recommended_budget": 0,
        "affordable_loss": 0,
        "willingness_to_lose": 0,
        "growth_level": 1,
    },
    "diagnosis": {
        "primary_problem": "product_stagnation",
        "problem_labels": ["product_stagnation"],
        "diagnosis_status": "diagnosed",
        "confidence": "high",
    },
    "experiment_history": [],
    "semantic_scores": None,
    "playbooks": playbooks,
}

# ==========================================
# 4. MENJALANKAN API ASLI
# ==========================================

client = TestClient(app)


def run_scenario(name, enabled):
    os.environ["ENABLE_SEMANTIC_EMBEDDING"] = "true" if enabled else "false"

    started = time.perf_counter()

    response = client.post(
        "/recommendations",
        json=deepcopy(payload),
    )

    elapsed = time.perf_counter() - started

    print("\n" + "=" * 65)
    print(name)
    print("=" * 65)

    print("HTTP status :", response.status_code)
    print("Durasi      :", round(elapsed, 3), "detik")

    if response.status_code != 200:
        print(response.text)
        response.raise_for_status()

    result = response.json()

    print("Status      :", result["status"])
    print("Eligible    :", result["eligible_candidate_count"])
    print("Feasible    :", result["feasible_candidate_count"])
    print("Returned    :", result["returned_count"])

    for index, item in enumerate(
        result["recommendations"],
        start=1,
    ):
        print("\nRanking:", index)
        print("Role:", item["role"])
        print("ID:", item["playbook_id"])
        print("Title:", item["playbook"]["title"])
        print("Total score:", item["score"])

        print(
            "Score breakdown:",
            json.dumps(
                item.get("score_breakdown", {}),
                ensure_ascii=False,
                indent=2,
            ),
        )

    if not result["recommendations"]:
        print(
            json.dumps(
                result.get("diagnostics", {}),
                ensure_ascii=False,
                indent=2,
            )
        )

    return result


# ==========================================
# 5. PERBANDINGAN A/B
# ==========================================

previous_flag = os.environ.get("ENABLE_SEMANTIC_EMBEDDING")

try:
    baseline = run_scenario(
        "SKENARIO A - SEMANTIC OFF",
        False,
    )

    semantic = run_scenario(
        "SKENARIO B - SEMANTIC ON",
        True,
    )

    semantic_warm = run_scenario(
        "SKENARIO C - SEMANTIC ON (WARM REQUEST)",
        True,
    )

    print("\n" + "=" * 65)
    print("HASIL PERBANDINGAN")
    print("=" * 65)

    for key in [
        "eligible_candidate_count",
        "feasible_candidate_count",
    ]:
        same = baseline[key] == semantic[key]

        print(
            key,
            ":",
            baseline[key],
            "vs",
            semantic[key],
            "|",
            "SAMA" if same else "BERBEDA",
        )

    print("\nRanking baseline:")

    for item in baseline["recommendations"]:
        print(item["playbook_id"], item["score"])

    print("\nRanking semantic:")

    for item in semantic["recommendations"]:
        print(item["playbook_id"], item["score"])

    print("\nPENGUJIAN SELESAI")

finally:
    if previous_flag is None:
        os.environ.pop(
            "ENABLE_SEMANTIC_EMBEDDING",
            None,
        )
    else:
        os.environ["ENABLE_SEMANTIC_EMBEDDING"] = previous_flag
