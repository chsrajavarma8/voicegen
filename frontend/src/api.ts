// Typed client for the VoiceGen backend. Every failure becomes an AppErrorInfo the UI can show in full.

export type Gender = "male" | "female";

export interface License {
  code?: string;
  weights?: string;
  data?: string;
  class?: string;
  commercial?: boolean | null;
  attribution?: string;
}

export interface VoiceParams {
  speed: number;
  pitch: number;
  timbre: number;
  volume: number;
  bass_db: number;
  treble_db: number;
  noise_scale: number | null;
  noise_w: number | null;
  pause_ms: number;
  paragraph_pause_ms: number;
  comma_pause_ms: number;
  seed: number | null;
}

export interface MixEntry {
  speaker: string;
  weight: number;
}
export interface LexiconEntry {
  word: string;
  say: string;
}
export interface Pronunciation {
  lexicon: LexiconEntry[];
  number_mode: "words" | "digits";
  spell_acronyms: boolean;
}

export interface CustomRecord {
  id: string;
  name: string;
  description: string;
  gender: "male" | "female" | "neutral";
  base_voice_id: string;
  language: string | null;
  style: string;
  speaker_mix: MixEntry[];
  params: VoiceParams;
  pronunciation: Pronunciation;
  preview_text: string;
  created_at: string;
  updated_at: string;
}

export interface Voice {
  id: string;
  name: string;
  gender: Gender | "unverified" | "neutral";
  engine: string;
  model: string;
  speaker: string | null;
  seed: number;
  languages: string[];
  region?: string;
  description?: string;
  source: string;
  license: License;
  kind: "builtin" | "downloaded" | "optional" | "reference-conditioned" | "custom";
  installed: boolean;
  preview_available: boolean;
  non_commercial: boolean;
  license_warning: string;
  engine_ready?: boolean;
  num_speakers?: number;
  custom?: CustomRecord;
  base_voice_id?: string;
  base_missing?: boolean;
}

export interface LanguageInfo {
  code: string;
  name: string;
  native: string;
  regions: string[];
}

export interface AppConfig {
  app_name: string;
  version: string;
  web_mode: boolean;
  desktop: boolean;
  max_text_chars: number;
  formats: string[];
  quality: Record<string, string>;
  languages: LanguageInfo[];
  defaults: Record<string, number | string | boolean | null>;
  limits: Record<string, [number, number]>;
  samples: Record<string, string>;
  platform: "windows" | "linux" | "macos" | "other";
}

export interface TTSParams {
  text: string;
  voice_id: string;
  language: string;
  speed?: number;
  volume?: number;
  pitch?: number;
  pause_ms?: number;
  quality: string;
  formats: string[];
}

export interface TTSResultData {
  history_id: string;
  files: Record<string, string>;
  duration_s: number;
  sample_rate: number;
  sentences: number;
  warnings: string[];
  stats: { peak: number; rms_db: number; clipped_samples: number; duration_s: number };
  elapsed_s: number;
  normalized_text: string;
}

export interface AppErrorInfo {
  code: string;
  title: string;
  category: string;
  category_label: string;
  description: string;
  reason: string;
  solution: string;
  technical: string;
  recoverable?: boolean;
}

export interface Job<T = unknown> {
  id: string;
  kind: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number;
  message: string;
  result: T | null;
  error: string | null;
  error_info: AppErrorInfo | null;
  log_tail: string[];
}

export interface HistoryItem {
  id: string;
  created_at: string;
  status: string;
  text: string;
  language: string;
  voice_id: string;
  voice_name: string;
  settings: Record<string, unknown>;
  files: Record<string, string> | null;
  duration_s: number | null;
  elapsed_s: number | null;
  warnings: string[] | null;
  error: string | null;
}

export interface LanguageEntry {
  code: string;
  name: string;
  native: string;
  script: string;
  rules: string;
  regions: { region: string; country: string }[];
  catalog_voices: number;
  supported_voices: number;
  installed_voices: number;
  sample: string;
}

export interface CatalogVoice {
  key: string;
  name: string;
  quality: string;
  language: { code: string; family: string; region: string; name_native: string; name_english: string; country_english: string };
  num_speakers: number;
  supported: boolean;
  phoneme_type: string;
  size_bytes: number;
  installed: boolean;
  bundled: boolean;
  license: { text: string; class: string; commercial: boolean | null; label: string; dataset_url: string };
}

