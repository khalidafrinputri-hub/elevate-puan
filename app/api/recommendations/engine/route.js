import { getAuthenticatedContext } from "@/lib/server/auth";
import { ApiError, errorResponse, jsonResponse } from "@/lib/server/http";
import { loadPlaybookCatalog } from "@/lib/recommendation/playbook-catalog";
import { getOptionLabel } from "@/lib/assessment-labels";
import {
  buildEnginePayload,
  buildUserContext,
  shapeEngineResponse,
  toExperimentHistory,
  RAN_EXPERIMENT_STATUSES,
} from "@/lib/recommendation/engine-io";
import { callRecommendationEngine } from "@/lib/recommendation/engine-client";
import { generateRecommendationNarratives } from "@/lib/recommendation/narrative";
import { saveRecommendationProposals } from "@/lib/recommendation/proposal-store";

export const maxDuration = 300;

export const dynamic = "force-dynamic";

// Rekomendasi dari mesin Python, dijelaskan AI, lalu disimpan ke solution_proposals di server.
export async function GET(request) {
  try {
    const { supabase, user } = await getAuthenticatedContext();

    const { data: businesses, error: businessError } = await supabase
      .from("businesses")
      .select("id, business_description, business_age")
      .eq("user_id", user.id)
      .limit(2);

    if (businessError) {
      console.error("Rekomendasi: gagal membaca usaha:", businessError);
      throw new ApiError("Gagal mengambil data usaha.", 500);
    }
    if (!businesses || businesses.length !== 1) {
      throw new ApiError("Data usaha belum tersedia atau tidak unik.", 409);
    }

    const businessId = businesses[0].id;

    const [assessmentResult, constraintsResult, financialResult] = await Promise.all([
      supabase
        .from("assessment")
        .select(
          "id, status, ai_diagnosis, created_at, story_text, viewer_behavior, biggest_challenge, main_goal, operational_obstacles"
        )
        .eq("business_id", businessId)
        .eq("status", "submitted")
        .order("created_at", { ascending: false })
        .order("id", { ascending: false })
        .limit(1)
        .maybeSingle(),
      supabase
        .from("constraints")
        .select("id, hours_per_week, digital_skill, team_size, details, created_at")
        .eq("business_id", businessId)
        .order("created_at", { ascending: false })
        .order("id", { ascending: false })
        .limit(1)
        .maybeSingle(),
      supabase
        .from("financial_readiness")
        .select(
          "id, willingness_to_lose, affordable_loss, recommended_budget, risk_allowance_pct, status, growth_level, created_at"
        )
        .eq("business_id", businessId)
        .order("created_at", { ascending: false })
        .order("id", { ascending: false })
        .limit(1)
        .maybeSingle(),
    ]);

    if (assessmentResult.error || constraintsResult.error || financialResult.error) {
      console.error("Rekomendasi: gagal membaca konteks:", {
        assessment: assessmentResult.error,
        constraints: constraintsResult.error,
        financial: financialResult.error,
      });
      throw new ApiError("Gagal mengambil konteks rekomendasi.", 500);
    }

    let playbooks;
    try {
      playbooks = await loadPlaybookCatalog(supabase);
    } catch (error) {
      console.error("Rekomendasi: gagal membaca katalog:", error);
      throw new ApiError("Gagal mengambil katalog strategi.", 500);
    }


    // Semantic score dummy hanya untuk pengujian lokal.
    // Tidak aktif di production.
    const debugSemanticScores =
      process.env.NODE_ENV !== "production" &&
      new URL(request.url).searchParams.get("debug_semantic") === "1";

    const semanticScores = debugSemanticScores
      ? {
        "PB-054": 0.92,
        "PB-058": 0.76,
        "PB-059": 0.61,
      }
      : null;


    // Riwayat eksperimen agar strategi yang sudah dijalankan tidak muncul lagi.
    // Bila gagal dibaca, rekomendasi tetap jalan dengan riwayat kosong (perilaku lama).
    let experimentHistory = [];
    try {
      const { data: experimentRows, error: experimentError } = await supabase
        .from("experiments")
        .select("id, proposal_id, status")
        .eq("business_id", businessId)
        .in("status", RAN_EXPERIMENT_STATUSES);
      if (experimentError) throw experimentError;

      const proposalIds = [
        ...new Set((experimentRows ?? []).map((row) => row.proposal_id).filter(Boolean)),
      ];
      if (proposalIds.length > 0) {
        const { data: linkRows, error: linkError } = await supabase
          .from("solution_proposal_playbooks")
          .select("proposal_id, playbook_id")
          .in("proposal_id", proposalIds);
        if (linkError) throw linkError;
        experimentHistory = toExperimentHistory(experimentRows, linkRows);
      }
    } catch (error) {
      console.error("Rekomendasi: gagal membaca riwayat eksperimen:", error?.message);
    }

    // Teks situasi user untuk relevansi teks di mesin: cerita, deskripsi usaha, dan jawaban Assessment.
    const assessmentData = assessmentResult.data ?? {};
    const skipValues = new Set(["no_data", "none", "never_tried"]);
    const answerLabel = (questionId) => {
      const value = assessmentData[questionId];
      if (!value || skipValues.has(String(value))) return "";
      return getOptionLabel(questionId, value);
    };
    const userContext = buildUserContext([
      assessmentData.story_text,
      businesses[0].business_description,
      answerLabel("biggest_challenge"),
      answerLabel("main_goal"),
      answerLabel("viewer_behavior"),
      answerLabel("operational_obstacles"),
    ]);

    const built = buildEnginePayload({
      businessId,
      assessment: assessmentResult.data,
      constraints: constraintsResult.data,
      financial: financialResult.data,
      playbooks,
      experimentHistory,
      semanticScores,
      userContext,
      businessAge: businesses[0].business_age,
    });

    if (!built.ok) {
      return jsonResponse(
        {
          success: false,
          ready: false,
          missing: built.missing,
          message: "Data belum lengkap untuk menyusun rekomendasi.",
        },
        409
      );
    }

    const result = await callRecommendationEngine(built.payload);

    const debugMode =
      process.env.NODE_ENV !== "production" &&
      new URL(request.url).searchParams.get("debug") === "1";

    const includeDebug = debugMode || debugSemanticScores;

    const shaped = shapeEngineResponse(result, { includeDebug });

    // Hanya di komputer lokal (debug=1): tampilkan riwayat yang dikirim ke mesin.
    if (includeDebug) {
      shaped.debug = {
        ...(shaped.debug ?? {}),
        experiment_history_sent: built.payload.experiment_history,
        semantic_scores_sent: built.payload.semantic_scores,
        user_context_sent: built.payload.business_context.user_context,
      };
    }

    // Narasi dibuat Gemini dari hasil mesin. Bila gagal, tampilan memakai teks cadangan.
    const narrative = await generateRecommendationNarratives({
      recommendations: shaped.recommendations,
      diagnosis: built.payload.diagnosis,
      constraints: built.payload.constraints,
      financial: built.payload.financial_readiness,
    });
    shaped.recommendations = shaped.recommendations.map((item) => ({
      ...item,
      narrative: narrative.byId[item.playbook_id] ?? null,
    }));

    // Simpan hasilnya di server agar halaman Rancangan bisa membacanya lewat proposal_id.
    let proposalIds = {};

    // Jangan simpan hasil pengujian semantic score dummy ke database.
    if (!debugSemanticScores) {
      try {
        proposalIds = await saveRecommendationProposals({
          supabase,
          businessId,
          recommendations: shaped.recommendations,
        });
      } catch (error) {
        console.error("Rekomendasi: gagal menyimpan proposal:", error?.message);
      }
    }

    shaped.recommendations = shaped.recommendations.map((item) => ({
      ...item,
      proposal_id: proposalIds[item.playbook_id] ?? null,
    }));

    return jsonResponse({
      success: true,
      ...shaped,
      narrative_source: narrative.source,
      meta: { financial_status: financialResult.data?.status ?? null },
    });
  } catch (error) {
    return errorResponse(error, "Terjadi kesalahan saat menyusun rekomendasi.");
  }
}
