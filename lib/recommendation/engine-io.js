// Penyusun data untuk mesin rekomendasi Python dan pembentuk jawaban ke frontend.
// Murni (tanpa akses database atau jaringan). Tidak menghitung ulang skor, ranking, atau Affordable Loss.

export const PROBLEM_CODES = [
  "low_awareness",
  "low_conversion",
  "weak_retention",
  "capacity_limit",
  "narrow_market",
  "inconsistent_promo",
  "product_stagnation",
  "weak_finance_habits",
];

const toNumber = (value) => {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
};

const textOrNull = (value) =>
  typeof value === "string" && value.trim() ? value.trim() : null;

// Satu baris tabel playbooks (24 kolom) menjadi bentuk yang dibaca Python.
// problem_labels diambil dari problem_type (cocok untuk 61 dari 61 playbook di ekspor Anggita).
// steps disusun dari step_1 sampai step_7 apa adanya.

export function toEnginePlaybook(row) {
  const steps = [1, 2, 3, 4, 5, 6, 7]
    .map((index) => textOrNull(row?.[`step_${index}`]))
    .filter(Boolean);

  const problemType = textOrNull(row?.problem_type);

  // Ambil label dari relasi playbook_problem_labels.
  const relationLabels = Array.isArray(row?.problem_labels)
    ? row.problem_labels
    : [];

  const problemLabels = [
    ...new Set(
      relationLabels
        .map((label) => {
          if (typeof label === "string") return label;
          return textOrNull(label?.id);
        })
        .filter((label) => PROBLEM_CODES.includes(label)),
    ),
  ];

  return {
    id: String(row?.id ?? ""),
    title: String(row?.title ?? ""),
    problem_type: problemType,
    problem_labels: problemLabels,
    business_stage: textOrNull(row?.business_stage),
    when_to_use: textOrNull(row?.when_to_use),
    when_not_to_use: textOrNull(row?.when_not_to_use),
    summary: textOrNull(row?.summary),
    steps,
    cost_level: toNumber(row?.cost_level),
    cost_estimated: toNumber(row?.cost_estimated),
    cost_note: textOrNull(row?.cost_note),
    time_needed: textOrNull(row?.time_needed),
    team_size: textOrNull(row?.team_size),
    skill_needed: textOrNull(row?.skill_needed),
    metric: textOrNull(row?.metric),
    risks: row?.risks ?? null,
    source: textOrNull(row?.source),
  };
}

// Eksperimen yang dianggap sudah dijalankan: sedang berjalan atau sudah selesai.
// Eksperimen yang dihentikan atau kedaluwarsa tidak dihitung, jadi strateginya boleh dicoba lagi.
const RAN_EXPERIMENT_STATUSES = ["active", "running", "completed"];

export { RAN_EXPERIMENT_STATUSES };

// Menggabungkan eksperimen dengan tautan proposal-playbook menjadi riwayat untuk mesin Python.
// experiments: baris { id, proposal_id, status }
// links: baris { proposal_id, playbook_id } dari solution_proposal_playbooks
export function toExperimentHistory(experiments, links) {
  const playbookByProposal = new Map();
  for (const link of Array.isArray(links) ? links : []) {
    if (link?.proposal_id && link?.playbook_id) {
      playbookByProposal.set(
        String(link.proposal_id),
        String(link.playbook_id),
      );
    }
  }

  const history = [];
  for (const row of Array.isArray(experiments) ? experiments : []) {
    const playbookId = playbookByProposal.get(String(row?.proposal_id ?? ""));
    if (!row?.id || !playbookId) continue;
    if (!RAN_EXPERIMENT_STATUSES.includes(row?.status)) continue;
    history.push({
      experiment_id: String(row.id),
      playbook_id: playbookId,
      status: row.status,
    });
  }
  return history;
}

// Menyusun teks situasi user untuk pencocokan dengan isi playbook di mesin Python.
// parts: daftar teks (cerita, deskripsi usaha, label jawaban Assessment). Yang kosong dibuang.
// Teks dibatasi agar permintaan ke mesin tetap ringan.
const MAX_USER_CONTEXT = 1500;

export function buildUserContext(parts) {
  const text = (Array.isArray(parts) ? parts : [])
    .map((part) => (typeof part === "string" ? part.trim() : ""))
    .filter(Boolean)
    .join(". ");
  return text ? text.slice(0, MAX_USER_CONTEXT) : null;
}