export interface BaseVoices {
  voices: Voice[];
  models: { key: string; name: string; languages: string[]; speakers: string[]; pitch_hz: Record<string, number> }[];
  model_defaults: Record<string, { noise_scale: number; noise_w: number }>;
}

export interface UserSettings {
  default_language: string;
  default_voice_id: string;
  default_format: string;
  formats: string[];
  speed: number;
  volume: number;
  pitch: number;
  pause_ms: number;
  quality: string;
  theme: "system" | "light" | "dark";
  autoplay: boolean;
  reduce_motion: boolean;
  delete_files_with_history: boolean;
  onboarding_done: boolean;
}

export interface ModelStatus {
  id: string;
  name: string;
  engine: string;
  group: string;
  languages: string[];
  installed: boolean;
  loaded: boolean;
  bundled: boolean;
  size_bytes: number;
  code_license: string;
  weights_license: string;
  data_license: string;
  commercial: boolean | null;
  requires_login: boolean;
  notes: string;
  install_command: string;
}

export interface Diagnostics {
  app: { name: string; version: string; build: string; frozen: boolean; web_mode: boolean };
  platform: { os: string; machine: string; python: string };
  paths: Record<string, string>;
  hardware: {
    cpu: string;
    cpu_cores_physical: number;
    cpu_threads: number;
    ram_total_gb: number;
    ram_available_gb: number;
    disk_free_gb: number;
    nvidia_gpus: { name: string; vram_gb: number | null }[];
    onnxruntime: string;
    warnings: string[];
  };
  voices: { total: number; installed: number; custom: number };
  models_loaded: string[];
  models: { id: string; installed: boolean; bundled: boolean; loaded: boolean }[];
  languages: number;
  history_entries: number;
}

export interface ErrorEntry extends AppErrorInfo {
  id: string;
  created_at: string;
  last_seen: string;
  count: number;
  source: "engine" | "interface" | "desktop" | "diagnostics";
  source_label: string;
  context: string;
  app_version: string;
  platform: string;
}

export interface ErrorSummary {
  total: number;
  by_category: Record<string, number>;
  latest_at: string | null;
  categories: Record<string, string>;
  sources: Record<string, string>;
}

export type CheckStatus = "ok" | "warn" | "fail";
export interface DiagnosticCheck {
  id: string;
  name: string;
  category: string;
  status: CheckStatus;
  summary: string;
  details: string[];
  solution: string;
  elapsed_ms: number;
}

export interface RecordingCheck {
  name: string;
  ok: boolean;
  level: "ok" | "warning" | "error";
  message: string;
}
export interface RecordingItem {
  id: string;
  path: string;
  name: string;
  gender: Gender;
  size_bytes: number;
  processed: null | {
    id: string;
    usable: number;
    processed_path: string | null;
    report: { checks: RecordingCheck[]; steps?: string[]; error?: string };
  };
}

export class ApiError extends Error {
  info: AppErrorInfo;
  status: number;
  constructor(status: number, info: AppErrorInfo) {
    super(info.description);
    this.status = status;
    this.info = info;
  }
}

export function toErrorInfo(e: unknown): AppErrorInfo {
  if (e instanceof ApiError) return e.info;
  const msg = e instanceof Error ? e.message : String(e);
  return {
    code: "UNEXPECTED",
    title: "Something went wrong",
    category: "internal",
    category_label: "Internal",
    description: msg,
    reason: "",
    solution: "Try again. If it keeps happening, copy the details and report it on GitHub.",
    technical: msg,
  };
}

