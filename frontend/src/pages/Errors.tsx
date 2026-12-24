import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Check, CheckCircle2, ChevronRight, Copy, RefreshCw, Search, ShieldCheck, Stethoscope, Trash2, XCircle } from "lucide-react";
import {
  api,
  copyToClipboard,
  formatDate,
  toErrorInfo,
  type AppErrorInfo,
  type CheckStatus,
  type Diagnostics,
  type DiagnosticCheck,
  type ErrorEntry,
  type ErrorSummary,
} from "../api";
import { useApp } from "../App";
import { Badge, Button, EmptyState, ErrorCard, IconButton, Notice, PageHeader, ProgressBar, SectionTitle, Select, cx, useFeedback } from "../components/ui";

// ---------------------------------------------------------------- audio devices (checked in the window that plays audio)
export async function checkAudioDevices(): Promise<DiagnosticCheck> {
  const t0 = performance.now();
  const c: DiagnosticCheck = { id: "audio", name: "Audio playback", category: "audio", status: "ok", summary: "", details: [], solution: "", elapsed_ms: 0 };
  try {
    const probe = new Audio();
    const formats = { MP3: probe.canPlayType("audio/mpeg"), WAV: probe.canPlayType("audio/wav"), FLAC: probe.canPlayType("audio/flac") };
    const playable = Object.entries(formats)
      .filter(([, v]) => v)
      .map(([k]) => k);
    c.details.push(`Playable formats: ${playable.join(", ") || "none"}`);
    let outputs = -1;
    if (navigator.mediaDevices?.enumerateDevices) {
      const devices = await navigator.mediaDevices.enumerateDevices();
      outputs = devices.filter((d) => d.kind === "audiooutput").length;
      c.details.push(`Audio output devices: ${outputs}`);
    }
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (Ctx) {
      const ctx = new Ctx();
      c.details.push(`Audio system: ${ctx.sampleRate} Hz, ${ctx.destination.maxChannelCount} channel(s)`);
      await ctx.close();
    }
    if (playable.length < 2) {
      c.status = "fail";
      c.summary = "This window cannot play the audio formats VoiceGen produces.";
      c.solution = "Reinstall VoiceGen. Generated files can still be opened with another player from the audio folder.";
    } else if (outputs === 0) {
      c.status = "warn";
      c.summary = "No speaker or headphones were found.";
      c.solution =
        "Connect speakers or headphones, or enable the output device in your system sound settings (Windows: Settings → System → Sound; Ubuntu: Settings → Sound). Generating and saving audio still works.";
    } else {
      c.summary = outputs > 0 ? `${outputs} output device(s) found; MP3, WAV and FLAC can be played.` : "Audio playback is available.";
    }
  } catch (e) {
    c.status = "fail";
    c.summary = "The audio system could not be opened.";
    c.details.push(String(e));
    c.solution = "Check that a sound device is enabled and not used exclusively by another program, then run the checks again.";
  }
  c.elapsed_ms = Math.round(performance.now() - t0);
  return c;
}

const STATUS: Record<CheckStatus, { icon: typeof CheckCircle2; tone: "ok" | "warn" | "danger"; label: string; cls: string }> = {
  ok: { icon: CheckCircle2, tone: "ok", label: "Passed", cls: "text-ok" },
  warn: { icon: AlertTriangle, tone: "warn", label: "Warning", cls: "text-warn" },
  fail: { icon: XCircle, tone: "danger", label: "Failed", cls: "text-danger" },
};

export function entryReport(e: ErrorEntry): string {
  return [
    `VoiceGen ${e.app_version} error report`,
    `Title: ${e.title}`,
    `Code: ${e.code}`,
    `Category: ${e.category_label}`,
    `Source: ${e.source_label}${e.context ? ` (${e.context})` : ""}`,
    `First seen: ${e.created_at}${e.count > 1 ? `  ·  last seen: ${e.last_seen}  ·  ${e.count} times` : ""}`,
    `What happened: ${e.description}`,
    e.reason ? `Possible cause: ${e.reason}` : "",
    e.solution ? `Suggested solution: ${e.solution}` : "",
    e.technical ? `Technical details:\n${e.technical}` : "",
    `Platform: ${e.platform}`,
  ]
    .filter(Boolean)
    .join("\n");
}

