import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Copy, Dices, Home as HomeIcon, Pencil, Plus, Save, SlidersHorizontal, Trash2, Undo2, Wand2, X } from "lucide-react";
import {
  api,
  pollJob,
  toErrorInfo,
  type AppErrorInfo,
  type BaseVoices,
  type CustomRecord,
  type Job,
  type LexiconEntry,
  type MixEntry,
  type Pronunciation,
  type Voice,
  type VoiceParams,
} from "../api";
import { useApp } from "../App";
import Waveform from "../components/Waveform";
import {
  Badge,
  Button,
  Dialog,
  EmptyState,
  ErrorCard,
  Flag,
  IconButton,
  Notice,
  PageHeader,
  ProgressBar,
  Segmented,
  SectionTitle,
  Select,
  Slider,
  Switch,
  cx,
  useFeedback,
  type Option,
} from "../components/ui";
import { sortVoiceOptions, voiceOption } from "./Home";
import Recordings from "./Recordings";

const DEFAULT_PARAMS: VoiceParams = {
  speed: 1,
  pitch: 0,
  timbre: 0,
  volume: 1,
  bass_db: 0,
  treble_db: 0,
  noise_scale: null,
  noise_w: null,
  pause_ms: 350,
  paragraph_pause_ms: 800,
  comma_pause_ms: 0,
  seed: null,
};
const DEFAULT_PRON: Pronunciation = { lexicon: [], number_mode: "words", spell_acronyms: false };

// Presets only move the sliders below; nothing hidden happens.
const STYLES: Record<string, { label: string; description: string; params: Partial<VoiceParams> }> = {
  neutral: {
    label: "Neutral",
    description: "The model's natural delivery.",
    params: { speed: 1, noise_scale: null, noise_w: null, pause_ms: 350, paragraph_pause_ms: 800, comma_pause_ms: 0, bass_db: 0, treble_db: 0 },
  },
  calm: {
    label: "Calm",
    description: "Slower, steadier intonation, softer top end, longer pauses.",
    params: { speed: 0.9, noise_scale: 0.4, noise_w: 0.5, pause_ms: 550, paragraph_pause_ms: 1100, comma_pause_ms: 120, bass_db: 1.5, treble_db: -2 },
  },
  lively: {
    label: "Lively",
    description: "Quicker, more varied intonation and rhythm, brighter.",
    params: { speed: 1.08, noise_scale: 0.85, noise_w: 1.0, pause_ms: 250, paragraph_pause_ms: 600, comma_pause_ms: 0, bass_db: 0, treble_db: 2.5 },
  },
  narration: {
    label: "Narration",
    description: "Measured pace with clear pauses for long reading.",
    params: { speed: 0.95, noise_scale: 0.6, noise_w: 0.7, pause_ms: 450, paragraph_pause_ms: 1200, comma_pause_ms: 150, bass_db: 1, treble_db: 0 },
  },
  announcer: {
    label: "Announcer",
    description: "Fuller low end and crisp highs, even rhythm.",
    params: { speed: 1, noise_scale: 0.7, noise_w: 0.6, pause_ms: 400, paragraph_pause_ms: 900, comma_pause_ms: 80, bass_db: 3.5, treble_db: 2 },
  },
};

interface Draft {
  id: string | null;
  name: string;
  description: string;
  gender: "male" | "female" | "neutral";
  base_voice_id: string;
  language: string;
  style: string;
  speaker_mix: MixEntry[];
  params: VoiceParams;
  pronunciation: Pronunciation;
  preview_text: string;
}

const fromRecord = (r: CustomRecord): Draft => ({
  id: r.id,
  name: r.name,
  description: r.description ?? "",
  gender: r.gender,
  base_voice_id: r.base_voice_id,
  language: r.language ?? "",
  style: r.style ?? "neutral",
  speaker_mix: r.speaker_mix ?? [],
  params: { ...DEFAULT_PARAMS, ...r.params },
  pronunciation: { ...DEFAULT_PRON, ...r.pronunciation },
  preview_text: r.preview_text ?? "",
});
const payload = (d: Draft) => ({
  name: d.name.trim(),
  description: d.description,
  gender: d.gender,
  base_voice_id: d.base_voice_id,
  language: d.language || null,
  style: d.style,
  speaker_mix: d.speaker_mix,
  params: d.params,
  preview_text: d.preview_text,
  pronunciation: { ...d.pronunciation, lexicon: d.pronunciation.lexicon.filter((x) => x.word.trim() && x.say.trim()) },
});

