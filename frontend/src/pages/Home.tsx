import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Download, FileAudio, History as HistoryIcon, Mic2, RotateCcw, Search, Sparkles, Trash2, Undo2, Wand2, X } from "lucide-react";
import {
  api,
  formatDate,
  formatDuration,
  pollJob,
  toErrorInfo,
  type AppErrorInfo,
  type HistoryItem,
  type Job,
  type LanguageEntry,
  type TTSResultData,
  type Voice,
} from "../api";
import { useApp } from "../App";
import BatchPanel from "../components/Batch";
import Waveform from "../components/Waveform";
import {
  Badge,
  Button,
  EmptyState,
  ErrorCard,
  Flag,
  IconButton,
  Notice,
  PageHeader,
  ProgressBar,
  SectionTitle,
  Segmented,
  Select,
  Slider,
  cx,
  useFeedback,
  type Option,
} from "../components/ui";

const KIND_GROUP: Record<string, string> = {
  custom: "My voices",
  builtin: "Built-in voices",
  downloaded: "Downloaded voices",
  optional: "Optional voices",
  "reference-conditioned": "Voices from recordings",
};
const GROUP_ORDER = ["My voices", "Built-in voices", "Downloaded voices", "Optional voices", "Voices from recordings"];
const INDIC = new Set(["te", "hi", "ta", "kn", "ml", "mr", "ne", "gu", "bn", "si"]);

const regionNames = typeof Intl !== "undefined" && "DisplayNames" in Intl ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
const regionName = (r: string) => {
  try {
    return regionNames?.of(r) ?? r;
  } catch {
    return r;
  }
};

export function voiceOption(v: Voice, language?: string): Option {
  const parts: string[] = [];
  if (v.gender === "male" || v.gender === "female") parts.push(v.gender === "male" ? "Male" : "Female");
  if (v.kind === "custom") parts.push(v.base_missing ? "base voice missing" : v.source.replace("Custom voice based on ", "based on "));
  else if (language === "en" && v.languages.includes("te")) parts.push("Telugu accent");
  else if (v.region) parts.push(v.region === "GB" ? "British" : v.region === "US" ? "American" : regionName(v.region));
  if (!v.installed) parts.push("not installed – download it in Flags");
  if (v.non_commercial) parts.push("non-commercial");
  return {
    value: v.id,
    label: v.name,
    description: parts.join(" · "),
    group: KIND_GROUP[v.kind] ?? "Other voices",
    disabled: !v.installed || v.base_missing,
    keywords: `${v.gender} ${v.model} ${v.speaker ?? ""}`,
    icon: <Flag region={v.region} />,
  };
}

export function sortVoiceOptions(opts: Option[]): Option[] {
  return [...opts].sort((a, b) => GROUP_ORDER.indexOf(a.group ?? "") - GROUP_ORDER.indexOf(b.group ?? ""));
}

const FORMATS = ["mp3", "wav", "flac"] as const;

