// VoiceGen desktop shell: starts the bundled speech engine on 127.0.0.1 and shows the interface.
"use strict";

const { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, shell } = require("electron");
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const os = require("node:os");
const path = require("node:path");

const VERSION = app.getVersion();
const DEV = !app.isPackaged;
const ROOT = __dirname;
const WIN = process.platform === "win32";

// Folders. Windows: Electron caches in %LOCALAPPDATA%\VoiceGen, user data (voices, history, settings) in
// %APPDATA%\VoiceGen. Ubuntu: caches in ~/.cache/VoiceGen, user data in ~/.config/VoiceGen.
// Generated audio: Documents/VoiceGen on both. Uninstalling never deletes user data.
const CACHE_ROOT = WIN
  ? (process.env.LOCALAPPDATA || app.getPath("appData"))
  : (process.env.XDG_CACHE_HOME || path.join(os.homedir(), ".cache"));
app.setPath("userData", path.join(CACHE_ROOT, "VoiceGen", "shell"));
const DATA_DIR = process.env.VOICEGEN_DATA_DIR || path.join(app.getPath("appData"), "VoiceGen");
function documentsDir() {
  try { return app.getPath("documents"); } catch { return path.join(os.homedir(), "Documents"); }
}
const OUTPUT_DIR = process.env.VOICEGEN_OUTPUT_DIR || path.join(documentsDir(), "VoiceGen");
const LOG_DIR = path.join(DATA_DIR, "logs");

const ENGINE_NAME = WIN ? "voicegen-engine.exe" : "voicegen-engine";
const ENGINE = DEV
  ? path.join(ROOT, "dist-engine", "voicegen-engine", ENGINE_NAME)
  : path.join(process.resourcesPath, "engine", ENGINE_NAME);
const BUNDLED_MODELS = DEV ? path.join(ROOT, "staging", "models") : path.join(process.resourcesPath, "models");

let engine = null;
let engineTail = [];
let port = 0;
let mainWindow = null;
let splash = null;
let startupError = null;
let quitting = false;
let starting = false;

// ------------------------------------------------------------------ logging (no personal paths)
// No personal paths, user names or secrets in logs and error reports.
const SECRET_KV = /\b(["']?[\w.-]*?(?:pass(?:word|wd|phrase)?|pwd|secret|token|authorization|api[_-]?key|apikey|access[_-]?key|private[_-]?key|session[_-]?id|cookie|credentials?)s?["']?)(\s*[:=]\s*)("[^"]*"|'[^']*'|[^\s,;&})\]]+)/gi;
const SECRET_TOKENS = [/\b(Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=-]{8,}/gi, /\bhf_[A-Za-z0-9]{20,}\b/g, /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bgithub_pat_[A-Za-z0-9_]{20,}\b/g, /\bsk-[A-Za-z0-9_-]{20,}\b/g, /\bAKIA[0-9A-Z]{16}\b/g];
const USER = (() => { try { return os.userInfo().username; } catch { return ""; } })();
function redact(s) {
  let out = String(s).split(os.homedir()).join("~");
  if (USER && USER.length > 2) out = out.replace(new RegExp(`(?<![A-Za-z0-9])${USER.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![A-Za-z0-9])`, "gi"), "<user>");
  out = out.replace(/\b([a-z][a-z0-9+.-]*:\/\/)[^/\s:@]+:[^/\s@]+@/gi, "$1<redacted>@");
  for (const rx of SECRET_TOKENS) out = out.replace(rx, (m, scheme) => (/^(Bearer|Basic|Token)$/i.test(scheme || "") ? `${scheme} <redacted>` : "<redacted>"));
  return out.replace(SECRET_KV, (_m, k, sep) => `${k}${sep}<redacted>`);
}
function log(line) {
  try {
    fs.mkdirSync(LOG_DIR, { recursive: true });
    fs.appendFileSync(path.join(LOG_DIR, "shell.log"), `${new Date().toISOString()} ${redact(line)}\n`);
  } catch { /* logging must never break the app */ }
}

// ------------------------------------------------------------------ single instance
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    const w = mainWindow || splash;
    if (w) { if (w.isMinimized()) w.restore(); w.focus(); }
  });
}

// ------------------------------------------------------------------ engine
function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => { const p = srv.address().port; srv.close(() => resolve(p)); });
  });
}

function health(p) {
  return new Promise((resolve) => {
    const req = http.get({ host: "127.0.0.1", port: p, path: "/api/health", timeout: 1500 }, (res) => {
      let body = "";
      res.on("data", (c) => (body += c));
      res.on("end", () => { try { resolve(res.statusCode === 200 && JSON.parse(body).status === "ok"); } catch { resolve(false); } });
    });
    req.on("error", () => resolve(false));
    req.on("timeout", () => { req.destroy(); resolve(false); });
  });
}

