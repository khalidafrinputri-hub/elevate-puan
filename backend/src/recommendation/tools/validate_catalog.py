"""
Memeriksa katalog playbook: nilai mana yang tidak bisa dibaca mesin rekomendasi.

Cara pakai (dari folder backend/src/recommendation):
    python tools/validate_catalog.py playbooks.csv
    python tools/validate_catalog.py playbooks.json

Berkas diekspor dari tabel `playbooks` (Supabase: Table Editor > Export to CSV,
atau hasil query `select * from playbooks` yang disimpan sebagai JSON).
Skrip hanya membaca; tidak mengubah apa pun.
"""
import csv
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from app.engines.normalizer import normalize_playbook  # noqa: E402


def load_rows(path):
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else data.get("data", [])
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def clean(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def to_number(value):
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def main(path):
    rows = load_rows(path)
    problems = []
    raw_values = {key: Counter() for key in ("skill_needed", "time_needed", "team_size", "business_stage")}

    for row in rows:
        playbook = {
            "id": str(row.get("id") or ""),
            "title": row.get("title") or "",
            "skill_needed": clean(row.get("skill_needed")),
            "time_needed": clean(row.get("time_needed")),
            "team_size": clean(row.get("team_size")),
            "business_stage": clean(row.get("business_stage")),
            "cost_estimated": to_number(row.get("cost_estimated")),
            "cost_level": to_number(row.get("cost_level")),
        }
        for key in raw_values:
            raw_values[key][playbook[key]] += 1

        normalized = normalize_playbook(playbook)
        issues = []

        if normalized["skill_level"] == "unknown":
            issues.append(f"skill_needed tidak terbaca: {playbook['skill_needed']!r}")
        if not normalized["supported_team_sizes"]:
            issues.append(f"team_size tidak terbaca: {playbook['team_size']!r}")
        analysis = normalized["time_analysis"] or {}
        if analysis.get("status") not in ("parsed", "estimated"):
            issues.append(f"time_needed tidak terbaca ({analysis.get('status')}): {playbook['time_needed']!r}")
        elif analysis.get("max_hours_per_week") is None and analysis.get("hours_per_week") is None:
            issues.append(f"time_needed tanpa jam per minggu: {playbook['time_needed']!r}")
        if playbook["cost_estimated"] is None:
            issues.append("cost_estimated kosong atau bukan angka")
        if not playbook["business_stage"]:
            issues.append("business_stage kosong (komponen tahap usaha tidak bisa menilai)")

        if issues:
            problems.append((playbook["id"], playbook["title"], issues))

    print(f"Total playbook dibaca : {len(rows)}")
    print(f"Playbook bermasalah   : {len(problems)}\n")
    for playbook_id, title, issues in problems:
        print(f"[{playbook_id}] {title}")
        for issue in issues:
            print(f"   - {issue}")

    print("\nDaftar nilai yang dipakai (untuk melihat penulisan yang tidak seragam):")
    for key, counter in raw_values.items():
        print(f"\n{key}:")
        for value, count in counter.most_common():
            print(f"   {count:3d} x {value!r}")

    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