const BACKEND_DOWN: AppErrorInfo = {
  code: "BACKEND_UNREACHABLE",
  title: "The speech engine is not responding",
  category: "backend",
  category_label: "Backend",
  description: "VoiceGen could not reach its local speech engine.",
  reason: "The engine process stopped, is still starting, or was blocked by security software.",
  solution: "Wait a few seconds and try again. If it persists, restart VoiceGen. Security software must allow VoiceGen to use 127.0.0.1 (this computer only).",
  technical: "",
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : undefined,
    });
  } catch (e) {
    const info = { ...BACKEND_DOWN, technical: `${init?.method ?? "GET"} ${path}: ${String(e)}` };
    // the engine cannot record this itself: keep it and send it to the error log once the engine answers again
    if (!path.startsWith("/api/errors")) queueClientError(info, `${init?.method ?? "GET"} ${path}`);
    throw new ApiError(0, info);
  }
  if (!res.ok) {
    let info: AppErrorInfo | null = null;
    try {
      const body = await res.json();
      if (body?.error) info = body.error as AppErrorInfo;
      else if (body?.detail) info = { ...toErrorInfo(new Error(String(body.detail))), title: "Request failed" };
    } catch {
      /* not JSON */
    }
    throw new ApiError(
      res.status,
      info ?? {
        ...BACKEND_DOWN,
        code: `HTTP_${res.status}`,
        title: "Request failed",
        description: `The engine answered ${res.status} ${res.statusText}.`,
        technical: `${init?.method ?? "GET"} ${path}`,
      },
    );
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => request<{ status: string; version: string }>("/api/health"),
  config: () => request<AppConfig>("/api/config"),
  diagnostics: () => request<Diagnostics>("/api/diagnostics"),
  runChecks: (only: string[] = []) => request<{ checks: DiagnosticCheck[]; ran_at: string }>("/api/diagnostics/run", json("POST", { only })),
  errors: (p: { category?: string; source?: string; q?: string; limit?: number } = {}) => {
    const q = new URLSearchParams(
      Object.entries(p)
        .filter(([, v]) => v !== undefined && v !== "")
        .map(([k, v]) => [k, String(v)]),
    );
    return request<ErrorEntry[]>(`/api/errors${q.size ? `?${q}` : ""}`);
  },
  errorSummary: () => request<ErrorSummary>("/api/errors/summary"),
  reportError: (body: {
    code?: string;
    title: string;
    description?: string;
    category?: string;
    reason?: string;
    solution?: string;
    technical?: string;
    context?: string;
  }) => request<ErrorEntry>("/api/errors", json("POST", body)),
  deleteError: (id: string) => request(`/api/errors/${encodeURIComponent(id)}`, { method: "DELETE" }),
  clearErrors: () => request<{ deleted: number }>("/api/errors", { method: "DELETE" }),
  logs: (lines = 200) => request<{ lines: string[] }>(`/api/logs?lines=${lines}`),
  voices: (params: { gender?: string; language?: string } = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return request<Voice[]>(`/api/voices${q.size ? `?${q}` : ""}`);
  },
  baseVoices: () => request<BaseVoices>("/api/base-voices"),
  previewUrl: (id: string, bust = "") => `/api/voices/${encodeURIComponent(id)}/preview${bust ? `?v=${bust}` : ""}`,
  deleteVoice: (id: string) => request(`/api/voices/${encodeURIComponent(id)}`, { method: "DELETE" }),
  customVoices: () => request<Voice[]>("/api/custom-voices"),
  createVoice: (body: unknown) => request<Voice>("/api/custom-voices", json("POST", body)),
  updateVoice: (id: string, body: unknown) => request<Voice>(`/api/custom-voices/${id}`, json("PUT", body)),
  renameVoice: (id: string, name: string) => request<Voice>(`/api/custom-voices/${id}/name`, json("PATCH", { name })),
  duplicateVoice: (id: string) => request<Voice>(`/api/custom-voices/${id}/duplicate`, json("POST")),
  studioPreview: (body: unknown) => request<{ job_id: string }>("/api/studio/preview", json("POST", body)),
  tts: (p: TTSParams) => request<{ job_id: string; history_id: string; warnings: string[] }>("/api/tts", json("POST", p)),
  job: <T>(id: string) => request<Job<T>>(`/api/jobs/${id}`),
  cancelJob: (id: string) => request<Job>(`/api/jobs/${id}/cancel`, { method: "POST" }),
  history: (limit = 200, q = "") => request<HistoryItem[]>(`/api/history?limit=${limit}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  deleteHistory: (id: string, files = true) => request(`/api/history/${id}?delete_files=${files}`, { method: "DELETE" }),
  clearHistory: (files = true) => request<{ deleted: number }>(`/api/history?delete_files=${files}`, { method: "DELETE" }),
  languages: () => request<LanguageEntry[]>("/api/languages"),
  catalog: (language?: string) => request<CatalogVoice[]>(`/api/catalog${language ? `?language=${language}` : ""}`),
  installVoice: (key: string) => request<{ job_id: string | null; installed: boolean }>(`/api/catalog/${encodeURIComponent(key)}/install`, { method: "POST" }),
  removeVoice: (key: string) =>
    request<{ removed: boolean; affected_custom_voices: string[] }>(`/api/catalog/${encodeURIComponent(key)}`, { method: "DELETE" }),
  models: () => request<ModelStatus[]>("/api/models"),
  settings: () => request<UserSettings>("/api/settings"),
  saveSettings: (s: UserSettings) => request<UserSettings>("/api/settings", json("PUT", s)),
  resetSettings: () => request<UserSettings>("/api/settings", { method: "DELETE" }),
  recordings: () => request<{ input_dir: string; items: RecordingItem[] }>("/api/recordings"),
  uploadRecording: (gender: Gender, file: File) => {
    const fd = new FormData();
    fd.append("gender", gender);
    fd.append("file", file);
    return request<{ saved: string }>("/api/recordings/upload", { method: "POST", body: fd });
  },
  uploadBatch: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<BatchUpload>("/api/batch", { method: "POST", body: fd });
  },
  startBatch: (batchId: string, p: BatchParams) => request<{ job_id: string; scripts: number }>(`/api/batch/${batchId}/start`, json("POST", p)),
  discardBatch: (batchId: string) => request<{ ok: boolean }>(`/api/batch/${batchId}`, { method: "DELETE" }),
  processRecordings: () => request<Job>("/api/recordings/process", { method: "POST" }),
  createReferenceVoice: (body: unknown) => request<Voice>("/api/voices/reference", json("POST", body)),
  similarity: () => request<SimilarityTable>("/api/voices/similarity"),
  trainingStatus: (gender: Gender) => request<TrainingStatus>(`/api/training/status?gender=${gender}`),
  startTraining: (body: { gender: Gender; voice_name: string; epochs: number; batch_size: number }) =>
    request<{ job_id: string; run_id: string }>("/api/training/start", json("POST", body)),
};

export interface BatchScript {
  path: string;
  output: string;
  chars: number;
  problem: string | null;
}
export interface BatchUpload {
  batch_id: string;
  file_name: string;
  scripts: BatchScript[];
  ready: number;
  total_chars: number;
  ignored: string[];
  ignored_count: number;
  max_scripts: number;
}
export type BatchItemStatus = "queued" | "running" | "done" | "failed" | "skipped" | "cancelled";
export interface BatchItem {
  path: string;
  output: string;
  chars: number;
  status: BatchItemStatus;
  problem: string | null;
  duration_s?: number;
  files?: Record<string, string>;
  history_id?: string;
}
export interface BatchResult {
  items: BatchItem[];
  zip: { name: string; url: string } | null;
  summary?: Record<"done" | "failed" | "skipped" | "cancelled", number>;
}
export interface BatchParams {
  voice_id: string;
  language: string;
  speed?: number;
  pitch?: number;
  volume?: number;
  pause_ms?: number;
  quality?: string;
  formats: string[];
}

export interface SimilarityTable {
  voices: string[];
  matrix: number[][];
  threshold?: number;
  [k: string]: unknown;
}
export interface TrainingStatus {
  can_start: boolean;
  reasons: string[];
  hardware: { cpu: string; ram_total_gb: number; nvidia_gpus: { name: string }[]; cuda_available: boolean };
  dataset: { clips: unknown[]; errors: string[]; total_minutes?: number };
  runs: { id: string; status: string; created_at: string; error?: string | null }[];
}

/** Poll a job until it ends. Returns a stop function. */
export function pollJob<T>(id: string, onUpdate: (j: Job<T>) => void, intervalMs = 350): () => void {
  let stopped = false;
  let failures = 0;
  const tick = async () => {
    if (stopped) return;
    try {
      const j = await api.job<T>(id);
      failures = 0;
      if (stopped) return;
      onUpdate(j);
      if (j.status === "done" || j.status === "failed" || j.status === "cancelled") return;
    } catch (e) {
      if (++failures < 5) {
        setTimeout(tick, 800);
        return;
      }
      const info = toErrorInfo(e);
      onUpdate({ id, kind: "", status: "failed", progress: 0, message: "", result: null, error: info.description, error_info: info, log_tail: [] });
      return;
    }
    setTimeout(tick, intervalMs);
  };
  tick();
  return () => {
    stopped = true;
  };
}

/** Desktop bridge exposed by the Electron preload script (absent in a normal browser). */
export interface DesktopBridge {
  version: string;
  openExternal: (url: string) => Promise<void>;
  openFolder: (which: "outputs" | "logs" | "data") => Promise<string>;
  copyText: (text: string) => Promise<void>;
}
declare global {
  interface Window {
    voicegen?: DesktopBridge;
  }
}
export const desktop = (): DesktopBridge | undefined => window.voicegen;

export function formatBytes(n: number): string {
  if (n >= 1e9) return `${(n / 1e9).toFixed(2)} GB`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(0)} MB`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(0)} KB`;
  return `${n} B`;
}

export function formatDuration(s: number | null | undefined): string {
  if (s == null) return "–";
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return m ? `${m}:${String(sec).padStart(2, "0")}` : `${s.toFixed(1)} s`;
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (window.voicegen) await window.voicegen.copyText(text);
    else await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function errorReport(e: AppErrorInfo, version?: string): string {
  return [
    `VoiceGen ${version ?? ""} error report`,
    `Title: ${e.title}`,
    `Code: ${e.code}`,
    `Category: ${e.category_label || e.category}`,
    `What happened: ${e.description}`,
    e.reason ? `Possible reason: ${e.reason}` : "",
    e.solution ? `Suggested solution: ${e.solution}` : "",
    e.technical ? `Technical details: ${e.technical}` : "",
    `Time: ${new Date().toISOString()}`,
    `Platform: ${navigator.userAgent}`,
  ]
    .filter(Boolean)
    .join("\n");
}

// ---------------------------------------------------------------- interface errors → central error log
const QUEUE_KEY = "voicegen.pendingErrors";

interface QueuedError {
  info: AppErrorInfo;
  context: string;
  at: string;
}

function readQueue(): QueuedError[] {
  try {
    return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]") as QueuedError[];
  } catch {
    return [];
  }
}

/** Remember an error that could not be sent (engine unreachable); sent by flushClientErrors later. */
export function queueClientError(info: AppErrorInfo, context: string): void {
  try {
    const q = readQueue();
    const last = q[q.length - 1];
    if (last && last.info.code === info.code && last.context === context) return; // one entry per outage
    q.push({ info, context, at: new Date().toISOString() });
    localStorage.setItem(QUEUE_KEY, JSON.stringify(q.slice(-20)));
  } catch {
    /* storage unavailable */
  }
}

export async function flushClientErrors(): Promise<void> {
  const q = readQueue();
  if (!q.length) return;
  localStorage.removeItem(QUEUE_KEY);
  for (const e of q) {
    try {
      await api.reportError({
        code: e.info.code.replace(/[^A-Z0-9_]/g, "_") || "UI_ERROR",
        title: e.info.title,
        description: e.info.description,
        category: e.info.category,
        reason: e.info.reason,
        solution: e.info.solution,
        technical: `${e.info.technical}\nFirst seen: ${e.at}`,
        context: e.context,
      });
    } catch {
      /* the engine is gone again; drop it rather than loop */
    }
  }
}

/** Send an error the interface caught (script error, crashed component) to the error log. Never throws. */
export function reportClientError(e: unknown, context: string): void {
  const err = e instanceof Error ? e : new Error(String(e));
  const info: AppErrorInfo = {
    code: "UI_ERROR",
    title: "The interface hit an unexpected error",
    category: "internal",
    category_label: "Internal",
    description: err.message.slice(0, 500) || "Unknown error",
    reason: "A part of the window ran into a programming error. Your data is not affected.",
    solution: "Reload the window (Ctrl + R). If it happens again, copy the details and report it on GitHub Issues.",
    technical: (err.stack || String(err)).slice(0, 4000),
  };
  api.reportError({ ...info, context }).catch(() => queueClientError(info, context));
}