export default function VoiceStudio() {
  const { config, settings, voicesChanged } = useApp();
  const { confirm, toast } = useFeedback();
  const navigate = useNavigate();
  const [mine, setMine] = useState<Voice[]>([]);
  const [base, setBase] = useState<BaseVoices | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saved, setSaved] = useState<string>("");
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<"voices" | "recordings">("voices");
  const [renaming, setRenaming] = useState<Voice | null>(null);

  const load = useCallback(async () => {
    try {
      const [m, b] = await Promise.all([api.customVoices(), api.baseVoices()]);
      setMine(m);
      setBase(b);
      return m;
    } catch (e) {
      setError(toErrorInfo(e));
      return [];
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const dirty = draft !== null && JSON.stringify(payload(draft)) !== saved;
  const guard = async () =>
    !dirty ||
    confirm({ title: "Discard unsaved changes?", description: `Your changes to “${draft?.name}” have not been saved.`, confirmLabel: "Discard", danger: true });

  const open = async (v: Voice) => {
    if (draft?.id === v.id || !(await guard()) || !v.custom) return;
    const d = fromRecord(v.custom);
    setDraft(d);
    setSaved(JSON.stringify(payload(d)));
    setError(null);
  };
  const create = async () => {
    if (!(await guard()) || !base) return;
    const first = base.voices.find((v) => v.id === settings.default_voice_id) ?? base.voices[0];
    if (!first) return;
    const lang = first.languages.includes(settings.default_language) ? settings.default_language : first.languages[0];
    const d: Draft = {
      id: null,
      name: `My voice ${mine.length + 1}`,
      description: "",
      gender: first.gender === "male" || first.gender === "female" ? first.gender : "neutral",
      base_voice_id: first.id,
      language: lang,
      style: "neutral",
      speaker_mix: [],
      params: { ...DEFAULT_PARAMS },
      pronunciation: { ...DEFAULT_PRON, lexicon: [] },
      preview_text: config.samples[lang] ?? "",
    };
    setDraft(d);
    setSaved("");
    setError(null);
  };

  const save = async (asNew = false) => {
    if (!draft) return;
    if (!draft.name.trim()) {
      setError({
        code: "NAME_REQUIRED",
        title: "Name the voice",
        category: "input",
        category_label: "Input",
        description: "A custom voice needs a name.",
        reason: "",
        solution: "Type a name at the top of the editor.",
        technical: "",
      });
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const body = payload(asNew ? { ...draft, name: draft.id ? `${draft.name} (copy)`.slice(0, 60) : draft.name } : draft);
      const v = draft.id && !asNew ? await api.updateVoice(draft.id, body) : await api.createVoice(body);
      const d = fromRecord(v.custom!);
      setDraft(d);
      setSaved(JSON.stringify(payload(d)));
      await load();
      voicesChanged();
      toast({ tone: "ok", title: draft.id && !asNew ? "Voice saved" : "Voice created", description: `“${v.name}” is available on Home.` });
    } catch (e) {
      setError(toErrorInfo(e));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (v: Voice) => {
    if (
      !(await confirm({
        title: `Delete “${v.name}”?`,
        description: "The voice settings are deleted. Audio you already generated stays in your history.",
        confirmLabel: "Delete voice",
        danger: true,
      }))
    )
      return;
    try {
      await api.deleteVoice(v.id);
      if (draft?.id === v.id) {
        setDraft(null);
        setSaved("");
      }
      await load();
      voicesChanged();
      toast({ tone: "ok", title: "Voice deleted" });
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const duplicate = async (v: Voice) => {
    try {
      const c = await api.duplicateVoice(v.id);
      await load();
      voicesChanged();
      toast({ tone: "ok", title: "Voice duplicated", description: `Created “${c.name}”.` });
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const rename = async (v: Voice, name: string) => {
    try {
      const r = await api.renameVoice(v.id, name);
      if (draft?.id === v.id) {
        setDraft((d) => d && { ...d, name: r.name });
        setSaved((s) => {
          try {
            return JSON.stringify({ ...JSON.parse(s), name: r.name });
          } catch {
            return s;
          }
        });
      }
      await load();
      voicesChanged();
      setRenaming(null);
      toast({ tone: "ok", title: "Voice renamed" });
    } catch (e) {
      setError(toErrorInfo(e));
      setRenaming(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Voice Studio"
        description="Create your own voices from the installed voice models: blend speakers, shape pitch, depth, tone, pace, expression, pauses and pronunciation, then use them on Home."
        actions={
          !config.desktop && (
            <Segmented
              label="Studio section"
              value={tab}
              onChange={async (t) => {
                if (await guard()) setTab(t);
              }}
              options={[
                { value: "voices", label: "My voices" },
                { value: "recordings", label: "From recordings" },
              ]}
            />
          )
        }
      />
      {error && (
        <div className="mb-4">
          <ErrorCard error={error} version={config.version} onDismiss={() => setError(null)} />
        </div>
      )}
      {/* The desktop app has no recordings engine, so it shows no tab that could only say so. */}
      {tab === "recordings" && !config.desktop ? (
        <Recordings />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
          <aside className="panel h-fit p-3 lg:sticky lg:top-0" aria-labelledby="mine-h">
            <div className="mb-2 flex items-center justify-between px-1">
              <h2 id="mine-h" className="text-[14px] font-semibold">
                My voices
              </h2>
              <Badge>{mine.length}</Badge>
            </div>
            <Button variant="primary" className="w-full" icon={<Plus className="h-4 w-4" />} onClick={create} disabled={!base || config.web_mode}>
              New voice
            </Button>
            {mine.length === 0 ? (
              <p className="px-1 pt-4 text-[13px] text-muted">No custom voices yet. Press New voice to start from any built-in or downloaded voice.</p>
            ) : (
              <ul className="mt-3 space-y-1">
                {mine.map((v) => (
                  <li key={v.id}>
                    <button
                      type="button"
                      onClick={() => open(v)}
                      aria-current={draft?.id === v.id}
                      className={cx("w-full rounded-lg px-3 py-2 text-left transition-colors", draft?.id === v.id ? "bg-accent-soft" : "hover:bg-sunken")}
                    >
                      <span className="flex items-center gap-2">
                        <Flag region={v.region} className="h-3 w-4" />
                        <span className={cx("truncate text-[14px] font-semibold", draft?.id === v.id && "text-accent")}>{v.name}</span>
                      </span>
                      <span className="mt-0.5 block truncate text-[12px] text-muted">
                        {v.base_missing ? "Base voice missing" : v.source.replace("Custom voice based on ", "")}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </aside>

          <div className="min-w-0">
            {!draft ? (
              <div className="panel">
                <EmptyState
                  icon={<SlidersHorizontal className="h-5 w-5" />}
                  title="Pick a voice to edit, or create a new one"
                  action={
                    <Button variant="primary" icon={<Plus className="h-4 w-4" />} onClick={create} disabled={!base || config.web_mode}>
                      New voice
                    </Button>
                  }
                >
                  Custom voices start from a real voice model and change how it speaks. They are saved on this computer and appear in the voice list on Home.
                </EmptyState>
                <HowItWorks />
              </div>
            ) : (
              base && (
                <Editor
                  key={draft.id ?? "new"}
                  draft={draft}
                  setDraft={setDraft}
                  base={base}
                  dirty={dirty}
                  saving={saving}
                  onSave={() => save(false)}
                  onSaveAsNew={() => save(true)}
                  onRevert={() => {
                    if (draft.id) {
                      const v = mine.find((m) => m.id === draft.id);
                      if (v?.custom) setDraft(fromRecord(v.custom));
                    } else setDraft(null);
                  }}
                  onUse={() => draft.id && navigate(`/?voice=${draft.id}&lang=${draft.language}`)}
                  onRename={() => {
                    const v = mine.find((m) => m.id === draft.id);
                    if (v) setRenaming(v);
                  }}
                  onDuplicate={() => {
                    const v = mine.find((m) => m.id === draft.id);
                    if (v) duplicate(v);
                  }}
                  onDelete={() => {
                    const v = mine.find((m) => m.id === draft.id);
                    if (v) remove(v);
                  }}
                />
              )
            )}
          </div>
        </div>
      )}
      <RenameDialog voice={renaming} onClose={() => setRenaming(null)} onSave={rename} />
    </div>
  );
}

function RenameDialog({ voice, onClose, onSave }: { voice: Voice | null; onClose: () => void; onSave: (v: Voice, name: string) => void }) {
  const [name, setName] = useState("");
  useEffect(() => {
    if (voice) setName(voice.name);
  }, [voice]);
  return (
    <Dialog
      open={!!voice}
      onClose={onClose}
      title="Rename voice"
      size="sm"
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!name.trim()} onClick={() => voice && onSave(voice, name.trim())}>
            Rename
          </Button>
        </>
      }
    >
      <label htmlFor="rename" className="label">
        Name
      </label>
      <input
        id="rename"
        className="field"
        value={name}
        maxLength={60}
        onChange={(e) => setName(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && voice && name.trim()) onSave(voice, name.trim());
        }}
      />
    </Dialog>
  );
}

function HowItWorks() {
  return (
    <div className="border-t border-line px-6 py-5 text-[13px] text-muted">
      <p className="mb-2 font-semibold text-ink">What each control really does</p>
      <ul className="grid gap-x-6 gap-y-1.5 sm:grid-cols-2">
        <li>
          <b className="text-ink">Speaker blend</b> mixes the learned speaker identities of a multi-speaker model, giving a new in-between voice.
        </li>
        <li>
          <b className="text-ink">Speed, expressiveness, rhythm</b> are inputs of the neural model itself.
        </li>
        <li>
          <b className="text-ink">Pitch</b> shifts the melody while keeping the vocal character.
        </li>
        <li>
          <b className="text-ink">Voice depth</b> moves pitch and resonance together, like a larger or smaller speaker.
        </li>
        <li>
          <b className="text-ink">Tone</b> is a two-band equaliser (warmth and brightness).
        </li>
        <li>
          <b className="text-ink">Pronunciation</b> rewrites words before they are spoken.
        </li>
      </ul>
      <p className="mt-3">This is voice design, not voice cloning: VoiceGen does not copy a real person's voice from recordings in this version.</p>
    </div>
  );
}

// ------------------------------------------------------------------ editor
function Editor({
  draft,
  setDraft,
  base,
  dirty,
  saving,
  onSave,
  onSaveAsNew,
  onRevert,
  onUse,
  onRename,
  onDuplicate,
  onDelete,
}: {
  draft: Draft;
  setDraft: React.Dispatch<React.SetStateAction<Draft | null>>;
  base: BaseVoices;
  dirty: boolean;
  saving: boolean;
  onSave: () => void;
  onSaveAsNew: () => void;
  onRevert: () => void;
  onUse: () => void;
  onRename: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
}) {
  const { config } = useApp();
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => d && { ...d, [k]: v });
  const setP = <K extends keyof VoiceParams>(k: K, v: VoiceParams[K]) =>
    setDraft(
      (d) =>
        d && {
          ...d,
          style: STYLES[d.style] && k !== "seed" && k !== "pitch" && k !== "timbre" && k !== "volume" ? "custom" : d.style,
          params: { ...d.params, [k]: v },
        },
    );
  const setPron = <K extends keyof Pronunciation>(k: K, v: Pronunciation[K]) => setDraft((d) => d && { ...d, pronunciation: { ...d.pronunciation, [k]: v } });

  const baseVoice = base.voices.find((v) => v.id === draft.base_voice_id);
  const model = base.models.find((m) => m.key === baseVoice?.model);
  const defaults = baseVoice ? base.model_defaults[baseVoice.model] : undefined;
  const langs = baseVoice?.languages ?? [];
  const p = draft.params;

  const baseOptions = sortVoiceOptions(base.voices.map((v) => voiceOption(v)));
  const changeBase = (id: string) => {
    const v = base.voices.find((x) => x.id === id);
    setDraft((d) => {
      if (!d || !v) return d;
      const language = v.languages.includes(d.language) ? d.language : v.languages[0];
      const sameModel = base.voices.find((x) => x.id === d.base_voice_id)?.model === v.model;
      return {
        ...d,
        base_voice_id: id,
        language,
        speaker_mix: sameModel ? d.speaker_mix : [],
        gender: v.gender === "male" || v.gender === "female" ? v.gender : d.gender,
        preview_text: Object.values(config.samples).includes(d.preview_text) || !d.preview_text ? (config.samples[language] ?? d.preview_text) : d.preview_text,
      };
    });
  };
  const applyStyle = (s: string) => setDraft((d) => d && { ...d, style: s, params: { ...d.params, ...(STYLES[s]?.params ?? {}) } });

  return (
    <div className="space-y-4">
      <div className="panel flex flex-wrap items-center gap-3 p-4">
        <div className="min-w-0 flex-1">
          <label htmlFor="voice-name" className="sr-only">
            Voice name
          </label>
          <input
            id="voice-name"
            value={draft.name}
            maxLength={60}
            onChange={(e) => set("name", e.target.value)}
            className="w-full rounded-md bg-transparent px-1 font-[family-name:var(--font-display)] text-[20px] font-semibold outline-none hover:bg-sunken focus:bg-sunken"
          />
          <p className="px-1 text-[12px] text-muted">{draft.id ? (dirty ? "Unsaved changes" : "All changes saved") : "New voice – not saved yet"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {dirty && (
            <Button variant="ghost" icon={<Undo2 className="h-4 w-4" />} onClick={onRevert}>
              {draft.id ? "Revert" : "Discard"}
            </Button>
          )}
          {draft.id && (
            <Button icon={<Copy className="h-4 w-4" />} onClick={dirty ? onSaveAsNew : onDuplicate} disabled={config.web_mode}>
              {dirty ? "Save as new" : "Duplicate"}
            </Button>
          )}
          <Button variant="primary" icon={<Save className="h-4 w-4" />} onClick={onSave} loading={saving} disabled={(!dirty && !!draft.id) || config.web_mode}>
            {draft.id ? "Save changes" : "Create voice"}
          </Button>
        </div>
        {draft.id && (
          <div className="flex w-full flex-wrap gap-1 border-t border-line pt-3">
            <Button
              size="sm"
              variant="ghost"
              icon={<HomeIcon className="h-3.5 w-3.5" />}
              onClick={onUse}
              disabled={dirty}
              title={dirty ? "Save first" : undefined}
            >
              Use on Home
            </Button>
            <Button size="sm" variant="ghost" icon={<Pencil className="h-3.5 w-3.5" />} onClick={onRename}>
              Rename
            </Button>
            <Button size="sm" variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={onDelete} className="hover:text-danger">
              Delete
            </Button>
          </div>
        )}
      </div>

      <PreviewPanel draft={draft} langs={langs} setText={(t) => set("preview_text", t)} setLanguage={(l) => set("language", l)} />

      <Section title="Base voice" description="Every custom voice starts from a real voice model installed on this computer.">
        <div className="grid gap-4 sm:grid-cols-2">
          <Select label="Start from" id="base-voice" value={draft.base_voice_id} options={baseOptions} onChange={changeBase} searchable />
          <div>
            <span className="label" id="gender-l">
              Voice label
            </span>
            <Segmented
              label="Voice label"
              value={draft.gender}
              onChange={(g) => set("gender", g)}
              options={[
                { value: "female", label: "Female" },
                { value: "male", label: "Male" },
                { value: "neutral", label: "Neutral" },
              ]}
            />
            <p className="hint mt-1">Used to filter voices on Home.</p>
          </div>
          <div className="sm:col-span-2">
            <label htmlFor="desc" className="label">
              Description <span className="font-normal text-faint">(optional)</span>
            </label>
            <input
              id="desc"
              className="field"
              value={draft.description}
              maxLength={300}
              onChange={(e) => set("description", e.target.value)}
              placeholder="For example: warm narrator for audiobooks"
            />
          </div>
        </div>
        {baseVoice?.license_warning && (
          <div className="mt-3">
            <Notice>{baseVoice.license_warning}</Notice>
          </div>
        )}
      </Section>

      {model && <BlendSection model={model} baseSpeaker={baseVoice?.speaker ?? null} mix={draft.speaker_mix} onChange={(m) => set("speaker_mix", m)} />}

      <Section title="Speaking style" description="A starting point. Presets only move the sliders below.">
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Speaking style">
          {Object.entries(STYLES).map(([k, s]) => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={draft.style === k}
              onClick={() => applyStyle(k)}
              title={s.description}
              className={cx(
                "rounded-lg border px-3 py-1.5 text-[13px] font-semibold transition-colors",
                draft.style === k ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink",
              )}
            >
              {s.label}
            </button>
          ))}
          {draft.style === "custom" && <Badge tone="accent">Custom</Badge>}
        </div>
        <p className="hint mt-2">{STYLES[draft.style]?.description ?? "Your own combination of the settings below."}</p>
      </Section>

      <div className="grid gap-4 xl:grid-cols-2">
        <Section title="Voice">
          <div className="space-y-4">
            <Slider
              id="s-speed"
              label="Speed"
              value={p.speed}
              min={0.5}
              max={2}
              step={0.05}
              onChange={(v) => setP("speed", v)}
              format={(v) => `${v.toFixed(2)}×`}
              defaultValue={1}
              hint="Calibrated per model; the exact length can differ by a few percent."
            />
            <Slider
              id="s-pitch"
              label="Pitch"
              value={p.pitch}
              min={-8}
              max={8}
              step={0.5}
              onChange={(v) => setP("pitch", v)}
              format={(v) => `${v > 0 ? "+" : ""}${v} semitones`}
              defaultValue={0}
              hint="Melody only; the vocal character stays. Large shifts sound processed."
            />
            <Slider
              id="s-depth"
              label="Voice depth"
              value={p.timbre}
              min={-4}
              max={4}
              step={0.25}
              onChange={(v) => setP("timbre", v)}
              format={(v) => (v === 0 ? "Natural" : v < 0 ? `Deeper ${Math.abs(v)}` : `Lighter ${v}`)}
              defaultValue={0}
              hint="Moves pitch and resonance together, like a larger or smaller speaker."
            />
            <Slider
              id="s-volume"
              label="Volume"
              value={p.volume}
              min={0}
              max={2}
              step={0.05}
              onChange={(v) => setP("volume", v)}
              format={(v) => `${Math.round(v * 100)}%`}
              defaultValue={1}
              hint="Applied after loudness levelling; a limiter prevents clipping."
            />
          </div>
        </Section>
        <Section title="Tone">
          <div className="space-y-4">
            <Slider
              id="s-bass"
              label="Warmth (bass)"
              value={p.bass_db}
              min={-12}
              max={12}
              step={0.5}
              onChange={(v) => setP("bass_db", v)}
              format={(v) => `${v > 0 ? "+" : ""}${v} dB`}
              defaultValue={0}
              hint="Low shelf at 250 Hz: body and fullness."
            />
            <Slider
              id="s-treble"
              label="Brightness (treble)"
              value={p.treble_db}
              min={-12}
              max={12}
              step={0.5}
              onChange={(v) => setP("treble_db", v)}
              format={(v) => `${v > 0 ? "+" : ""}${v} dB`}
              defaultValue={0}
              hint="High shelf at 3.5 kHz: crispness and clarity."
            />
          </div>
        </Section>
        <Section title="Expression">
          <div className="space-y-4">
            <ModelSlider
              id="s-expr"
              label="Expressiveness"
              value={p.noise_scale}
              model={defaults?.noise_scale}
              max={1.5}
              onChange={(v) => setP("noise_scale", v)}
              hint="How much the intonation varies. Low is flat and steady, high is animated."
            />
            <ModelSlider
              id="s-rhythm"
              label="Rhythm variation"
              value={p.noise_w}
              model={defaults?.noise_w}
              max={1.5}
              onChange={(v) => setP("noise_w", v)}
              hint="How much syllable lengths vary. Low is even and mechanical, high is loose."
            />
            <div>
              <div className="mb-1 flex items-center justify-between">
                <label htmlFor="seed" className="text-[13px] font-semibold">
                  Variation
                </label>
                <span className="text-[12px] text-muted">{p.seed == null ? "Voice default" : `Take ${p.seed}`}</span>
              </div>
              <div className="flex gap-2">
                <input
                  id="seed"
                  type="number"
                  min={0}
                  max={2000000000}
                  className="field h-8"
                  value={p.seed ?? ""}
                  placeholder="Voice default"
                  onChange={(e) => setP("seed", e.target.value === "" ? null : Math.max(0, Math.min(2e9, Math.round(Number(e.target.value)))))}
                />
                <Button size="sm" icon={<Dices className="h-3.5 w-3.5" />} onClick={() => setP("seed", Math.floor(Math.random() * 1e6))}>
                  New take
                </Button>
                {p.seed != null && <IconButton label="Use voice default" icon={<X className="h-4 w-4" />} onClick={() => setP("seed", null)} />}
              </div>
              <p className="hint mt-1">Each number is a repeatable take of the same voice: same text, same number, same audio.</p>
            </div>
          </div>
        </Section>
        <Section title="Pauses">
          <div className="space-y-4">
            <Slider
              id="s-pause"
              label="Between sentences"
              value={p.pause_ms}
              min={0}
              max={3000}
              step={50}
              onChange={(v) => setP("pause_ms", v)}
              format={(v) => `${v} ms`}
              defaultValue={350}
            />
            <Slider
              id="s-para"
              label="Between paragraphs"
              value={p.paragraph_pause_ms}
              min={0}
              max={5000}
              step={50}
              onChange={(v) => setP("paragraph_pause_ms", v)}
              format={(v) => `${v} ms`}
              defaultValue={800}
            />
            <Slider
              id="s-comma"
              label="Extra pause at commas"
              value={p.comma_pause_ms}
              min={0}
              max={1500}
              step={25}
              onChange={(v) => setP("comma_pause_ms", v)}
              format={(v) => (v ? `+${v} ms` : "Natural")}
              defaultValue={0}
              hint="Speaks each clause separately with this much extra silence. Clause endings may sound slightly more final."
            />
          </div>
        </Section>
      </div>

      <Section title="Pronunciation" description="Applied before the text is spoken, every time this voice is used.">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <span className="label">Read numbers</span>
            <Segmented
              label="Read numbers"
              value={draft.pronunciation.number_mode}
              onChange={(v) => setPron("number_mode", v)}
              options={[
                { value: "words", label: "As words (2024 → two thousand…)" },
                { value: "digits", label: "Digit by digit" },
              ]}
            />
          </div>
          <Switch
            label="Spell out abbreviations"
            description="Reads NASA as N A S A. Applies to words of 2–6 capital letters."
            checked={draft.pronunciation.spell_acronyms}
            onChange={(v) => setPron("spell_acronyms", v)}
          />
        </div>
        <Lexicon entries={draft.pronunciation.lexicon} onChange={(l) => setPron("lexicon", l)} />
      </Section>
    </div>
  );
}

function Section({ title, description, children }: { title: string; description?: string; children: React.ReactNode }) {
  return (
    <section className="panel p-4">
      <SectionTitle>{title}</SectionTitle>
      {description && <p className="hint -mt-2 mb-3">{description}</p>}
      {children}
    </section>
  );
}

function ModelSlider({
  id,
  label,
  value,
  model,
  max,
  onChange,
  hint,
}: {
  id: string;
  label: string;
  value: number | null;
  model?: number;
  max: number;
  onChange: (v: number | null) => void;
  hint: string;
}) {
  const shown = value ?? model ?? 0.667;
  return (
    <div>
      <Slider
        id={id}
        label={label}
        value={shown}
        min={0}
        max={max}
        step={0.05}
        onChange={onChange}
        format={(v) => (value == null ? `Model default (${v.toFixed(2)})` : v.toFixed(2))}
        hint={hint}
      />
      {value != null && (
        <button type="button" className="mt-0.5 text-[12px] font-semibold text-accent hover:underline" onClick={() => onChange(null)}>
          Use model default
        </button>
      )}
    </div>
  );
}

function BlendSection({
  model,
  baseSpeaker,
  mix,
  onChange,
}: {
  model: BaseVoices["models"][number];
  baseSpeaker: string | null;
  mix: MixEntry[];
  onChange: (m: MixEntry[]) => void;
}) {
  const describe = (s: string) => {
    const hz = model.pitch_hz[s];
    return hz ? `${hz < 165 ? "lower" : "higher"} voice, median pitch ${Math.round(hz)} Hz` : "";
  };
  const options: Option[] = useMemo(
    () => model.speakers.map((s) => ({ value: s, label: `Speaker ${s}`, description: describe(s), keywords: describe(s) })),
    [model],
  ); // eslint-disable-line react-hooks/exhaustive-deps
  const active = mix.length > 0;
  const enable = () =>
    onChange([
      { speaker: baseSpeaker ?? model.speakers[0], weight: 0.5 },
      { speaker: model.speakers.find((s) => s !== (baseSpeaker ?? model.speakers[0]))!, weight: 0.5 },
    ]);
  const total = mix.reduce((a, m) => a + m.weight, 0) || 1;
  return (
    <Section
      title="Speaker blend"
      description={`“${model.name}” contains ${model.speakers.length} speakers. Mix up to four of them to create a voice that does not exist in the model.`}
    >
      {!active ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-[13px] text-muted">Currently the base voice's own speaker is used.</p>
          <Button icon={<Wand2 className="h-4 w-4" />} onClick={enable}>
            Blend speakers
          </Button>
        </div>
      ) : (
        <div className="space-y-3">
          {mix.map((m, i) => (
            <div key={i} className="grid items-end gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
              <Select
                label={i === 0 ? "Speaker" : undefined}
                id={`mix-${i}`}
                value={m.speaker}
                options={options}
                searchable
                onChange={(s) => onChange(mix.map((x, j) => (j === i ? { ...x, speaker: s } : x)))}
              />
              <Slider
                id={`mixw-${i}`}
                label={`Share ${Math.round((m.weight / total) * 100)}%`}
                value={m.weight}
                min={0}
                max={1}
                step={0.05}
                onChange={(w) => onChange(mix.map((x, j) => (j === i ? { ...x, weight: w } : x)))}
                format={(v) => v.toFixed(2)}
              />
              <IconButton
                label={`Remove speaker ${m.speaker}`}
                icon={<X className="h-4 w-4" />}
                disabled={mix.length <= 2}
                onClick={() => onChange(mix.filter((_, j) => j !== i))}
              />
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            {mix.length < 4 && (
              <Button
                size="sm"
                icon={<Plus className="h-3.5 w-3.5" />}
                onClick={() => onChange([...mix, { speaker: model.speakers.find((s) => !mix.some((x) => x.speaker === s))!, weight: 0.3 }])}
              >
                Add speaker
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => onChange([])}>
              Stop blending
            </Button>
          </div>
          {mix.every((m) => m.weight === 0) && <Notice tone="danger">At least one share must be above zero.</Notice>}
        </div>
      )}
    </Section>
  );
}

function Lexicon({ entries, onChange }: { entries: LexiconEntry[]; onChange: (l: LexiconEntry[]) => void }) {
  return (
    <div className="mt-5">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-[13px] font-semibold">Word replacements</span>
        <Button
          size="sm"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => onChange([...entries, { word: "", say: "" }])}
          disabled={entries.length >= 500}
        >
          Add word
        </Button>
      </div>
      {entries.length === 0 ? (
        <p className="hint">Add a word and how it should be said, for example “GUI” → “gooey” or a name spelled the way it sounds.</p>
      ) : (
        <div className="space-y-2">
          {entries.map((e, i) => (
            <div key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-2">
              <input
                aria-label={`Word ${i + 1}`}
                className="field h-8"
                placeholder="Written word"
                value={e.word}
                maxLength={60}
                onChange={(ev) => onChange(entries.map((x, j) => (j === i ? { ...x, word: ev.target.value } : x)))}
              />
              <input
                aria-label={`Say ${i + 1}`}
                className="field h-8"
                placeholder="Say it as"
                value={e.say}
                maxLength={120}
                onChange={(ev) => onChange(entries.map((x, j) => (j === i ? { ...x, say: ev.target.value } : x)))}
              />
              <IconButton label={`Remove ${e.word || "entry"}`} icon={<X className="h-4 w-4" />} onClick={() => onChange(entries.filter((_, j) => j !== i))} />
            </div>
          ))}
          <p className="hint">Whole words only, ignoring upper/lower case. Empty rows are ignored when saving.</p>
        </div>
      )}
    </div>
  );
}

function PreviewPanel({
  draft,
  langs,
  setText,
  setLanguage,
}: {
  draft: Draft;
  langs: string[];
  setText: (t: string) => void;
  setLanguage: (l: string) => void;
}) {
  const { config } = useApp();
  const [job, setJob] = useState<Job<{ url: string; duration_s: number; elapsed_s: number; warnings: string[] }> | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const stop = useRef<() => void>(() => {});
  useEffect(() => () => stop.current(), []);
  const running = job?.status === "queued" || job?.status === "running";
  const names = Object.fromEntries(config.languages.map((l) => [l.code, l]));

  const run = async () => {
    setError(null);
    stop.current();
    setJob({ id: "", kind: "preview", status: "queued", progress: 0, message: "Starting…", result: null, error: null, error_info: null, log_tail: [] });
    try {
      const body = payload(draft);
      const r = await api.studioPreview({
        text: draft.preview_text,
        language: draft.language || langs[0],
        base_voice_id: draft.base_voice_id,
        speaker_mix: body.speaker_mix,
        params: body.params,
        pronunciation: body.pronunciation,
      });
      stop.current = pollJob(r.job_id, (j) => {
        setJob(j as typeof job);
        if (j.status === "failed") setError(j.error_info ?? toErrorInfo(new Error(j.error ?? "Preview failed")));
      });
    } catch (e) {
      setJob(null);
      setError(toErrorInfo(e));
    }
  };

  return (
    <section className="panel p-4" aria-labelledby="preview-h">
      <SectionTitle
        id="preview-h"
        aside={
          langs.length > 1 ? (
            <Segmented
              label="Preview language"
              value={draft.language || langs[0]}
              onChange={(l) => {
                setLanguage(l);
                if (Object.values(config.samples).includes(draft.preview_text) || !draft.preview_text) setText(config.samples[l] ?? "");
              }}
              options={langs.map((l) => ({ value: l, label: names[l]?.name ?? l }))}
            />
          ) : undefined
        }
      >
        Preview
      </SectionTitle>
      <label htmlFor="preview-text" className="sr-only">
        Preview text
      </label>
      <textarea
        id="preview-text"
        className="field scroll-area min-h-[72px] resize-y"
        maxLength={1000}
        value={draft.preview_text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Type a sentence to hear this voice"
      />
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="primary" icon={<Wand2 className="h-4 w-4" />} onClick={run} loading={running} disabled={!draft.preview_text.trim()}>
          {job?.status === "done" ? "Preview again" : "Preview"}
        </Button>
        <span className="text-[12px] text-muted">Uses the current, unsaved settings. Previews are not added to history.</span>
      </div>
      {running && job && (
        <div className="mt-3">
          <ProgressBar value={job.progress} label={job.message} />
        </div>
      )}
      {error && (
        <div className="mt-3">
          <ErrorCard error={error} version={config.version} compact onDismiss={() => setError(null)} />
        </div>
      )}
      {job?.status === "done" && job.result && (
        <div className="mt-4 animate-rise">
          <Waveform key={job.result.url} src={job.result.url} autoPlay label="Voice preview" />
          {job.result.warnings.map((w) => (
            <div key={w} className="mt-2">
              <Notice>{w}</Notice>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