// Tahap usaha diambil dari lama usaha berjalan (kolom businesses.business_age).
// Kode yang sama dipakai kolom business_stage di tabel playbooks: lt_1y, 1_3y, gt_3y.
// Penulisan lama ("1-3 tahun") disamakan; nilai lain atau kosong menjadi null (tidak dinilai).
const BUSINESS_STAGE_CODES = ["lt_1y", "1_3y", "gt_3y"];
const LEGACY_STAGE_ALIASES = {
  "1-3 tahun": "1_3y",
  "1\u20133 tahun": "1_3y",
};

export function stageFromBusinessAge(value) {
  const text = typeof value === "string" ? value.trim() : "";
  if (BUSINESS_STAGE_CODES.includes(text)) return text;
  return LEGACY_STAGE_ALIASES[text] ?? null;
}

// Mengembalikan { ok: true, payload } atau { ok: false, missing: [...] }.
export function buildEnginePayload({
  businessId,
  assessment,
  constraints,
  financial,
  playbooks,
  experimentHistory = [],
  semanticScores = null,
  userContext = null,
  businessAge = null,
}) {
  const missing = [];

  const diagnosis = assessment?.ai_diagnosis ?? null;
  const primaryProblem = diagnosis?.primary_problem?.problem_type;
  const diagnosisReady =
    diagnosis?.diagnosis_status === "diagnosed" &&
    PROBLEM_CODES.includes(primaryProblem);

  if (!assessment) missing.push("assessment");
  else if (!diagnosisReady) missing.push("diagnosis");

  // Kategori tim asli dari jawaban pengguna (bukan angka perkiraan).
  const hours = toNumber(constraints?.hours_per_week);
  const skill = textOrNull(constraints?.digital_skill);
  const storedTeamSize = toNumber(constraints?.team_size);
  // Angka tim (1, 2, 5) dikirim apa adanya agar cocok dengan mesin Python asli Anggita.
  const teamSize = storedTeamSize;

  if (hours === null || !skill || teamSize === null) {
    missing.push("constraints");
  }

  const recommendedBudget = toNumber(financial?.recommended_budget);
  if (recommendedBudget === null || recommendedBudget < 0) {
    missing.push("financial_readiness");
  }

  const enginePlaybooks = (Array.isArray(playbooks) ? playbooks : []).map(
    toEnginePlaybook,
  );
  if (enginePlaybooks.length === 0) missing.push("playbooks");

  if (missing.length > 0) return { ok: false, missing };

  const confidence =
    diagnosis?.primary_problem?.confidence ?? diagnosis?.confidence ?? null;

  return {
    ok: true,
    payload: {
      mode: "initial",
      story_text: textOrNull(assessment?.story_text),
      business_context: {
        business_id: String(businessId),
        // Tahap usaha mengikuti lama usaha berjalan (keputusan tim: business_age).
        business_stage: stageFromBusinessAge(businessAge),
        // Teks situasi user untuk relevansi teks. Kosong berarti skor relevansi tidak dibedakan.
        user_context:
          typeof userContext === "string" && userContext ? userContext : null,
      },
      constraints: {
        hours_per_week: hours,
        team_size: teamSize,
        digital_skill: skill,
      },
      financial_readiness: {
        recommended_budget: recommendedBudget,
        affordable_loss: toNumber(financial?.affordable_loss),
        willingness_to_lose: toNumber(financial?.willingness_to_lose),
        risk_allowance_pct: toNumber(financial?.risk_allowance_pct),
        growth_level: toNumber(financial?.growth_level),
      },
      diagnosis: {
        primary_problem: primaryProblem,
        problem_labels: [primaryProblem],
        confidence: typeof confidence === "string" ? confidence : null,
        diagnosis_status: diagnosis.diagnosis_status,
      },
      experiment_history: Array.isArray(experimentHistory)
        ? experimentHistory
        : [],
      semantic_scores: semanticScores,
      playbooks: enginePlaybooks,
    },
  };
}