// Errors that happen while the engine is not running are written here; the engine imports them into the
// central error log (Errors section) the next time it starts.
function recordShellError(info) {
  try {
    fs.mkdirSync(LOG_DIR, { recursive: true });
    const entry = { category: "engine", ...info, created_at: new Date().toISOString().replace(/\.\d+Z$/, "+00:00"), version: VERSION,
      technical: redact(info.technical || ""), context: info.context || "desktop app" };
    fs.appendFileSync(path.join(LOG_DIR, "shell-errors.jsonl"), JSON.stringify(entry) + "\n");
  } catch { /* must never break the app */ }
}

function fail(code, title, description, reason, solution) {
  startupError = { code, title, description, reason, solution, category: "engine", category_label: "Speech engine",
    technical: redact(engineTail.slice(-60).join("\n")), version: VERSION };
  log(`startup failed: ${code} ${description}`);
  recordShellError({ ...startupError, context: "engine start-up" });
}

async function startEngine() {
  startupError = null;
  engineTail = [];
  if (!fs.existsSync(ENGINE)) {
    fail("ENGINE_MISSING", "The speech engine is missing", "VoiceGen could not find its speech engine program.",
      `The installation is incomplete, or security software removed or quarantined ${ENGINE_NAME}.`,
      "Reinstall VoiceGen from the official GitHub release. If your antivirus quarantined the file, restore it and allow VoiceGen.");
    return false;
  }
  port = await freePort();
  fs.mkdirSync(DATA_DIR, { recursive: true });
  fs.mkdirSync(OUTPUT_DIR, { recursive: true });
  const env = {
    ...process.env,
    VOICEGEN_DESKTOP: "true",
    VOICEGEN_DATA_DIR: DATA_DIR,
    VOICEGEN_OUTPUT_DIR: OUTPUT_DIR,
    VOICEGEN_BUNDLED_MODELS_DIR: BUNDLED_MODELS,
    VOICEGEN_WEB_MODE: "false",
    PYTHONUTF8: "1",
  };
  log(`starting engine on port ${port}`);
  starting = true;
  const proc = spawn(ENGINE, ["--port", String(port), "--parent-pid", String(process.pid)], { env, windowsHide: true, stdio: ["ignore", "pipe", "pipe"] });
  engine = proc;
  const collect = (buf) => {
    for (const line of buf.toString("utf8").split(/\r?\n/)) if (line.trim()) engineTail.push(line);
    if (engineTail.length > 400) engineTail = engineTail.slice(-200);
  };
  engine.stdout.on("data", collect);
  engine.stderr.on("data", collect);
  let exited = null;
  engine.on("exit", (code, signal) => {
    exited = { code, signal };
    log(`engine exited code=${code} signal=${signal}`);
    // only a crash of the current engine after it was ready; startup failures are handled below
    if (!quitting && !starting && engine === proc && mainWindow && !mainWindow.isDestroyed()) onEngineCrash();
  });
  engine.on("error", (e) => { exited = { code: -1 }; engineTail.push(String(e)); });

  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    if (exited) {
      starting = false;
      fail("ENGINE_EXITED", "The speech engine stopped while starting", `The engine closed unexpectedly (exit code ${exited.code}).`,
        "A required file is damaged, the data folder is not writable, or security software blocked the engine.",
        "Restart VoiceGen. If it happens again, reinstall it and make sure your antivirus allows VoiceGen. Copy the details below when reporting the problem.");
      return false;
    }
    if (await health(port)) { starting = false; log("engine ready"); return true; }
    await new Promise((r) => setTimeout(r, 300));
  }
  fail("ENGINE_TIMEOUT", "The speech engine did not start", "The engine did not answer within two minutes.",
    "The computer is very busy, or security software is blocking connections to 127.0.0.1 (this computer only).",
    "Close other heavy programs and press Try again. Allow VoiceGen in your firewall or antivirus if it asks.");
  starting = false;
  stopEngine();
  return false;
}

function stopEngine() {
  if (!engine || engine.exitCode !== null || engine.signalCode !== null) return;
  const proc = engine;
  try {
    if (WIN) spawnSync("taskkill", ["/pid", String(proc.pid), "/T", "/F"], { windowsHide: true });
    else {
      proc.kill("SIGTERM");
      // the engine also exits by itself when this process is gone; SIGKILL if it ignores SIGTERM
      setTimeout(() => { if (proc.exitCode === null && proc.signalCode === null) { try { proc.kill("SIGKILL"); } catch { /* gone */ } } }, 3000).unref();
    }
  } catch (e) { log(`stop failed: ${e}`); }
}

let crashDialogOpen = false;
async function onEngineCrash() {
  if (crashDialogOpen) return;
  crashDialogOpen = true;
  log("engine crashed; asking to restart");
  recordShellError({ code: "ENGINE_CRASHED", title: "The speech engine stopped unexpectedly",
    description: "The speech engine process ended while VoiceGen was running.",
    reason: "The computer ran out of memory, security software stopped the engine, or a damaged file caused a crash.",
    solution: "Press Restart engine. If it happens again, run the checks in Errors and reinstall VoiceGen if a check fails.",
    technical: engineTail.slice(-60).join("\n"), context: "engine crash" });
  const { response } = await dialog.showMessageBox(mainWindow, {
    type: "error", title: "VoiceGen", message: "The speech engine stopped unexpectedly.",
    detail: "Your voices, history and settings are saved. Restart the engine to continue.",
    buttons: ["Restart engine", "Quit"], defaultId: 0, cancelId: 1, noLink: true,
  });
  crashDialogOpen = false;
  if (response === 1) return app.quit();
  if (await startEngine()) { log("engine restarted after crash"); mainWindow.loadURL(`http://127.0.0.1:${port}/`); }
  else { const w = mainWindow; mainWindow = null; showError(); if (w && !w.isDestroyed()) w.destroy(); }
}

