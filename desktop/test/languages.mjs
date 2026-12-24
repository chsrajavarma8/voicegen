// Downloads one voice per text processor (Chinese, Japanese, Thai, Hebrew, Ukrainian, Lithuanian) through the
// running engine's API and generates speech with each. Usage: node desktop/test/languages.mjs http://127.0.0.1:PORT
const B = process.argv[2] || "http://127.0.0.1:8790";
let failed = 0;
const j = async (r) => { const t = await r.text(); try { return JSON.parse(t); } catch { return t; } };
for (let i = 0; i < 120; i++) { try { if ((await fetch(B + "/api/health")).ok) break; } catch {} await new Promise((r) => setTimeout(r, 500)); }
const wait = async (id, label) => { let last = ""; for (;;) { const s = await j(await fetch(`${B}/api/jobs/${id}`)); if (s.message !== last) { last = s.message; } if (["done", "failed", "cancelled", "error"].includes(s.status)) return s; await new Promise((r) => setTimeout(r, 1000)); } };
const cat = await j(await fetch(B + "/api/catalog"));
const list = Array.isArray(cat) ? cat : cat.voices || [];
const unsupported = list.filter((v) => !v.supported).map((v) => v.key);
console.log("catalog voices:", list.length, "unsupported:", unsupported.length, unsupported.join(","));
const tests = [
  ["zh_CN-chaowen-medium", "zh", "你好！今天天气很好。我们有25个人去北京。"],
  ["ja_JP-kokoro-medium", "ja", "こんにちは。今日はとても良い天気ですね。"],
  ["th_TH-tsync2-medium", "th", "สวัสดีครับ วันนี้อากาศดีมาก"],
  ["he_IL-saspeech-medium", "he", "שלום, יש לי 25 ספרים."],
  ["uk_UA-ukrainian_tts-medium", "uk", "Привіт! У мене 25 книжок."],
  ["lt_LT-reginute1-medium", "lt", "Labas! Turiu 25 knygas."],
];
for (const [key, lang, text] of tests) {
  const t0 = Date.now();
  const r = await j(await fetch(`${B}/api/catalog/${key}/install`, { method: "POST" }));
  if (r.job_id) { const s = await wait(r.job_id); if (s.status !== "done") { failed++; console.log(key, "INSTALL", s.status, JSON.stringify(s.error || s.message).slice(0, 300)); continue; } }
  const voices = await j(await fetch(`${B}/api/voices?language=${lang}`));
  const v = (Array.isArray(voices) ? voices : voices.voices).find((x) => x.model === key);
  if (!v) { failed++; console.log(key, "no voice listed for", lang); continue; }
  const g = await j(await fetch(`${B}/api/tts`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, voice_id: v.id, language: lang, formats: ["mp3", "wav"] }) }));
  if (!g.job_id) { failed++; console.log(key, "TTS refused", JSON.stringify(g).slice(0, 300)); continue; }
  const s = await wait(g.job_id);
  const res = s.result || {};
  if (s.status !== "done") failed++;
  console.log(`${key}: install+generate ${((Date.now() - t0) / 1000).toFixed(0)} s -> ${s.status}, ${res.duration_s?.toFixed?.(1)} s audio, files ${Object.keys(res.files || {}).join("+")}${s.error ? " ERROR " + JSON.stringify(s.error).slice(0, 300) : ""}`);
}
if (unsupported.length) failed++;
console.log(failed ? `LANGUAGE CHECK FAILED (${failed})` : "LANGUAGE CHECK PASSED");
process.exit(failed ? 1 : 0);
