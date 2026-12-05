// Jalankan: node --test lib/diagnosis/__tests__/product-stagnation.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { diagnoseBusiness } from "../../diagnosis-engine.js";

// Dasar jawaban netral: tidak ada bukti kuat untuk masalah apa pun.
const netral = {
  order_surge: "easy",
  operational_obstacles: ["none"],
  financial_recording_habit: "daily",
  money_separation: "fully_separated",
  main_customers: ["online_customers"],
  sales_sources: ["instagram", "tiktok"],
  viewer_behavior: "buy_directly",
  repeat_frequency: "often",
  biggest_challenge: "unsure_next_step",
  main_goal: "increase_profit_sales",
  sales_trend_3m: "stable",
};

// Jawaban asli akun Kriya Rasa (versi formulir lama).
const kriyaRasaLama = {
  ...netral,
  main_goal: "more_customers",
  order_surge: "easy",
  sales_sources: ["instagram", "whatsapp", "offline_store"],
  main_customers: ["online_customers", "organisations"],
  sales_trend_3m: "decreasing",
  viewer_behavior: "many_ask_few_buy",
  repeat_frequency: "rarely",
  biggest_challenge: "stagnant_sales",
  operational_obstacles: ["time"],
};

const primary = (a) => diagnoseBusiness(a).primary_problem?.problem_type;
const tanya = (a) => diagnoseBusiness(a).required_information?.[0];

test("Kriya Rasa lama: tantangan 'stagnan' bertentangan dengan hasil, jadi ditanya soal produk dulu", () => {
  const hasil = diagnoseBusiness(kriyaRasaLama);
  assert.equal(hasil.diagnosis_status, "needs_clarification");
  assert.equal(tanya(kriyaRasaLama), "product_feedback");
});

test("Kriya Rasa lama dengan jawaban klarifikasi 'ya' menjadi product_stagnation", () => {
  assert.equal(primary({ ...kriyaRasaLama, product_feedback: "yes", clarification_round: 1 }), "product_stagnation");
});

test("Kriya Rasa dengan pilihan jawaban baru menjadi product_stagnation tanpa pertanyaan tambahan", () => {
  const baru = { ...kriyaRasaLama, viewer_behavior: "interested_but_product_dated", biggest_challenge: "product_lacks_variety", main_goal: "develop_products" };
  assert.equal(diagnoseBusiness(baru).diagnosis_status, "diagnosed");
  assert.equal(primary(baru), "product_stagnation");
});

test("tantangan produk saja hanya petunjuk: tidak langsung menjadi masalah utama", () => {
  const hasil = diagnoseBusiness({ ...netral, viewer_behavior: "no_data", repeat_frequency: "no_data", biggest_challenge: "product_lacks_variety" });
  assert.notEqual(hasil.primary_problem?.problem_type, "product_stagnation");
  assert.equal(hasil.required_information?.[0], "product_feedback");
});

test("inconsistent_promo bisa terpilih lewat klarifikasi walau ada masalah lain yang kuat", () => {
  const dasar = { ...netral, repeat_frequency: "rarely", biggest_challenge: "inconsistent_promo" };
  assert.equal(tanya(dasar), "promo_frequency");
  assert.equal(primary({ ...dasar, promo_frequency: "irregular", clarification_round: 1 }), "inconsistent_promo");
});

test("narrow_market bisa terpilih lewat klarifikasi jangkauan pasar", () => {
  const dasar = { ...netral, repeat_frequency: "rarely", biggest_challenge: "hard_new_customers" };
  assert.equal(tanya(dasar), "market_reach");
  assert.equal(primary({ ...dasar, market_reach: "mostly_close", clarification_round: 1 }), "narrow_market");
});

test("pertanyaan karena tantangan bertentangan hanya diajukan satu kali", () => {
  const hasil = diagnoseBusiness({ ...netral, repeat_frequency: "rarely", biggest_challenge: "inconsistent_promo", clarification_round: 1 });
  assert.equal(hasil.diagnosis_status, "diagnosed");
});

test("seri nilai tanpa petunjuk mengikuti urutan tetap (perilaku lama)", () => {
  const seri = { ...netral, viewer_behavior: "many_ask_few_buy", repeat_frequency: "rarely" };
  assert.equal(primary(seri), "low_conversion");
});

test("cerita user memecah seri nilai", () => {
  const seri = { ...netral, viewer_behavior: "many_ask_few_buy", repeat_frequency: "rarely" };
  assert.equal(primary({ ...seri, story_text: "Pelanggan lama jarang beli lagi sejak tahun lalu." }), "weak_retention");
});

test("tujuan utama memecah seri nilai", () => {
  const seri = { ...netral, viewer_behavior: "many_ask_few_buy", repeat_frequency: "rarely" };
  assert.equal(primary({ ...seri, main_goal: "repeat_orders" }), "weak_retention");
});

test("cerita saja tidak pernah cukup menentukan masalah", () => {
  const hasil = diagnoseBusiness({ ...netral, viewer_behavior: "no_data", repeat_frequency: "no_data", story_text: "Saya kewalahan, keuangan berantakan, pelanggan lama tidak kembali." });
  assert.notEqual(hasil.diagnosis_status, "diagnosed");
});

test("tren menurun menguatkan masalah yang disebut user bila sudah punya bukti kuat", () => {
  const dasar = { ...netral, repeat_frequency: "rarely", biggest_challenge: "customers_not_return", sales_trend_3m: "decreasing" };
  assert.match(JSON.stringify(diagnoseBusiness(dasar)), /sales_trend_3m/);
  assert.doesNotMatch(JSON.stringify(diagnoseBusiness({ ...dasar, sales_trend_3m: "stable" })), /sales_trend_3m/);
});