// ------------------------------------------------------------------ windows
const ICON = path.join(ROOT, "build", "icon.png");
const PRELOAD = path.join(ROOT, "preload.js");
const webPreferences = { preload: PRELOAD, contextIsolation: true, sandbox: true, nodeIntegration: false, spellcheck: true };

function createSplash() {
  splash = new BrowserWindow({ width: 400, height: 300, frame: false, resizable: false, show: false, icon: ICON, backgroundColor: "#f3f5f9", webPreferences });
  splash.loadFile(path.join(ROOT, "splash.html"));
  splash.once("ready-to-show", () => splash && splash.show());
}

function windowStatePath() { return path.join(app.getPath("userData"), "window.json"); }
function loadBounds() { try { return JSON.parse(fs.readFileSync(windowStatePath(), "utf8")); } catch { return {}; } }

function guardNavigation(win) {
  const isExternal = (url) => /^(https?:|mailto:|tel:)/i.test(url) && !url.startsWith(`http://127.0.0.1:${port}`);
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (isExternal(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (e, url) => {
    if (url.startsWith(`http://127.0.0.1:${port}`) || url.startsWith("file:")) return;
    e.preventDefault();
    if (isExternal(url)) shell.openExternal(url);
  });
}

function createMain() {
  const b = loadBounds();
  mainWindow = new BrowserWindow({
    width: b.width || 1280, height: b.height || 840, x: b.x, y: b.y, minWidth: 900, minHeight: 600,
    show: false, title: "VoiceGen", icon: ICON, backgroundColor: "#f3f5f9", autoHideMenuBar: true, webPreferences,
  });
  if (b.maximized) mainWindow.maximize();
  guardNavigation(mainWindow);
  mainWindow.on("close", () => {
    try {
      fs.writeFileSync(windowStatePath(), JSON.stringify({ ...mainWindow.getNormalBounds(), maximized: mainWindow.isMaximized() }));
    } catch { /* optional */ }
  });
  mainWindow.on("closed", () => { mainWindow = null; });
  mainWindow.once("ready-to-show", () => {
    mainWindow.show();
    if (splash) { splash.destroy(); splash = null; }
  });
  mainWindow.webContents.on("render-process-gone", (_e, d) => log(`renderer gone: ${d.reason}`));
  mainWindow.loadURL(`http://127.0.0.1:${port}/`);
}

function showError() {
  const win = new BrowserWindow({ width: 640, height: 560, title: "VoiceGen", icon: ICON, backgroundColor: "#f3f5f9", autoHideMenuBar: true, webPreferences });
  guardNavigation(win);
  win.loadFile(path.join(ROOT, "error.html"));
  if (splash) { splash.destroy(); splash = null; }
  return win;
}

async function boot() {
  createSplash();
  if (await startEngine()) createMain();
  else showError();
}

// ------------------------------------------------------------------ bridge (see preload.js)
const FOLDERS = { outputs: () => OUTPUT_DIR, logs: () => LOG_DIR, data: () => DATA_DIR };
ipcMain.on("vg:version", (e) => { e.returnValue = VERSION; });
ipcMain.handle("vg:openExternal", (_e, url) => {
  if (typeof url !== "string" || !/^(https:|http:|mailto:|tel:)/i.test(url)) throw new Error("Blocked link");
  return shell.openExternal(url);
});
ipcMain.handle("vg:openFolder", async (_e, which) => {
  const get = FOLDERS[which];
  if (!get) throw new Error("Unknown folder");
  const dir = get();
  fs.mkdirSync(dir, { recursive: true });
  const err = await shell.openPath(dir);
  if (err) throw new Error(err);
  return redact(dir);
});
ipcMain.handle("vg:copyText", (_e, text) => { clipboard.writeText(String(text).slice(0, 200_000)); });
ipcMain.handle("vg:startupError", () => startupError);
ipcMain.handle("vg:retry", async (e) => {
  const win = BrowserWindow.fromWebContents(e.sender);
  stopEngine();
  if (await startEngine()) { createMain(); if (win) win.destroy(); return true; }
  return false;
});
ipcMain.handle("vg:openLogs", () => shell.openPath(LOG_DIR));
ipcMain.handle("vg:quit", () => app.quit());

// ------------------------------------------------------------------ lifecycle
if (WIN) app.setAppUserModelId("site.rajavarma.voicegen");
Menu.setApplicationMenu(null);
app.whenReady().then(boot);
app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => { quitting = true; stopEngine(); });
process.on("uncaughtException", (e) => log(`uncaught: ${e && e.stack}`));
