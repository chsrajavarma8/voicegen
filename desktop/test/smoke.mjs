// Smoke test of the desktop app (Windows and Ubuntu): node test/smoke.mjs [path-to-VoiceGen.exe | /opt/VoiceGen/voicegen]
// Without an argument it runs the unpackaged shell (electron .). Uses an isolated data folder.
// Linux CI runs it under xvfb-run. Options: --keep-data --default-paths --clean-env --expect-persisted --no-crash
//   --extra-args=<a,b> (extra command-line arguments for the app, e.g. --no-sandbox)
import { _electron as electron } from "playwright-core";
import { execSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const exe = process.argv[2];
const keep = process.argv.includes("--keep-data");
const tmp = process.env.VG_SMOKE_DIR || fs.mkdtempSync(path.join(os.tmpdir(), "voicegen-smoke-"));
// --default-paths: use the app's real folders (%APPDATA%\VoiceGen, Documents\VoiceGen) instead of a temp folder.
const defaults = process.argv.includes("--default-paths");
// --clean-env: only the variables a fresh Windows account has, PATH = Windows folders (no Python, Node or Git)
const base = process.argv.includes("--clean-env")
  ? Object.fromEntries(["SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "USERPROFILE", "USERNAME", "APPDATA",
      "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "PUBLIC",
      "COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "PATHEXT", "ComSpec"]
      .filter((k) => process.env[k] !== undefined).map((k) => [k, process.env[k]])
      .concat([["PATH", `${process.env.SystemRoot}\\System32;${process.env.SystemRoot};${process.env.SystemRoot}\\System32\\Wbem`]]))
  : { ...process.env };
if (process.argv.includes("--clean-env")) console.log("    clean environment:", Object.keys(base).length, "variables, PATH =", base.PATH);
const env = defaults ? base : { ...base, VOICEGEN_DATA_DIR: path.join(tmp, "data"), VOICEGEN_OUTPUT_DIR: path.join(tmp, "outputs") };
if (defaults) { delete env.VOICEGEN_DATA_DIR; delete env.VOICEGEN_OUTPUT_DIR; }
const ok = (c, m) => { if (!c) throw new Error("FAILED: " + m); console.log("ok  " + m); };
// wait for a result; on timeout print what the window shows (alerts, errors, status) so the failure is explained
async function waitFor(page, locator, timeout, what) {
  try { await locator.waitFor({ timeout }); } catch (e) {
    const alerts = await page.locator('[role=alert], [role=status]').allInnerTexts().catch(() => []);
    console.log(`FAILED waiting for ${what}. URL ${page.url()}\nWindow shows:\n${alerts.join("\n---\n").slice(0, 3000)}`);
    throw e;
  }
}
const WIN = process.platform === "win32";
const enginePids = () => {
  if (WIN) return execSync('tasklist /FI "IMAGENAME eq voicegen-engine.exe" /FO CSV /NH', { encoding: "utf8" }).split("\n").filter((l) => l.includes("voicegen-engine")).map((l) => l.split('","')[1]);
  try { return execSync("pgrep -x voicegen-engine", { encoding: "utf8" }).split("\n").map((l) => l.trim()).filter(Boolean); } catch { return []; }
};
const engines = () => enginePids().length;
const killPid = (pid) => (WIN ? execSync(`taskkill /PID ${pid} /F`) : process.kill(Number(pid), "SIGKILL"));
const extraArgs = (process.argv.find((a) => a.startsWith("--extra-args=")) || "").slice("--extra-args=".length).split(",").filter(Boolean);

const before = engines();
const pidsBefore = new Set(enginePids());
const t0 = Date.now();
const app = exe ? await electron.launch({ executablePath: exe, args: extraArgs, env, timeout: 120_000 })
  : await electron.launch({ args: [".", ...extraArgs], cwd: path.resolve(import.meta.dirname, ".."), env, timeout: 120_000 });
let page;
for (let i = 0; i < 240 && !page; i++) {
  page = app.windows().find((w) => w.url().startsWith("http://127.0.0.1"));
  if (!page) await new Promise((r) => setTimeout(r, 500));
}
ok(page, "main window opened");
if (defaults) {
  const p = await app.evaluate(({ app }) => ({ docs: app.getPath("documents"), appData: app.getPath("appData") }));
  env.VOICEGEN_OUTPUT_DIR = path.join(p.docs, "VoiceGen");
  env.VOICEGEN_DATA_DIR = path.join(p.appData, "VoiceGen");
  console.log("    default folders:", env.VOICEGEN_DATA_DIR.replace(os.homedir(), "~"), "|", env.VOICEGEN_OUTPUT_DIR.replace(os.homedir(), "~"));
}
await page.getByRole("heading", { name: "Home", level: 1 }).waitFor({ timeout: 60_000 });
console.log(`    startup took ${((Date.now() - t0) / 1000).toFixed(1)} s`);
ok((await page.title()) === "VoiceGen", "window title is VoiceGen");
ok(await page.evaluate(() => window.voicegen?.version) === "1.0.0", "desktop bridge reports version 1.0.0");
ok(engines() === before + 1, "one engine process running");
await page.getByLabel("Text", { exact: true }).fill("VoiceGen desktop test. ఇది ఒక పరీక్ష.");
await page.getByRole("button", { name: "Language", exact: true }).click();
await page.getByRole("option", { name: /Telugu/ }).click();
await page.getByRole("button", { name: "Generate speech" }).click();
await page.getByRole("heading", { name: "Your audio" }).waitFor({ timeout: 90_000 });
ok(true, "speech generated");
const custom = await page.evaluate(async () => (await (await fetch("/api/custom-voices")).json()).map((v) => v.name));
if (process.argv.includes("--expect-persisted")) {
  ok(custom.includes("Smoke Voice"), "custom voice survived the restart");
  const hist = await page.evaluate(async () => (await (await fetch("/api/history")).json()).length);
  ok(hist >= 2, `history survived the restart (${hist} entries)`);
} else if (!custom.includes("Smoke Voice")) {
  const r = await page.evaluate(async () => (await fetch("/api/custom-voices", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: "Smoke Voice", base_voice_id: "en-female-04", params: { speed: 0.9, pitch: -1 } }) })).status);
  ok(r === 201, "custom voice saved");
}
const files = fs.readdirSync(env.VOICEGEN_OUTPUT_DIR);
ok(files.some((f) => f.endsWith(".mp3")) && files.some((f) => f.endsWith(".wav")), `audio saved to output folder (${files.length} files)`);
ok(fs.existsSync(path.join(env.VOICEGEN_DATA_DIR, "studio.sqlite3")), "history database in data folder");
await page.evaluate(() => window.voicegen.copyText("voicegen-clipboard-check"));
ok((await app.evaluate(({ clipboard }) => clipboard.readText())) === "voicegen-clipboard-check", "copy to clipboard works");
let blocked = false;
try { await page.evaluate(() => window.voicegen.openExternal("file:///C:/Windows")); } catch { blocked = true; }
ok(blocked, "bridge refuses non-web links");
ok(await page.evaluate(() => typeof window.require === "undefined" && typeof window.process === "undefined"), "renderer has no Node access");
if (!process.argv.includes("--no-crash")) {
  // Engine crash: stub the native "Restart engine?" dialog to answer Restart, kill the engine, expect recovery.
  await app.evaluate(({ dialog }) => { globalThis.__asked = 0; dialog.showMessageBox = async () => { globalThis.__asked++; return { response: 0 }; }; });
  const oldUrl = page.url();
  const victim = enginePids().find((p) => !pidsBefore.has(p));
  killPid(victim);
  await page.waitForURL((u) => !u.href.startsWith(new URL(oldUrl).origin), { timeout: 120_000 });
  ok((await app.evaluate(() => globalThis.__asked)) === 1, "engine crash shows the restart prompt once");
  ok(engines() === before + 1 && !enginePids().includes(victim), "a new engine replaced the crashed one");
  await page.getByLabel("Text", { exact: true }).fill("Back after a restart.");
  await page.getByRole("button", { name: "Generate speech" }).click();
  await waitFor(page, page.getByRole("heading", { name: "Your audio" }), 90_000, "speech after the engine restart");
  ok(true, "speech works after the engine restart");
  const crashLogged = await page.evaluate(async () => (await (await fetch("/api/errors?source=desktop")).json()).some((e) => e.code === "ENGINE_CRASHED"));
  ok(crashLogged, "the crash is recorded in the Errors log (source: desktop app)");
}
const origin = new URL(page.url()).origin;
await page.goto(`${origin}/about`);
await page.getByText("Version V1.0.0").waitFor();
ok(true, "Help → About shows V1.0.0 (old /about link redirects)");
await page.goto(`${origin}/errors`);
await page.getByRole("heading", { name: "Errors", level: 1 }).waitFor();
await page.getByRole("button", { name: "Run checks" }).click();
await page.locator("[data-check=engine]").waitFor({ timeout: 120_000 });
const checks = await page.locator("[data-check]").evaluateAll((els) => els.map((e) => [e.getAttribute("data-check"), e.getAttribute("data-status")]));
console.log("    checks:", checks.map(([k, v]) => `${k}=${v}`).join(" "));
ok(checks.length === 8, "all 8 diagnostic checks ran");
ok(checks.every(([k, v]) => v !== "fail"), "no diagnostic check failed");
ok(checks.find(([k]) => k === "engine")[1] === "ok", "engine check generated speech");
await app.close();
await new Promise((r) => setTimeout(r, 1500));
ok(engines() === before, "engine stopped after closing the app");
if (!keep && !process.env.VG_SMOKE_DIR) fs.rmSync(tmp, { recursive: true, force: true });
console.log("SMOKE TEST PASSED");