function checksReport(checks: DiagnosticCheck[], version: string): string {
  return [
    `VoiceGen ${version} diagnostic checks (${new Date().toISOString()})`,
    ...checks.map(
      (c) =>
        `\n[${STATUS[c.status].label.toUpperCase()}] ${c.name}: ${c.summary}${c.details.length ? `\n  - ${c.details.join("\n  - ")}` : ""}${c.solution ? `\n  Solution: ${c.solution}` : ""}`,
    ),
  ].join("\n");
}

export default function Errors() {
  const { config, errorsChanged } = useApp();
  return (
    <div>
      <PageHeader
        title="Errors"
        description="Every problem VoiceGen ran into, with the likely cause and what to do, plus checks of the speech engine, voices, components, folders and audio. Nothing here contains the text you typed, passwords or tokens."
      />
      <div className="space-y-4">
        <ChecksCard version={config.version} onRan={errorsChanged} />
        <ErrorLog />
        <SystemCard />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- diagnostic checks
function ChecksCard({ version, onRan }: { version: string; onRan: () => void }) {
  const { config } = useApp();
  const [checks, setChecks] = useState<DiagnosticCheck[] | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<AppErrorInfo | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const run = async () => {
    setRunning(true);
    setErr(null);
    try {
      const [server, audio] = await Promise.all([api.runChecks(), checkAudioDevices()]);
      const all = [...server.checks.slice(0, -1), audio, ...server.checks.slice(-1)]; // engine test last
      setChecks(all);
      if (audio.status === "fail") {
        await api
          .reportError({
            code: "CHECK_AUDIO_FAILED",
            title: "Diagnostic check failed: Audio playback",
            category: "audio",
            description: audio.summary,
            reason: audio.details.join("; "),
            solution: audio.solution,
            context: "check:audio",
          })
          .catch(() => {});
      }
      const bad = all.find((c) => c.status !== "ok");
      setOpen(bad?.id ?? null);
      onRan();
    } catch (e) {
      setErr(toErrorInfo(e));
    } finally {
      setRunning(false);
    }
  };
  const counts = checks
    ? {
        ok: checks.filter((c) => c.status === "ok").length,
        warn: checks.filter((c) => c.status === "warn").length,
        fail: checks.filter((c) => c.status === "fail").length,
      }
    : null;
  return (
    <section className="panel p-5" aria-labelledby="checks-h">
      <SectionTitle
        id="checks-h"
        aside={
          <div className="flex gap-2">
            {checks && (
              <Button
                size="sm"
                variant="ghost"
                icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                onClick={async () => {
                  if (await copyToClipboard(checksReport(checks, version))) {
                    setCopied(true);
                    setTimeout(() => setCopied(false), 1800);
                  }
                }}
              >
                {copied ? "Copied" : "Copy results"}
              </Button>
            )}
            <Button size="sm" variant="primary" icon={<Stethoscope className="h-3.5 w-3.5" />} onClick={run} loading={running} disabled={config.web_mode}>
              {checks ? "Run again" : "Run checks"}
            </Button>
          </div>
        }
      >
        Diagnostic checks
      </SectionTitle>
      <p className="hint -mt-2 mb-3">
        Tests the operating system, required components, folder permissions, saved settings, voice models, memory and disk, audio playback and a real speech
        generation. Takes a few seconds and works offline.
      </p>
      {err && <ErrorCard error={err} compact version={version} />}
      {running && !checks && <ProgressBar value={0} label="Running checks" indeterminate />}
      {!checks && !running && !err && (
        <div className="flex items-center gap-3 rounded-lg bg-sunken p-4 text-[13px] text-muted">
          <ShieldCheck className="h-5 w-5 shrink-0 text-accent" aria-hidden />
          Run the checks when something does not work, before reporting a problem, or after installing.
        </div>
      )}
      {checks && counts && (
        <>
          <p className="mb-2 text-[13px]" role="status">
            <b>{counts.ok}</b> passed
            {counts.warn ? (
              <>
                , <b className="text-warn">{counts.warn}</b> warning{counts.warn > 1 ? "s" : ""}
              </>
            ) : null}
            {counts.fail ? (
              <>
                , <b className="text-danger">{counts.fail}</b> failed
              </>
            ) : null}
            .{counts.fail === 0 && counts.warn === 0 && " Everything looks right."}
          </p>
          <ul className="divide-y divide-line rounded-lg border border-line">
            {checks.map((c) => {
              const st = STATUS[c.status];
              const Icon = st.icon;
              const expanded = open === c.id;
              return (
                <li key={c.id} data-check={c.id} data-status={c.status}>
                  <button
                    type="button"
                    aria-expanded={expanded}
                    onClick={() => setOpen(expanded ? null : c.id)}
                    className="flex w-full items-start gap-3 px-3 py-2.5 text-left hover:bg-sunken"
                  >
                    <Icon className={cx("mt-0.5 h-[18px] w-[18px] shrink-0", st.cls)} aria-label={st.label} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[14px] font-semibold">{c.name}</span>
                      <span className="block text-[13px] text-muted">{c.summary}</span>
                    </span>
                    <span className="shrink-0 text-[12px] tabular-nums text-faint">
                      {c.elapsed_ms >= 1000 ? `${(c.elapsed_ms / 1000).toFixed(1)} s` : `${c.elapsed_ms} ms`}
                    </span>
                    <ChevronRight className={cx("mt-0.5 h-4 w-4 shrink-0 text-faint transition-transform", expanded && "rotate-90")} aria-hidden />
                  </button>
                  {expanded && (
                    <div className="px-3 pb-3 pl-10 text-[13px]">
                      {c.solution && (
                        <p className="mb-2">
                          <span className="font-semibold">What to do: </span>
                          {c.solution}
                        </p>
                      )}
                      {c.details.length > 0 && (
                        <ul className="space-y-0.5 text-muted">
                          {c.details.map((d, i) => (
                            <li key={i} className="break-words">
                              · {d}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}

// ---------------------------------------------------------------- error log
function ErrorLog() {
  const { config, errorsVersion, errorsChanged } = useApp();
  const { confirm, toast } = useFeedback();
  const [rows, setRows] = useState<ErrorEntry[] | null>(null);
  const [summary, setSummary] = useState<ErrorSummary | null>(null);
  const [err, setErr] = useState<AppErrorInfo | null>(null);
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [source, setSource] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  const load = useCallback(() => {
    setErr(null);
    Promise.all([api.errors({ q: q.trim(), category, source, limit: 500 }), api.errorSummary()])
      .then(([r, s]) => {
        setRows(r);
        setSummary(s);
      })
      .catch((e) => setErr(toErrorInfo(e)));
  }, [q, category, source]);
  useEffect(() => {
    const t = setTimeout(load, q ? 250 : 0);
    return () => clearTimeout(t);
  }, [load, q, errorsVersion]);
  useEffect(() => {
    localStorage.setItem("voicegen.errorsSeenAt", new Date().toISOString());
  }, [rows]);

  const copy = async (e: ErrorEntry) => {
    if (await copyToClipboard(entryReport(e))) {
      setCopied(e.id);
      setTimeout(() => setCopied(null), 1800);
    } else toast({ tone: "danger", title: "Copy failed" });
  };
  const remove = async (e: ErrorEntry) => {
    try {
      await api.deleteError(e.id);
      setRows((r) => r?.filter((x) => x.id !== e.id) ?? null);
      errorsChanged();
    } catch (x) {
      setErr(toErrorInfo(x));
    }
  };
  const clear = async () => {
    if (
      !(await confirm({
        title: "Clear the error log?",
        description: "All recorded errors are deleted. This does not change anything else.",
        confirmLabel: "Clear log",
        danger: true,
      }))
    )
      return;
    try {
      const r = await api.clearErrors();
      toast({ tone: "ok", title: `${r.deleted} error${r.deleted === 1 ? "" : "s"} cleared` });
      errorsChanged();
      load();
    } catch (x) {
      setErr(toErrorInfo(x));
    }
  };

  const categoryOptions = useMemo(
    () => [
      { value: "", label: "All categories" },
      ...Object.entries(summary?.by_category ?? {})
        .sort()
        .map(([k, n]) => ({ value: k, label: `${summary?.categories[k] ?? k} (${n})` })),
    ],
    [summary],
  );
  const sourceOptions = useMemo(
    () => [{ value: "", label: "All sources" }, ...Object.entries(summary?.sources ?? {}).map(([k, l]) => ({ value: k, label: l }))],
    [summary],
  );
  const filtered = Boolean(q || category || source);

  return (
    <section className="panel p-5" aria-labelledby="log-h">
      <SectionTitle
        id="log-h"
        aside={
          summary &&
          summary.total > 0 && (
            <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={clear} disabled={config.web_mode}>
              Clear log
            </Button>
          )
        }
      >
        Error log {summary && <span className="ml-1 text-[13px] font-normal text-muted">({summary.total})</span>}
      </SectionTitle>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-faint" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search errors" aria-label="Search errors" className="field h-9 pl-8" />
        </div>
        <Select id="err-cat" className="w-52" value={category} onChange={setCategory} options={categoryOptions} placeholder="All categories" />
        <Select id="err-src" className="w-44" value={source} onChange={setSource} options={sourceOptions} placeholder="All sources" />
        <IconButton label="Reload error log" icon={<RefreshCw className="h-4 w-4" />} onClick={load} />
      </div>
      {err && <ErrorCard error={err} compact />}
      {!rows ? (
        !err && <ProgressBar value={0} label="Loading errors" indeterminate />
      ) : rows.length === 0 ? (
        filtered ? (
          <EmptyState icon={<Search className="h-5 w-5" />} title="No matching errors">
            Change the search or filters.
          </EmptyState>
        ) : (
          <EmptyState icon={<CheckCircle2 className="h-5 w-5" />} title="No errors recorded">
            When something goes wrong it appears here with an explanation and a solution.
          </EmptyState>
        )
      ) : (
        <ul className="divide-y divide-line rounded-lg border border-line" aria-label="Recorded errors">
          {rows.map((e) => {
            const expanded = open === e.id;
            return (
              <li key={e.id} data-error-code={e.code}>
                <button
                  type="button"
                  aria-expanded={expanded}
                  onClick={() => setOpen(expanded ? null : e.id)}
                  className="flex w-full items-start gap-3 px-3 py-2.5 text-left hover:bg-sunken"
                >
                  <XCircle className="mt-0.5 h-[18px] w-[18px] shrink-0 text-danger" aria-hidden />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[14px] font-semibold">{e.title}</span>
                      <Badge tone="danger">{e.category_label}</Badge>
                      {e.count > 1 && <Badge title="How often this happened within 10 minutes">{e.count}×</Badge>}
                    </span>
                    <span className="block truncate text-[13px] text-muted">{e.description}</span>
                  </span>
                  <span className="shrink-0 text-right text-[12px] text-faint">
                    <time dateTime={e.last_seen}>{formatDate(e.last_seen)}</time>
                    <span className="block">{e.source_label}</span>
                  </span>
                  <ChevronRight className={cx("mt-0.5 h-4 w-4 shrink-0 text-faint transition-transform", expanded && "rotate-90")} aria-hidden />
                </button>
                {expanded && (
                  <div className="space-y-2 px-3 pb-3 pl-10 text-[13px]">
                    <p>{e.description}</p>
                    {e.reason && (
                      <p>
                        <span className="font-semibold">Possible cause: </span>
                        {e.reason}
                      </p>
                    )}
                    {e.solution && (
                      <p>
                        <span className="font-semibold">What to do: </span>
                        {e.solution}
                      </p>
                    )}
                    <dl className="grid gap-x-4 gap-y-1 rounded-lg bg-sunken p-3 text-[12px] sm:grid-cols-[120px_1fr]">
                      <dt className="text-muted">Code</dt>
                      <dd className="font-mono">{e.code}</dd>
                      <dt className="text-muted">Where</dt>
                      <dd>
                        {e.source_label}
                        {e.context ? ` · ${e.context}` : ""}
                      </dd>
                      <dt className="text-muted">First seen</dt>
                      <dd>
                        {formatDate(e.created_at)}
                        {e.count > 1 ? ` · ${e.count} times, last ${formatDate(e.last_seen)}` : ""}
                      </dd>
                      <dt className="text-muted">Version</dt>
                      <dd>
                        VoiceGen {e.app_version} · {e.platform}
                      </dd>
                      {e.technical && (
                        <>
                          <dt className="text-muted">Technical</dt>
                          <dd>
                            <pre className="scroll-area max-h-48 whitespace-pre-wrap break-words font-mono">{e.technical}</pre>
                          </dd>
                        </>
                      )}
                    </dl>
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" icon={copied === e.id ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} onClick={() => copy(e)}>
                        {copied === e.id ? "Copied" : "Copy error details"}
                      </Button>
                      <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={() => remove(e)} disabled={config.web_mode}>
                        Delete
                      </Button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

// ---------------------------------------------------------------- system information and recent log
function SystemCard() {
  const { config } = useApp();
  const { toast } = useFeedback();
  const [d, setD] = useState<Diagnostics | null>(null);
  const [logs, setLogs] = useState<string[] | null>(null);
  const [err, setErr] = useState<AppErrorInfo | null>(null);
  const [copied, setCopied] = useState(false);
  const load = () => {
    setErr(null);
    api
      .diagnostics()
      .then(setD)
      .catch((e) => setErr(toErrorInfo(e)));
  };
  useEffect(load, []);
  const loadLogs = () =>
    api
      .logs(300)
      .then((r) => setLogs(r.lines))
      .catch((e) => setErr(toErrorInfo(e)));
  const copy = async () => {
    if (!d) return;
    const text = `VoiceGen diagnostics\n${JSON.stringify(d, null, 2)}${logs ? `\n\nRecent log:\n${logs.join("\n")}` : ""}`;
    if (await copyToClipboard(text)) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } else toast({ tone: "danger", title: "Copy failed" });
  };
  const h = d?.hardware;
  return (
    <section className="panel p-5" aria-labelledby="sys-h">
      <SectionTitle
        id="sys-h"
        aside={
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={load}>
              Refresh
            </Button>
            <Button size="sm" icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} onClick={copy} disabled={!d}>
              {copied ? "Copied" : "Copy system information"}
            </Button>
          </div>
        }
      >
        System information
      </SectionTitle>
      <p className="hint -mt-2 mb-3">Include this when reporting a problem. “~” stands for your user folder; your user name is never shown.</p>
      {err && <ErrorCard error={err} compact version={config.version} />}
      {!d ? (
        !err && <ProgressBar value={0} label="Collecting" indeterminate />
      ) : (
        <>
          <dl className="grid gap-x-6 gap-y-2 text-[13px] sm:grid-cols-2">
            {[
              ["Version", `${d.app.name} ${d.app.version}${d.app.frozen ? " (installed app)" : " (source)"}`],
              ["System", `${d.platform.os} · ${d.platform.machine}`],
              ["Processor", `${h?.cpu} · ${h?.cpu_cores_physical} cores / ${h?.cpu_threads} threads`],
              ["Memory", `${h?.ram_available_gb} GB free of ${h?.ram_total_gb} GB`],
              ["Free disk", `${h?.disk_free_gb} GB`],
              ["GPU", h?.nvidia_gpus.length ? h.nvidia_gpus.map((g) => g.name).join(", ") : "None detected (not needed: voices run on the CPU)"],
              ["Runtime", `Python ${d.platform.python} · ONNX Runtime ${h?.onnxruntime}`],
              ["Voices", `${d.voices.installed} ready of ${d.voices.total} · ${d.voices.custom} custom · ${d.languages} languages`],
              ["History", `${d.history_entries} entries`],
              ["Loaded models", d.models_loaded.length ? d.models_loaded.join(", ") : "None yet"],
              ["Data folder", d.paths.data],
              ["Audio folder", d.paths.outputs],
              ["Log folder", d.paths.logs],
            ].map(([k, v]) => (
              <div key={k} className="flex gap-3 border-b border-line pb-2">
                <dt className="w-28 shrink-0 text-muted">{k}</dt>
                <dd className="min-w-0 break-words">{v}</dd>
              </div>
            ))}
          </dl>
          {h?.warnings.map((w) => (
            <div key={w} className="mt-2">
              <Notice>{w}</Notice>
            </div>
          ))}
          <div className="mt-4">
            {logs === null ? (
              <Button size="sm" onClick={loadLogs}>
                Show recent log
              </Button>
            ) : (
              <>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-[13px] font-semibold">Recent log</span>
                  <Button size="sm" variant="ghost" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={loadLogs}>
                    Reload
                  </Button>
                </div>
                <pre className="scroll-area max-h-72 whitespace-pre-wrap break-words rounded-lg bg-sunken p-3 text-[12px] leading-relaxed text-muted">
                  {logs.length ? logs.join("\n") : "The log is empty."}
                </pre>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}
