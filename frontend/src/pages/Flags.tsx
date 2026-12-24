import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Download, Globe2, Home as HomeIcon, Search, Trash2, X } from "lucide-react";
import { api, formatBytes, pollJob, toErrorInfo, type AppErrorInfo, type CatalogVoice, type LanguageEntry } from "../api";
import { useApp } from "../App";
import { Badge, Button, Dialog, EmptyState, ErrorCard, Flag, Notice, PageHeader, ProgressBar, Segmented, cx, useFeedback } from "../components/ui";

type Filter = "all" | "installed" | "available";
const LICENSE_TONE: Record<string, "ok" | "warn" | "danger" | "neutral"> = {
  permissive: "ok",
  "share-alike": "ok",
  copyleft: "warn",
  verify: "warn",
  "non-commercial": "danger",
};

export default function Flags() {
  const { config, voicesVersion } = useApp();
  const [languages, setLanguages] = useState<LanguageEntry[] | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [open, setOpen] = useState<LanguageEntry | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);

  const load = () =>
    api
      .languages()
      .then(setLanguages)
      .catch((e) => setError(toErrorInfo(e)));
  useEffect(() => {
    load();
  }, [voicesVersion]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (languages ?? []).filter((l) => {
      if (filter === "installed" && l.installed_voices === 0) return false;
      if (filter === "available" && l.installed_voices > 0) return false;
      if (!q) return true;
      const hay = [l.code, l.name, l.native, ...l.regions.flatMap((r) => [r.region, r.country, `${l.code}_${r.region}`, `${l.code}-${r.region}`])]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [languages, query, filter]);
  const installedCount = languages?.filter((l) => l.installed_voices > 0).length ?? 0;

  return (
    <div>
      <PageHeader
        title="Flags"
        description="Every language and country VoiceGen can speak. Search by language, country or code (te, en-GB, DE), then open one to see and download its voices."
      />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-faint" aria-hidden />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search languages, countries or codes"
            aria-label="Search languages"
            className="field h-10 pl-9 pr-9"
          />
          {query && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => setQuery("")}
              className="absolute right-2 top-2 rounded p-1 text-muted hover:text-ink"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <Segmented
          label="Show"
          value={filter}
          onChange={setFilter}
          options={[
            { value: "all", label: `All ${languages?.length ?? ""}` },
            { value: "installed", label: `Ready ${installedCount}` },
            { value: "available", label: "Downloadable" },
          ]}
        />
      </div>
      {error && (
        <div className="mb-4">
          <ErrorCard
            error={error}
            version={config.version}
            onRetry={() => {
              setError(null);
              load();
            }}
          />
        </div>
      )}
      {!languages ? (
        <ProgressBar value={0} label="Loading languages" indeterminate />
      ) : shown.length === 0 ? (
        <div className="panel">
          <EmptyState icon={<Globe2 className="h-5 w-5" />} title="No language matches">
            Try the English name (German), the native name (Deutsch) or a code such as de or de-DE.
          </EmptyState>
        </div>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-label="Languages">
          {shown.map((l) => (
            <li key={l.code}>
              <button
                type="button"
                onClick={() => setOpen(l)}
                aria-label={`${l.name}: ${l.installed_voices} voices ready, ${l.supported_voices} available`}
                className="panel flex h-full w-full items-start gap-3 p-4 text-left transition-colors hover:border-faint"
              >
                <div className="flex shrink-0 flex-col gap-1">
                  {l.regions.slice(0, 3).map((r) => (
                    <Flag key={r.region} region={r.region} className="h-[21px] w-7" />
                  ))}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline gap-2">
                    <span className="truncate text-[15px] font-semibold">{l.name}</span>
                    <span className="text-[12px] text-faint">{l.code}</span>
                  </div>
                  {l.native !== l.name && (
                    <div className={cx("truncate text-[13px] text-muted", ["te", "hi", "ml", "ta", "kn", "ne"].includes(l.code) && "indic")}>{l.native}</div>
                  )}
                  <div className="mt-1 truncate text-[12px] text-muted">{l.regions.map((r) => r.country).join(", ")}</div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {l.installed_voices > 0 ? (
                      <Badge tone="ok">
                        <Check className="h-3 w-3" />
                        {l.installed_voices} ready
                      </Badge>
                    ) : (
                      <Badge>Not installed</Badge>
                    )}
                    {l.supported_voices > 0 && (
                      <Badge>
                        {l.supported_voices} model{l.supported_voices === 1 ? "" : "s"}
                      </Badge>
                    )}
                  </div>
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
      <LanguageDialog language={open} onClose={() => setOpen(null)} onChanged={load} />
    </div>
  );
}

function LanguageDialog({ language, onClose, onChanged }: { language: LanguageEntry | null; onClose: () => void; onChanged: () => void }) {
  const { config, voicesChanged } = useApp();
  const { confirm, toast } = useFeedback();
  const navigate = useNavigate();
  const [voices, setVoices] = useState<CatalogVoice[] | null>(null);
  const [busy, setBusy] = useState<Record<string, { progress: number; message: string; job?: string }>>({});
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const stops = useRef<(() => void)[]>([]);

  const load = (code: string) =>
    api
      .catalog(code)
      .then(setVoices)
      .catch((e) => setError(toErrorInfo(e)));
  useEffect(() => {
    setVoices(null);
    setError(null);
    if (language) load(language.code);
  }, [language]);
  useEffect(() => () => stops.current.forEach((s) => s()), []);

  const install = async (v: CatalogVoice) => {
    setError(null);
    setBusy((b) => ({ ...b, [v.key]: { progress: 0, message: "Starting download" } }));
    try {
      const r = await api.installVoice(v.key);
      if (!r.job_id) {
        finish(v, true);
        return;
      }
      setBusy((b) => ({ ...b, [v.key]: { ...b[v.key], job: r.job_id! } }));
      stops.current.push(
        pollJob(
          r.job_id,
          (j) => {
            if (j.status === "running" || j.status === "queued")
              setBusy((b) => ({ ...b, [v.key]: { progress: j.progress, message: j.message, job: r.job_id! } }));
            else {
              if (j.status === "failed") setError(j.error_info ?? toErrorInfo(new Error(j.error ?? "Download failed")));
              finish(v, j.status === "done");
            }
          },
          500,
        ),
      );
    } catch (e) {
      setError(toErrorInfo(e));
      finish(v, false);
    }
  };
  const finish = (v: CatalogVoice, ok: boolean) => {
    setBusy((b) => {
      const n = { ...b };
      delete n[v.key];
      return n;
    });
    if (ok) {
      toast({ tone: "ok", title: `${v.name} installed`, description: "It is now in the voice list on Home." });
      voicesChanged();
      onChanged();
    }
    if (language) load(language.code);
  };
  const cancel = (v: CatalogVoice) => {
    const j = busy[v.key]?.job;
    if (j) api.cancelJob(j).catch(() => {});
  };
  const remove = async (v: CatalogVoice) => {
    if (
      !(await confirm({
        title: `Remove ${v.name}?`,
        description: `Frees ${formatBytes(v.size_bytes)}. Custom voices built on it stop working until you download it again.`,
        confirmLabel: "Remove",
        danger: true,
      }))
    )
      return;
    try {
      const r = await api.removeVoice(v.key);
      toast({
        tone: "ok",
        title: `${v.name} removed`,
        description: r.affected_custom_voices.length ? `Affected custom voices: ${r.affected_custom_voices.join(", ")}` : undefined,
      });
      voicesChanged();
      onChanged();
      if (language) load(language.code);
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };

  const supported = voices?.filter((v) => v.supported) ?? [];
  const unsupported = voices?.filter((v) => !v.supported) ?? [];
  return (
    <Dialog
      open={!!language}
      onClose={onClose}
      size="lg"
      title={language ? `${language.name} voices` : ""}
      description={
        language && (
          <span className="inline-flex flex-wrap items-center gap-2">
            {language.regions.map((r) => (
              <span key={r.region} className="inline-flex items-center gap-1.5">
                <Flag region={r.region} />
                {r.country}
              </span>
            ))}
          </span>
        )
      }
      footer={
        <>
          {language && language.installed_voices > 0 && (
            <Button
              icon={<HomeIcon className="h-4 w-4" />}
              onClick={() => {
                onClose();
                navigate(`/?lang=${language.code}`);
              }}
            >
              Use on Home
            </Button>
          )}
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        </>
      }
    >
      {error && (
        <div className="mb-3">
          <ErrorCard error={error} version={config.version} compact onDismiss={() => setError(null)} />
        </div>
      )}
      {config.web_mode && (
        <div className="mb-3">
          <Notice>Downloads are disabled in web mode.</Notice>
        </div>
      )}
      {!voices ? (
        <ProgressBar value={0} label="Loading voices" indeterminate />
      ) : (
        <>
          <p className="mb-3 text-[13px] text-muted">
            Voices are downloaded once from the Piper voice collection on Hugging Face, checked against a fixed checksum and then work offline. Check each
            voice's licence before using audio commercially.
          </p>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {supported.map((v) => {
              const b = busy[v.key];
              return (
                <li key={v.key} className="p-3.5">
                  <div className="flex flex-wrap items-start gap-3">
                    <Flag region={v.language.region} className="mt-0.5 h-[15px] w-5" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold capitalize">{v.name.replace(/_/g, " ")}</span>
                        <Badge>{v.quality}</Badge>
                        {v.num_speakers > 1 && <Badge tone="accent">{v.num_speakers} speakers</Badge>}
                        {v.bundled && <Badge tone="ok">Included</Badge>}
                      </div>
                      <div className="mt-1 text-[12px] text-muted">
                        {v.language.country_english} · {formatBytes(v.size_bytes)} · {v.key}
                      </div>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[12px]">
                        <Badge tone={LICENSE_TONE[v.license.class] ?? "neutral"}>{v.license.label}</Badge>
                        <span className="text-muted">{v.license.text}</span>
                      </div>
                    </div>
                    <div className="flex shrink-0 gap-2">
                      {b ? (
                        <Button size="sm" onClick={() => cancel(v)}>
                          Cancel
                        </Button>
                      ) : v.installed ? (
                        v.bundled ? (
                          <Badge tone="ok">
                            <Check className="h-3 w-3" />
                            Installed
                          </Badge>
                        ) : (
                          <>
                            <Badge tone="ok">
                              <Check className="h-3 w-3" />
                              Installed
                            </Badge>
                            <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={() => remove(v)} disabled={config.web_mode}>
                              Remove
                            </Button>
                          </>
                        )
                      ) : (
                        <Button size="sm" variant="primary" icon={<Download className="h-3.5 w-3.5" />} onClick={() => install(v)} disabled={config.web_mode}>
                          Download
                        </Button>
                      )}
                    </div>
                  </div>
                  {b && (
                    <div className="mt-3">
                      <ProgressBar value={b.progress} label={b.message} />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          {supported.length === 0 && (
            <EmptyState icon={<Globe2 className="h-5 w-5" />} title="No compatible voice yet">
              This language has no voice that VoiceGen 1.0.0 can run.
            </EmptyState>
          )}
          {unsupported.length > 0 && (
            <p className="mt-3 text-[12px] text-muted">
              {unsupported.length} more voice{unsupported.length === 1 ? " needs" : "s need"} a text processor that is not installed in this copy of VoiceGen (
              {[...new Set(unsupported.map((v) => v.phoneme_type))].join(", ")}). The installed desktop app includes all of them.
            </p>
          )}
        </>
      )}
    </Dialog>
  );
}