export default function Home() {
  const { config, settings, voicesVersion } = useApp();
  const { confirm, toast } = useFeedback();
  const [params, setParams] = useSearchParams();
  const [languages, setLanguages] = useState<LanguageEntry[]>([]);
  const [language, setLanguage] = useState(params.get("lang") ?? settings.default_language);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [voiceId, setVoiceId] = useState(params.get("voice") ?? settings.default_voice_id);
  const [text, setText] = useState(config.samples[params.get("lang") ?? settings.default_language] ?? "");
  const [speed, setSpeed] = useState(settings.speed);
  const [pitch, setPitch] = useState(settings.pitch);
  const [volume, setVolume] = useState(settings.volume);
  const [pauseMs, setPauseMs] = useState(settings.pause_ms);
  const [quality, setQuality] = useState(settings.quality);
  const [formats, setFormats] = useState<string[]>(settings.formats);
  const [mode, setMode] = useState<"text" | "batch">("text");
  const [job, setJob] = useState<Job<TTSResultData> | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [historyQuery, setHistoryQuery] = useState("");
  const [historyLoading, setHistoryLoading] = useState(true);
  const stopPoll = useRef<() => void>(() => {});
  const textRef = useRef<HTMLTextAreaElement>(null);

  // query params are one-shot (from Flags / Voice Studio "Use in Home")
  useEffect(() => {
    if (params.size) setParams({}, { replace: true });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => stopPoll.current(), []);

  useEffect(() => {
    api
      .languages()
      .then((ls) => setLanguages(ls.filter((l) => l.installed_voices > 0)))
      .catch((e) => setError(toErrorInfo(e)));
  }, [voicesVersion]);

  useEffect(() => {
    api
      .voices({ language })
      .then((vs) => {
        setVoices(vs);
        setVoiceId((cur) => {
          const ok = (id: string) => vs.some((v) => v.id === id && v.installed && !v.base_missing);
          if (ok(cur)) return cur;
          if (ok(settings.default_voice_id)) return settings.default_voice_id;
          return vs.find((v) => v.installed && !v.base_missing)?.id ?? "";
        });
      })
      .catch((e) => setError(toErrorInfo(e)));
  }, [language, voicesVersion, settings.default_voice_id]);

  const voice = useMemo(() => voices.find((v) => v.id === voiceId), [voices, voiceId]);

  // a custom voice brings its own saved settings
  useEffect(() => {
    const p = voice?.custom?.params;
    if (p) {
      setSpeed(p.speed);
      setPitch(p.pitch);
      setVolume(p.volume);
      setPauseMs(p.pause_ms);
    } else {
      setSpeed(settings.speed);
      setPitch(settings.pitch);
      setVolume(settings.volume);
      setPauseMs(settings.pause_ms);
    }
  }, [voice?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadHistory = useCallback(
    (q = historyQuery) => {
      api
        .history(200, q)
        .then((h) => {
          setHistory(h);
          setHistoryLoading(false);
        })
        .catch((e) => {
          setError(toErrorInfo(e));
          setHistoryLoading(false);
        });
    },
    [historyQuery],
  );
  useEffect(() => {
    const t = setTimeout(() => loadHistory(historyQuery), historyQuery ? 250 : 0);
    return () => clearTimeout(t);
  }, [historyQuery]); // eslint-disable-line react-hooks/exhaustive-deps

  const running = job?.status === "queued" || job?.status === "running";
  const result = job?.status === "done" ? job.result : null;
  const maxChars = config.max_text_chars;
  const isSample = Object.values(config.samples).includes(text);

  const changeLanguage = (l: string) => {
    setLanguage(l);
    if (!text.trim() || isSample) setText(config.samples[l] ?? "");
  };

  const generate = async () => {
    setError(null);
    setWarnings([]);
    if (!voice)
      return setError({
        code: "NO_VOICE",
        title: "Choose a voice",
        category: "voice",
        category_label: "Voice",
        description: "No voice is selected for this language.",
        reason: "",
        solution: "Pick a voice in the Voice list, or download one in the Flags section.",
        technical: "",
      });
    if (!text.trim())
      return setError({
        code: "TEXT_EMPTY",
        title: "There is no text to speak",
        category: "input",
        category_label: "Input",
        description: "The text box is empty.",
        reason: "",
        solution: "Type or paste some text, then press Generate.",
        technical: "",
      });
    if (formats.length === 0)
      return setError({
        code: "NO_FORMAT",
        title: "Choose an audio format",
        category: "export",
        category_label: "File export",
        description: "At least one output format must be selected.",
        reason: "",
        solution: "Tick MP3, WAV or FLAC under Output.",
        technical: "",
      });
    setJob({ id: "", kind: "tts", status: "queued", progress: 0, message: "Starting…", result: null, error: null, error_info: null, log_tail: [] });
    try {
      const r = await api.tts({ text, voice_id: voice.id, language, speed, pitch, volume, pause_ms: pauseMs, quality, formats });
      setWarnings(r.warnings);
      loadHistory();
      stopPoll.current = pollJob<TTSResultData>(r.job_id, (j) => {
        setJob(j);
        if (j.status === "failed") setError(j.error_info ?? toErrorInfo(new Error(j.error ?? "Generation failed")));
        if (j.status !== "queued" && j.status !== "running") loadHistory();
      });
    } catch (e) {
      setJob(null);
      setError(toErrorInfo(e));
    }
  };

  const cancel = async () => {
    if (job?.id) await api.cancelJob(job.id).catch(() => {});
  };

  const removeEntry = async (h: HistoryItem) => {
    if (
      !(await confirm({
        title: "Delete this entry?",
        description: settings.delete_files_with_history
          ? "The entry and its audio files are deleted."
          : "The entry is removed; audio files stay in the output folder.",
        confirmLabel: "Delete",
        danger: true,
      }))
    )
      return;
    try {
      await api.deleteHistory(h.id, settings.delete_files_with_history);
      if (result?.history_id === h.id) setJob(null);
      toast({ tone: "ok", title: "Entry deleted" });
      loadHistory();
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const clearAll = async () => {
    if (
      !(await confirm({
        title: "Delete all history?",
        description: `${history.length} entr${history.length === 1 ? "y" : "ies"}${settings.delete_files_with_history ? " and their audio files" : ""} will be deleted. This cannot be undone.`,
        confirmLabel: "Delete all",
        danger: true,
      }))
    )
      return;
    try {
      const r = await api.clearHistory(settings.delete_files_with_history);
      setJob(null);
      toast({ tone: "ok", title: `Deleted ${r.deleted} entries` });
      loadHistory();
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const reuse = (h: HistoryItem) => {
    setLanguage(h.language);
    setVoiceId(h.voice_id);
    setText(h.text);
    textRef.current?.focus();
    document.getElementById("main")?.scrollTo({ top: 0 });
  };

  const langOptions: Option[] = languages.map((l) => ({
    value: l.code,
    label: l.name,
    description: `${l.native !== l.name ? `${l.native} · ` : ""}${l.installed_voices} voice${l.installed_voices === 1 ? "" : "s"}`,
    icon: <Flag region={l.regions[0]?.region} />,
    keywords: l.code,
  }));
  const voiceOptions = sortVoiceOptions(voices.map((v) => voiceOption(v, language)));
  const customVoice = voice?.kind === "custom";
  const resetAdjust = () => {
    const p = voice?.custom?.params;
    setSpeed(p?.speed ?? 1);
    setPitch(p?.pitch ?? 0);
    setVolume(p?.volume ?? 1);
    setPauseMs(p?.pause_ms ?? 350);
  };

  return (
    <div>
      <PageHeader
        title="Home"
        description="Type or paste text – or upload a zip of scripts – pick a language and voice, then generate speech. Everything runs on this computer."
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0 space-y-4">
          <section className="panel p-4" aria-label="Text to speech">
            <div className="grid gap-3 sm:grid-cols-[200px_minmax(0,1fr)_auto] sm:items-end">
              <Select label="Language" id="language" value={language} options={langOptions} onChange={changeLanguage} searchable />
              <Select
                label="Voice"
                id="voice"
                value={voiceId}
                options={voiceOptions}
                onChange={setVoiceId}
                searchable
                placeholder="No voice for this language"
                emptyText="No voice matches. Create one in Voice Studio or download one in Flags."
              />
              <PreviewButton voice={voice} />
            </div>
            <div className="mt-4">
              <Segmented
                label="Input"
                value={mode}
                onChange={(m) => {
                  setMode(m);
                  setError(null);
                }}
                options={[
                  { value: "text", label: "Text" },
                  { value: "batch", label: "Zip of scripts" },
                ]}
              />
            </div>
            {voice?.license_warning && (
              <div className="mt-3">
                <Notice tone="warn">{voice.license_warning}</Notice>
              </div>
            )}

            {mode === "batch" ? (
              <BatchPanel
                params={
                  voice ? { voice_id: voice.id, language, speed, pitch, volume, pause_ms: pauseMs, quality, formats: formats.length ? formats : ["mp3"] } : null
                }
                disabled={running}
                onError={setError}
                onChanged={() => loadHistory()}
              />
            ) : (
              <>
                <div className="mt-4">
                  <label htmlFor="text" className="sr-only">
                    Text
                  </label>
                  <textarea
                    id="text"
                    ref={textRef}
                    value={text}
                    maxLength={maxChars}
                    lang={language}
                    spellCheck={!INDIC.has(language)}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Type or paste the text you want to hear…"
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !running) {
                        e.preventDefault();
                        generate();
                      }
                    }}
                    className={cx("field scroll-area min-h-[220px] resize-y px-4 py-3 text-[15px] leading-relaxed", INDIC.has(language) && "indic")}
                  />
                  <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[12px] text-muted">
                    <span>Numbers, dates, times and currency amounts are read as words. Blank lines make paragraph pauses.</span>
                    <span className="flex items-center gap-1">
                      {!isSample && config.samples[language] && (
                        <Button size="sm" variant="ghost" icon={<Sparkles className="h-3.5 w-3.5" />} onClick={() => setText(config.samples[language])}>
                          Sample
                        </Button>
                      )}
                      {text && (
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={<X className="h-3.5 w-3.5" />}
                          onClick={() => {
                            setText("");
                            textRef.current?.focus();
                          }}
                        >
                          Clear
                        </Button>
                      )}
                      <span className={cx("tabular-nums", text.length > maxChars * 0.95 && "text-warn")}>
                        {text.length.toLocaleString()} / {maxChars.toLocaleString()}
                      </span>
                    </span>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                  <Button variant="primary" size="lg" icon={<Wand2 className="h-4 w-4" />} onClick={generate} disabled={running || !voice} loading={running}>
                    {running ? "Generating" : "Generate speech"}
                  </Button>
                  {running && <Button onClick={cancel}>Cancel</Button>}
                  <span className="text-[12px] text-faint">Ctrl + Enter</span>
                  {running && job && (
                    <div className="min-w-[200px] flex-1">
                      <ProgressBar value={job.progress} label={job.message} />
                    </div>
                  )}
                </div>
              </>
            )}
          </section>

          {error && (
            <ErrorCard
              error={error}
              version={config.version}
              onDismiss={() => setError(null)}
              onRetry={error.recoverable === false || mode === "batch" ? undefined : generate}
            />
          )}
          {warnings.map((w) => (
            <Notice key={w} tone="warn">
              {w}
            </Notice>
          ))}
          {job?.status === "cancelled" && <Notice tone="info">Generation cancelled. Nothing was saved.</Notice>}

          {result && mode === "text" && (
            <section className="panel animate-rise p-4" aria-labelledby="result-h">
              <SectionTitle id="result-h" aside={<Badge tone="ok">Ready</Badge>}>
                Your audio
              </SectionTitle>
              <Waveform
                key={result.history_id}
                src={result.files.mp3 ?? result.files.wav ?? result.files.flac}
                autoPlay={settings.autoplay}
                onError={(m) =>
                  setError({
                    code: "PLAYBACK_FAILED",
                    title: "Playback failed",
                    category: "audio",
                    category_label: "Audio",
                    description: m,
                    reason: "",
                    solution: "Download the file and open it in another player, or generate it again.",
                    technical: "",
                  })
                }
              />
              <div className="mt-4 flex flex-wrap items-center gap-2">
                {Object.entries(result.files).map(([fmt, url]) => (
                  <a
                    key={fmt}
                    href={`${url}?download=true`}
                    download
                    className="inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-4 text-[14px] font-semibold hover:bg-sunken"
                  >
                    <Download className="h-4 w-4" aria-hidden />
                    Download {fmt.toUpperCase()}
                  </a>
                ))}
              </div>
              <p className="mt-3 text-[12px] text-muted">
                {formatDuration(result.duration_s)} of audio from {result.sentences} sentence{result.sentences === 1 ? "" : "s"}, made in{" "}
                {result.elapsed_s.toFixed(1)} s.
                {result.stats.clipped_samples === 0 ? " No clipping." : ""}
              </p>
              {result.warnings
                .filter((w) => !warnings.includes(w))
                .map((w) => (
                  <div key={w} className="mt-2">
                    <Notice tone="warn">{w}</Notice>
                  </div>
                ))}
              <details className="mt-3 text-[13px]">
                <summary className="cursor-pointer font-semibold text-muted hover:text-ink">Show the text as it was read</summary>
                <p className={cx("mt-2 rounded-lg bg-sunken p-3", INDIC.has(language) && "indic")}>{result.normalized_text}</p>
              </details>
            </section>
          )}
        </div>

        <aside className="panel h-fit space-y-5 p-4 lg:sticky lg:top-0" aria-labelledby="adjust-h">
          <SectionTitle id="adjust-h" aside={<IconButton label="Reset adjustments" icon={<Undo2 className="h-4 w-4" />} onClick={resetAdjust} />}>
            Adjustments
          </SectionTitle>
          {customVoice && (
            <p className="hint -mt-3">
              Starts from the saved settings of “{voice?.name}”. Changes here apply to this generation only; edit the voice in{" "}
              <Link className="text-accent underline" to="/studio">
                Voice Studio
              </Link>{" "}
              to keep them.
            </p>
          )}
          <Slider
            id="speed"
            label="Speed"
            value={speed}
            min={0.5}
            max={2}
            step={0.05}
            onChange={setSpeed}
            format={(v) => `${v.toFixed(2)}×`}
            defaultValue={voice?.custom?.params.speed ?? 1}
          />
          <Slider
            id="pitch"
            label="Pitch"
            value={pitch}
            min={-8}
            max={8}
            step={0.5}
            onChange={setPitch}
            format={(v) => `${v > 0 ? "+" : ""}${v} st`}
            defaultValue={voice?.custom?.params.pitch ?? 0}
          />
          <Slider
            id="volume"
            label="Volume"
            value={volume}
            min={0}
            max={2}
            step={0.05}
            onChange={setVolume}
            format={(v) => `${Math.round(v * 100)}%`}
            defaultValue={voice?.custom?.params.volume ?? 1}
          />
          <Slider
            id="pause"
            label="Pause between sentences"
            value={pauseMs}
            min={0}
            max={2000}
            step={50}
            onChange={setPauseMs}
            format={(v) => `${v} ms`}
            defaultValue={voice?.custom?.params.pause_ms ?? 350}
          />
          <Select
            label="Quality"
            id="quality"
            value={quality}
            onChange={setQuality}
            options={Object.entries(config.quality).map(([k, d]) => ({ value: k, label: k[0].toUpperCase() + k.slice(1), description: d }))}
          />
          <fieldset>
            <legend className="label">Output</legend>
            <div className="flex gap-2">
              {FORMATS.map((f) => {
                const on = formats.includes(f);
                return (
                  <button
                    key={f}
                    type="button"
                    role="checkbox"
                    aria-checked={on}
                    onClick={() => setFormats((c) => (on ? c.filter((x) => x !== f) : [...c, f]))}
                    className={cx(
                      "h-8 flex-1 rounded-lg border text-[13px] font-semibold transition-colors",
                      on ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink",
                    )}
                  >
                    {f.toUpperCase()}
                  </button>
                );
              })}
            </div>
          </fieldset>
          <p className="hint">
            More controls – tone, expressiveness, voice depth, blending and pronunciation – are in{" "}
            <Link to="/studio" className="text-accent underline">
              Voice Studio
            </Link>
            .
          </p>
        </aside>
      </div>

      <section className="mt-10" aria-labelledby="history-h">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
          <h2 id="history-h" className="text-[18px] font-semibold">
            History
          </h2>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-faint" aria-hidden />
              <input
                value={historyQuery}
                onChange={(e) => setHistoryQuery(e.target.value)}
                placeholder="Search text or voice"
                aria-label="Search history"
                className="field h-9 w-56 pl-8"
              />
            </div>
            {history.length > 0 && !historyQuery && (
              <Button size="md" variant="ghost" icon={<Trash2 className="h-4 w-4" />} onClick={clearAll}>
                Delete all
              </Button>
            )}
          </div>
        </div>
        <div className="panel">
          {historyLoading ? (
            <div className="p-6">
              <ProgressBar value={0} label="Loading history" indeterminate />
            </div>
          ) : history.length === 0 ? (
            historyQuery ? (
              <EmptyState icon={<Search className="h-5 w-5" />} title="No matches">
                Nothing in your history contains “{historyQuery}”.
              </EmptyState>
            ) : (
              <EmptyState icon={<HistoryIcon className="h-5 w-5" />} title="No generations yet">
                Everything you generate is listed here with its voice, language and date, ready to play, download or reuse.
              </EmptyState>
            )
          ) : (
            <ul className="divide-y divide-line">
              {history.map((h) => (
                <HistoryRow key={h.id} item={h} languages={languages} onDelete={() => removeEntry(h)} onReuse={() => reuse(h)} />
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}

function PreviewButton({ voice }: { voice?: Voice }) {
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const audio = useRef<HTMLAudioElement | null>(null);
  const { toast } = useFeedback();
  useEffect(() => () => audio.current?.pause(), []);
  useEffect(() => {
    audio.current?.pause();
    audio.current = null;
    setPlaying(false);
  }, [voice?.id]);
  const play = () => {
    if (!voice) return;
    if (playing) {
      audio.current?.pause();
      return;
    }
    setLoading(true);
    const a = new Audio(api.previewUrl(voice.id, voice.custom?.updated_at ?? ""));
    audio.current = a;
    a.onplaying = () => {
      setLoading(false);
      setPlaying(true);
    };
    a.onpause = a.onended = () => setPlaying(false);
    a.onerror = () => {
      setLoading(false);
      setPlaying(false);
      toast({ tone: "danger", title: "Preview failed", description: "The voice sample could not be generated. Try Generate speech to see the full error." });
    };
    a.play().catch(() => {});
  };
  return (
    <Button onClick={play} disabled={!voice || !voice.installed} loading={loading} icon={<Mic2 className="h-4 w-4" />} className="h-9">
      {playing ? "Stop" : "Hear voice"}
    </Button>
  );
}

function HistoryRow({ item: h, languages, onDelete, onReuse }: { item: HistoryItem; languages: LanguageEntry[]; onDelete: () => void; onReuse: () => void }) {
  const lang = languages.find((l) => l.code === h.language);
  const url = h.files ? (h.files.mp3 ?? h.files.wav ?? h.files.flac) : null;
  const [missing, setMissing] = useState(false);
  return (
    <li className="grid gap-3 px-4 py-3.5 md:grid-cols-[minmax(0,1fr)_minmax(0,320px)]">
      <div className="min-w-0">
        <p className={cx("line-clamp-2 text-[14px]", INDIC.has(h.language) && "indic")} title={h.text}>
          {h.text}
        </p>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-muted">
          <span className="inline-flex items-center gap-1.5">
            <Flag region={lang?.regions[0]?.region} className="h-3 w-4" />
            {lang?.name ?? h.language}
          </span>
          <span>{h.voice_name}</span>
          <time dateTime={h.created_at}>{formatDate(h.created_at)}</time>
          {h.duration_s != null && <span>{formatDuration(h.duration_s)}</span>}
          {h.status === "failed" && (
            <Badge tone="danger" title={h.error ?? undefined}>
              Failed
            </Badge>
          )}
          {h.status === "cancelled" && <Badge>Cancelled</Badge>}
          {(h.status === "running" || h.status === "queued") && <Badge tone="accent">In progress</Badge>}
        </div>
      </div>
      <div className="flex min-w-0 items-center gap-1">
        <div className="min-w-0 flex-1">
          {url && !missing ? (
            <Waveform
              src={url}
              compact
              knownDuration={h.duration_s ?? undefined}
              label={`History entry from ${formatDate(h.created_at)}`}
              onError={() => setMissing(true)}
            />
          ) : url && missing ? (
            <span className="text-[12px] text-muted">Audio file no longer exists.</span>
          ) : null}
        </div>
        {h.files &&
          !missing &&
          Object.entries(h.files).map(([fmt, u]) => (
            <a
              key={fmt}
              href={`${u}?download=true`}
              download
              title={`Download ${fmt.toUpperCase()}`}
              aria-label={`Download ${fmt.toUpperCase()} of this history entry`}
              className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg px-2 text-[12px] font-semibold text-muted hover:bg-sunken hover:text-ink"
            >
              <FileAudio className="h-3.5 w-3.5" aria-hidden />
              {fmt.toUpperCase()}
            </a>
          ))}
        <IconButton label="Use this text again" icon={<RotateCcw className="h-4 w-4" />} onClick={onReuse} />
        <IconButton label="Delete entry" icon={<Trash2 className="h-4 w-4" />} onClick={onDelete} className="hover:text-danger" />
      </div>
    </li>
  );
}