// Jawaban Python menjadi bentuk ringkas untuk frontend.
// Informasi internal (diagnostics lengkap) hanya disertakan bila includeDebug true.
export function shapeEngineResponse(result, { includeDebug = false } = {}) {
  const diagnostics = result?.diagnostics ?? {};
  const recommendations = (
    Array.isArray(result?.recommendations) ? result.recommendations : []
  ).map((item) => {
    const playbook = item?.playbook ?? {};
    return {
      role: item?.role ?? null,
      playbook_id: item?.playbook_id ?? null,
      score: item?.score ?? null,
      ...(includeDebug ? { score_breakdown: item?.score_breakdown ?? {} } : {}),
      title: playbook.title ?? null,
      summary: playbook.summary ?? null,
      when_to_use: playbook.when_to_use ?? null,
      problem_type: playbook.problem_type ?? null,
      cost_level: playbook.cost_level ?? null,
      cost_estimated: playbook.cost_estimated ?? null,
      cost_note: playbook.cost_note ?? null,
      time_needed: playbook.time_needed ?? null,
      skill_needed: playbook.skill_needed ?? null,
      team_size: playbook.team_size ?? null,
      metric: playbook.metric ?? null,
      risks: playbook.risks ?? null,
      source: playbook.source ?? null,
      steps: Array.isArray(playbook.steps) ? playbook.steps : [],
    };
  });

  const count = (key) =>
    Array.isArray(diagnostics[key]) ? diagnostics[key].length : 0;

  const shaped = {
    status: result?.status ?? "unknown",
    mode: result?.mode ?? "initial",
    counts: {
      eligible: result?.eligible_candidate_count ?? 0,
      feasible: result?.feasible_candidate_count ?? 0,
      returned: result?.returned_count ?? recommendations.length,
    },
    review_counts: {
      feasibility: count("feasibility_review"),
      eligibility: count("eligibility_review"),
      rejected: count("rejected_candidates"),
    },
    recommendations,
  };

  if (recommendations.length === 0) {
    shaped.empty_state = buildEmptyState(
      diagnostics,
      result?.eligible_candidate_count ?? 0,
    );
  }

  if (includeDebug) {
    shaped.debug = {
      diagnostics,
      score_breakdowns: (Array.isArray(result?.recommendations)
        ? result.recommendations
        : []
      ).map((item) => ({
        playbook_id: item?.playbook_id ?? null,
        score: item?.score ?? null,
        score_breakdown: item?.score_breakdown ?? null,
      })),
    };
  }
  return shaped;
}

const CHECK_LABELS = {
  time: "waktu per minggu",
  skill: "kemampuan digital",
  team: "ukuran tim",
};

const formatHours = (value) =>
  Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);

// Pesan bila tidak ada rekomendasi: menjelaskan penyebab dan langkah yang bisa dilakukan user.
// Hanya memakai data dari mesin (diagnostics), tidak menghitung ulang skor atau kelayakan.
export function buildEmptyState(diagnostics, eligibleCount) {
  const rejected = Array.isArray(diagnostics?.rejected_candidates)
    ? diagnostics.rejected_candidates
    : [];
  const review = Array.isArray(diagnostics?.feasibility_review)
    ? diagnostics.feasibility_review
    : [];
  const blocked = rejected.filter(
    (item) => item?.eligible === true && item?.feasible === false,
  );

  // Tidak ada strategi yang cocok dengan masalah, anggaran, atau level pertumbuhan.
  if (eligibleCount === 0) {
    return {
      code: "no_match",
      message:
        "Belum ada strategi yang cocok dengan masalah dan anggaran usahamu saat ini.",
      hints: [],
    };
  }

  // Ada strategi cocok, tetapi tidak muat dengan kondisi user.
  if (blocked.length > 0) {
    const hints = [];
    const failed = new Set(blocked.flatMap((item) => item.failed_checks ?? []));

    if (failed.has("time")) {
      const needs = blocked
        .filter((item) => (item.failed_checks ?? []).includes("time"))
        .map((item) => item.required_hours_per_week)
        .filter((value) => typeof value === "number");
      const available = blocked
        .map((item) => item.available_hours_per_week)
        .find((v) => typeof v === "number");
      if (needs.length > 0) {
        const minimum = Math.min(...needs);
        hints.push(
          available !== undefined
            ? `Strategi yang cocok butuh minimal ${formatHours(minimum)} jam per minggu, sedangkan waktu yang kamu punya sekitar ${formatHours(available)} jam.`
            : `Strategi yang cocok butuh minimal ${formatHours(minimum)} jam per minggu.`,
        );
      }
    }
    if (failed.has("skill"))
      hints.push(
        "Sebagian strategi membutuhkan kemampuan digital yang lebih tinggi.",
      );
    if (failed.has("team"))
      hints.push("Sebagian strategi membutuhkan tim yang lebih besar.");

    return {
      code: failed.has("time")
        ? "time"
        : failed.has("skill")
          ? "skill"
          : "team",
      message: `Ada strategi yang cocok, tetapi belum sesuai dengan ${[...failed].map((c) => CHECK_LABELS[c] ?? c).join(" dan ")} kamu saat ini.`,
      hints,
    };
  }

  // Strategi cocok, tetapi datanya belum lengkap untuk dinilai.
  if (review.length > 0) {
    return {
      code: "review",
      message:
        "Ada strategi yang cocok, tetapi data kebutuhannya masih perlu diperiksa tim kami.",
      hints: [],
    };
  }

  return {
    code: "unknown",
    message: "Belum ada strategi yang bisa direkomendasikan saat ini.",
    hints: [],
  };
}
