import { useEffect, useState } from "react";
import { Copy, FolderOpen, RotateCcw } from "lucide-react";
import {
  api,
  copyToClipboard,
  desktop,
  formatBytes,
  toErrorInfo,
  type AppErrorInfo,
  type LanguageEntry,
  type ModelStatus,
  type UserSettings,
  type Voice,
} from "../api";
import { useApp } from "../App";
import { Badge, Button, ErrorCard, Flag, PageHeader, ProgressBar, Segmented, SectionTitle, Select, Slider, Switch, cx, useFeedback } from "../components/ui";
import { sortVoiceOptions, voiceOption } from "./Home";

function Card({ title, id, children, aside }: { title: string; id: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="panel p-5" aria-labelledby={id}>
      <SectionTitle id={id} aside={aside}>
        {title}
      </SectionTitle>
      {children}
    </section>
  );
}

export default function Settings() {
  const { config, settings, saveSettings } = useApp();
  const { confirm, toast } = useFeedback();
  const [draft, setDraft] = useState<UserSettings>(settings);
  const [languages, setLanguages] = useState<LanguageEntry[]>([]);
  const [voices, setVoices] = useState<Voice[]>([]);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => setDraft(settings), [settings]);
  useEffect(() => {
    api
      .languages()
      .then((l) => setLanguages(l.filter((x) => x.installed_voices > 0)))
      .catch((e) => setError(toErrorInfo(e)));
  }, []);
  useEffect(() => {
    api
      .voices({ language: draft.default_language })
      .then(setVoices)
      .catch((e) => setError(toErrorInfo(e)));
  }, [draft.default_language]);

  const dirty = JSON.stringify(draft) !== JSON.stringify(settings);
  const set = <K extends keyof UserSettings>(k: K, v: UserSettings[K]) => setDraft((d) => ({ ...d, [k]: v }));
  // appearance changes apply instantly
  const setNow = async <K extends keyof UserSettings>(k: K, v: UserSettings[K]) => {
    try {
      await saveSettings({ ...settings, [k]: v });
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const save = async () => {
    setSaving(true);
    try {
      await saveSettings(draft);
      toast({ tone: "ok", title: "Settings saved" });
    } catch (e) {
      setError(toErrorInfo(e));
    } finally {
      setSaving(false);
    }
  };
  const reset = async () => {
    if (
      !(await confirm({
        title: "Reset all settings?",
        description: "Defaults, appearance and behaviour go back to how VoiceGen was installed. Your voices and history are kept.",
        confirmLabel: "Reset settings",
        danger: true,
      }))
    )
      return;
    try {
      const s = await api.resetSettings();
      await saveSettings(s);
      toast({ tone: "ok", title: "Settings reset" });
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };

  const voiceOpts = sortVoiceOptions(voices.map((v) => voiceOption(v, draft.default_language)));
  return (
    <div>
      <PageHeader
        title="Settings"
        description="Defaults for Home, appearance, folders and installed models. Settings are saved on this computer and kept after restarting. Diagnostics and the error log are in Errors."
      />
      {error && (
        <div className="mb-4">
          <ErrorCard error={error} version={config.version} onDismiss={() => setError(null)} />
        </div>
      )}
      <div className="space-y-4">
        <Card title="Defaults for Home" id="defaults-h" aside={dirty && <Badge tone="accent">Unsaved</Badge>}>
          <div className="grid gap-5 md:grid-cols-2">
            <Select
              label="Language"
              id="d-lang"
              value={draft.default_language}
              searchable
              onChange={(v) => set("default_language", v)}
              options={languages.map((l) => ({
                value: l.code,
                label: l.name,
                description: l.native,
                icon: <Flag region={l.regions[0]?.region} />,
                keywords: l.code,
              }))}
            />
            <Select
              label="Voice"
              id="d-voice"
              value={voices.some((v) => v.id === draft.default_voice_id) ? draft.default_voice_id : ""}
              searchable
              onChange={(v) => set("default_voice_id", v)}
              options={voiceOpts}
              placeholder="First available voice"
            />
            <Slider
              id="d-speed"
              label="Speed"
              value={draft.speed}
              min={0.5}
              max={2}
              step={0.05}
              onChange={(v) => set("speed", v)}
              format={(v) => `${v.toFixed(2)}×`}
              defaultValue={1}
            />
            <Slider
              id="d-pitch"
              label="Pitch"
              value={draft.pitch}
              min={-8}
              max={8}
              step={0.5}
              onChange={(v) => set("pitch", v)}
              format={(v) => `${v > 0 ? "+" : ""}${v} st`}
              defaultValue={0}
            />
            <Slider
              id="d-volume"
              label="Volume"
              value={draft.volume}
              min={0}
              max={2}
              step={0.05}
              onChange={(v) => set("volume", v)}
              format={(v) => `${Math.round(v * 100)}%`}
              defaultValue={1}
            />
            <Slider
              id="d-pause"
              label="Pause between sentences"
              value={draft.pause_ms}
              min={0}
              max={2000}
              step={50}
              onChange={(v) => set("pause_ms", v)}
              format={(v) => `${v} ms`}
              defaultValue={350}
            />
            <Select
              label="Quality"
              id="d-quality"
              value={draft.quality}
              onChange={(v) => set("quality", v)}
              options={Object.entries(config.quality).map(([k, d]) => ({ value: k, label: k[0].toUpperCase() + k.slice(1), description: d }))}
            />
            <fieldset>
              <legend className="label">Output formats</legend>
              <div className="flex gap-2">
                {config.formats.map((f) => {
                  const on = draft.formats.includes(f);
                  return (
                    <button
                      key={f}
                      type="button"
                      role="checkbox"
                      aria-checked={on}
                      onClick={() => set("formats", on ? draft.formats.filter((x) => x !== f) : [...draft.formats, f])}
                      className={cx(
                        "h-9 flex-1 rounded-lg border text-[13px] font-semibold",
                        on ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink",
                      )}
                    >
                      {f.toUpperCase()}
                    </button>
                  );
                })}
              </div>
              {draft.formats.length === 0 && <p className="mt-1 text-[12px] text-danger">Choose at least one format.</p>}
            </fieldset>
          </div>
          <div className="mt-5 flex flex-wrap gap-2 border-t border-line pt-4">
            <Button variant="primary" onClick={save} loading={saving} disabled={!dirty || draft.formats.length === 0 || config.web_mode}>
              Save defaults
            </Button>
            {dirty && (
              <Button variant="ghost" onClick={() => setDraft(settings)}>
                Discard changes
              </Button>
            )}
          </div>
        </Card>

        <Card title="Appearance and behaviour" id="look-h">
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-[14px] font-semibold">Theme</p>
                <p className="hint">System follows the light or dark setting of Windows or Ubuntu.</p>
              </div>
              <Segmented
                label="Theme"
                value={settings.theme}
                onChange={(v) => setNow("theme", v)}
                options={[
                  { value: "system", label: "System" },
                  { value: "light", label: "Light" },
                  { value: "dark", label: "Dark" },
                ]}
              />
            </div>
            <Switch
              label="Reduce motion"
              description="Turns off interface animations."
              checked={settings.reduce_motion}
              onChange={(v) => setNow("reduce_motion", v)}
            />
            <Switch
              label="Play audio when it is ready"
              description="Starts playback as soon as generation finishes."
              checked={settings.autoplay}
              onChange={(v) => setNow("autoplay", v)}
            />
            <Switch
              label="Delete audio files with history"
              description="When off, deleting history keeps the files in the output folder."
              checked={settings.delete_files_with_history}
              onChange={(v) => setNow("delete_files_with_history", v)}
            />
          </div>
        </Card>

        <Folders />
        <Models />

        <Card title="Reset" id="reset-h">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-[13px] text-muted">Restore the original settings. Custom voices, downloaded voices and history are not touched.</p>
            <Button variant="danger" icon={<RotateCcw className="h-4 w-4" />} onClick={reset} disabled={config.web_mode}>
              Reset settings
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
}

function Folders() {
  const bridge = desktop();
  const { toast } = useFeedback();
  const [paths, setPaths] = useState<Record<string, string>>({});
  useEffect(() => {
    api
      .diagnostics()
      .then((d) => setPaths(d.paths))
      .catch(() => {});
  }, []);
  const open = async (which: "outputs" | "logs" | "data") => {
    try {
      await bridge!.openFolder(which);
    } catch (e) {
      toast({ tone: "danger", title: "Could not open the folder", description: String(e) });
    }
  };
  const rows: { key: "outputs" | "data" | "logs"; label: string; path?: string }[] = [
    { key: "outputs", label: "Generated audio", path: paths.outputs },
    { key: "data", label: "Voices, history and settings", path: paths.data },
    { key: "logs", label: "Log files", path: paths.logs },
  ];
  return (
    <Card title="Folders" id="folders-h">
      <ul className="divide-y divide-line">
        {rows.map((r) => (
          <li key={r.key} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
            <div className="min-w-0">
              <p className="text-[14px] font-semibold">{r.label}</p>
              <p className="truncate text-[12px] text-muted" title={r.path}>
                {r.path ?? "…"}
              </p>
            </div>
            {bridge ? (
              <Button size="sm" icon={<FolderOpen className="h-3.5 w-3.5" />} onClick={() => open(r.key)}>
                Open folder
              </Button>
            ) : (
              <Button
                size="sm"
                icon={<Copy className="h-3.5 w-3.5" />}
                onClick={async () => {
                  if (r.path && (await copyToClipboard(r.path))) toast({ tone: "ok", title: "Path copied" });
                }}
              >
                Copy path
              </Button>
            )}
          </li>
        ))}
      </ul>
      <p className="hint mt-2">“~” stands for your user folder; diagnostics never show your user name.</p>
    </Card>
  );
}

function Models() {
  const [models, setModels] = useState<ModelStatus[] | null>(null);
  const [err, setErr] = useState<AppErrorInfo | null>(null);
  useEffect(() => {
    api
      .models()
      .then(setModels)
      .catch((e) => setErr(toErrorInfo(e)));
  }, []);
  return (
    <Card title="Speech models" id="models-h">
      <p className="hint -mt-2 mb-3">Engines and model files known to VoiceGen. Downloaded Piper voices are managed in Flags.</p>
      {err ? (
        <ErrorCard error={err} compact />
      ) : !models ? (
        <ProgressBar value={0} label="Loading" indeterminate />
      ) : (
        <div className="scroll-area overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-[13px]">
            <thead className="text-[12px] text-muted">
              <tr className="border-b border-line">
                <th className="py-2 pr-3 font-semibold">Model</th>
                <th className="pr-3 font-semibold">Status</th>
                <th className="pr-3 font-semibold">Size</th>
                <th className="font-semibold">Licence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {models.map((m) => (
                <tr key={m.id} className="align-top">
                  <td className="py-2.5 pr-3">
                    <p className="font-semibold">{m.name}</p>
                    <p className="text-[12px] text-muted">
                      {m.engine} · {m.languages.join(", ")}
                    </p>
                    {!m.installed && m.notes && <p className="mt-1 max-w-md text-[12px] text-muted">{m.notes}</p>}
                  </td>
                  <td className="py-2.5 pr-3">
                    <div className="flex flex-wrap gap-1">
                      {m.installed ? <Badge tone="ok">Installed</Badge> : <Badge>Not installed</Badge>}
                      {m.bundled && <Badge tone="accent">Included</Badge>}
                      {m.loaded && <Badge tone="accent">In memory</Badge>}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 tabular-nums">{m.size_bytes ? formatBytes(m.size_bytes) : "–"}</td>
                  <td className="py-2.5">
                    <p>{m.weights_license}</p>
                    {m.commercial === false && <Badge tone="danger">Non-commercial</Badge>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
