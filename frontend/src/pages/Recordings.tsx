import { useEffect, useRef, useState } from "react";
import { FileAudio, ShieldCheck, Upload } from "lucide-react";
import { api, pollJob, toErrorInfo, type AppErrorInfo, type Gender, type Job, type ModelStatus, type RecordingItem, type TrainingStatus } from "../api";
import { useApp } from "../App";
import { Badge, Button, Dialog, EmptyState, ErrorCard, Notice, ProgressBar, Segmented, SectionTitle } from "../components/ui";

/** Voices from your own recordings: only available in a developer install with the optional OmniVoice engine. */
export default function Recordings() {
  const { config } = useApp();
  const [models, setModels] = useState<ModelStatus[] | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  useEffect(() => {
    api
      .models()
      .then(setModels)
      .catch((e) => setError(toErrorInfo(e)));
  }, []);
  const omni = models?.find((m) => m.id === "omnivoice");

  return (
    <div className="space-y-4">
      {error && <ErrorCard error={error} version={config.version} onDismiss={() => setError(null)} />}
      <section className="panel p-5">
        <SectionTitle aside={<Badge tone={omni?.installed ? "ok" : "neutral"}>{omni?.installed ? "Engine installed" : "Not included"}</Badge>}>
          Voices from your own recordings
        </SectionTitle>
        <div className="max-w-3xl space-y-2 text-[13px] text-muted">
          <p>
            Making a voice that sounds like a specific person (voice cloning) needs a separate, much larger neural model. VoiceGen 1.0.0 does{" "}
            <b className="text-ink">not</b> include one in the desktop app, and nothing on the other Voice Studio pages copies a real person's voice.
          </p>
          <p>
            Developers who install VoiceGen from source can add the optional OmniVoice engine (about 3.3 GB plus PyTorch; weights licensed CC BY-NC,{" "}
            <b className="text-ink">non-commercial only</b>). It conditions on a short, consented reference recording; it does not train a model. This path has
            not been tested by the VoiceGen developer; see docs/MODELS.md and docs/VOICE_CONSENT.md.
          </p>
        </div>
        <div className="mt-4 grid max-w-3xl gap-2 rounded-lg bg-sunken p-3 text-[13px] sm:grid-cols-3">
          <div>
            <b>Disk</b>
            <br />≈ 3.3 GB model + 2–3 GB PyTorch
          </div>
          <div>
            <b>Hardware</b>
            <br />8 GB RAM minimum; NVIDIA GPU strongly recommended
          </div>
          <div>
            <b>Consent</b>
            <br />
            Only your own voice, or with the speaker's explicit permission
          </div>
        </div>
      </section>
      {omni?.installed && !config.web_mode && <RecordingsFlow onError={setError} />}
      <TrainingReadiness />
    </div>
  );
}

function RecordingsFlow({ onError }: { onError: (e: AppErrorInfo) => void }) {
  const [items, setItems] = useState<RecordingItem[]>([]);
  const [gender, setGender] = useState<Gender>("female");
  const [job, setJob] = useState<Job | null>(null);
  const [selected, setSelected] = useState<RecordingItem | null>(null);
  const stop = useRef<() => void>(() => {});
  const load = () =>
    api
      .recordings()
      .then((r) => setItems(r.items))
      .catch((e) => onError(toErrorInfo(e)));
  useEffect(() => {
    load();
    return () => stop.current();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) {
      try {
        await api.uploadRecording(gender, f);
      } catch (e) {
        onError(toErrorInfo(e));
      }
    }
    load();
  };
  const process = async () => {
    try {
      const j = await api.processRecordings();
      stop.current = pollJob(j.id, (u) => {
        setJob(u);
        if (u.status !== "running" && u.status !== "queued") load();
      });
    } catch (e) {
      onError(toErrorInfo(e));
    }
  };

  return (
    <section className="panel p-5">
      <SectionTitle>Your recordings</SectionTitle>
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <span className="label">Speaker</span>
          <Segmented
            label="Speaker"
            value={gender}
            onChange={setGender}
            options={[
              { value: "female", label: "Female" },
              { value: "male", label: "Male" },
            ]}
          />
        </div>
        <label className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-lg border border-line px-4 text-[14px] font-semibold hover:bg-sunken">
          <Upload className="h-4 w-4" aria-hidden />
          Add audio files
          <input type="file" multiple accept=".wav,.mp3,.flac,.m4a,.ogg,audio/*" className="sr-only" onChange={(e) => upload(e.target.files)} />
        </label>
        <Button variant="primary" onClick={process} disabled={!items.length || job?.status === "running"}>
          Check quality
        </Button>
      </div>
      {job && (job.status === "running" || job.status === "queued") && (
        <div className="mt-3">
          <ProgressBar value={job.progress} label={job.message} />
        </div>
      )}
      {items.length === 0 ? (
        <EmptyState icon={<FileAudio className="h-5 w-5" />} title="No recordings yet">
          Add 5–30 seconds of clear speech recorded in a quiet room.
        </EmptyState>
      ) : (
        <ul className="mt-4 divide-y divide-line">
          {items.map((it) => (
            <li key={it.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <span className="text-[14px]">
                {it.name} <span className="text-muted">({it.gender})</span>
              </span>
              {it.processed ? (
                it.processed.usable ? (
                  <Button size="sm" onClick={() => setSelected(it)}>
                    Create voice
                  </Button>
                ) : (
                  <Badge tone="danger">Failed quality checks</Badge>
                )
              ) : (
                <Badge>Not checked</Badge>
              )}
            </li>
          ))}
        </ul>
      )}
      <ConsentDialog
        item={selected}
        onClose={() => {
          setSelected(null);
          load();
        }}
        onError={onError}
      />
    </section>
  );
}

function ConsentDialog({ item, onClose, onError }: { item: RecordingItem | null; onClose: () => void; onError: (e: AppErrorInfo) => void }) {
  const [name, setName] = useState("");
  const [refText, setRefText] = useState("");
  const [speaker, setSpeaker] = useState("");
  const [c, setC] = useState([false, false, false]);
  const [done, setDone] = useState("");
  useEffect(() => {
    if (item) {
      setName(item.name.replace(/\.[^.]+$/, ""));
      setRefText("");
      setSpeaker("");
      setC([false, false, false]);
      setDone("");
    }
  }, [item]);
  const ok = c.every(Boolean) && speaker.trim() && refText.trim().length >= 2 && name.trim();
  const create = async () => {
    if (!item) return;
    try {
      const v = await api.createReferenceVoice({
        recording_id: item.id,
        name,
        gender: item.gender,
        languages: ["te", "en"],
        reference_text: refText,
        consent: { is_my_voice_or_have_permission: c[0], will_not_impersonate: c[1], understands_non_commercial: c[2], speaker_name: speaker },
      });
      setDone(`Created “${v.name}”. It is labelled non-commercial and reference-conditioned.`);
    } catch (e) {
      onError(toErrorInfo(e));
    }
  };
  const statements = [
    "This is my own voice, or the speaker gave me explicit permission to create this voice.",
    "I will not use it to impersonate anyone, deceive, defraud or harass, and I will label published audio as AI-generated.",
    "I understand voices made with OmniVoice are for non-commercial use only.",
  ];
  return (
    <Dialog
      open={!!item}
      onClose={onClose}
      title="Create a voice from a recording"
      description="Reference-conditioned: the model listens to this sample each time it speaks. Nothing is trained."
      footer={
        <>
          <Button onClick={onClose}>{done ? "Close" : "Cancel"}</Button>
          <Button variant="primary" icon={<ShieldCheck className="h-4 w-4" />} disabled={!ok || !!done} onClick={create}>
            Create voice
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <div>
          <label htmlFor="cv-n" className="label">
            Voice name
          </label>
          <input id="cv-n" className="field" value={name} maxLength={40} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cv-t" className="label">
            Exact words spoken in the recording
          </label>
          <textarea id="cv-t" className="field indic min-h-20" value={refText} onChange={(e) => setRefText(e.target.value)} />
        </div>
        <div>
          <label htmlFor="cv-s" className="label">
            Name of the person speaking
          </label>
          <input id="cv-s" className="field" value={speaker} onChange={(e) => setSpeaker(e.target.value)} />
        </div>
        <fieldset className="space-y-2">
          <legend className="label">Consent (all required)</legend>
          {statements.map((s, i) => (
            <label key={i} className="flex gap-2 text-[13px]">
              <input
                type="checkbox"
                className="mt-0.5 h-4 w-4 accent-[var(--color-accent)]"
                checked={c[i]}
                onChange={(e) => setC(c.map((x, j) => (j === i ? e.target.checked : x)))}
              />
              {s}
            </label>
          ))}
        </fieldset>
        {done && <Notice tone="ok">{done}</Notice>}
      </div>
    </Dialog>
  );
}

function TrainingReadiness() {
  const [gender, setGender] = useState<Gender>("female");
  const [st, setSt] = useState<TrainingStatus | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    setSt(null);
    api
      .trainingStatus(gender)
      .then(setSt)
      .catch((e) => setErr(toErrorInfo(e).description));
  }, [gender]);
  return (
    <section className="panel p-5">
      <SectionTitle
        aside={
          <Segmented
            label="Dataset"
            value={gender}
            onChange={setGender}
            options={[
              { value: "female", label: "Female" },
              { value: "male", label: "Male" },
            ]}
          />
        }
      >
        Fine-tuning a Piper model (developer install)
      </SectionTitle>
      <p className="max-w-3xl text-[13px] text-muted">
        Training a real new voice model needs an NVIDIA GPU, the training components (<code>python setup.py --with-training</code>) and at least 30 minutes of
        transcribed speech. It runs from a source install; this check shows whether this computer is ready.
      </p>
      <div className="mt-3">
        {err ? (
          <Notice tone="danger">{err}</Notice>
        ) : !st ? (
          <ProgressBar value={0} label="Checking" indeterminate />
        ) : st.can_start ? (
          <TrainingStart gender={gender} />
        ) : (
          <Notice tone="info">
            <p className="font-semibold">Not ready on this computer:</p>
            <ul className="mt-1 list-disc pl-5">
              {st.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </Notice>
        )}
      </div>
    </section>
  );
}

function TrainingStart({ gender }: { gender: Gender }) {
  const [name, setName] = useState("my_voice");
  const [epochs, setEpochs] = useState(500);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const stop = useRef<() => void>(() => {});
  useEffect(() => () => stop.current(), []);
  const start = async () => {
    setError(null);
    try {
      const r = await api.startTraining({ gender, voice_name: name, epochs, batch_size: 8 });
      stop.current = pollJob(r.job_id, (j) => {
        setJob(j);
        if (j.status === "failed") setError(j.error_info);
      });
    } catch (e) {
      setError(toErrorInfo(e));
    }
  };
  const running = job?.status === "running" || job?.status === "queued";
  return (
    <div className="space-y-3">
      <Notice tone="ok">This computer meets the training requirements.</Notice>
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="tr-name" className="label">
            Model name
          </label>
          <input
            id="tr-name"
            className="field w-48"
            value={name}
            pattern="[A-Za-z0-9_-]{1,40}"
            onChange={(e) => setName(e.target.value.replace(/[^A-Za-z0-9_-]/g, "").slice(0, 40))}
          />
        </div>
        <div>
          <label htmlFor="tr-ep" className="label">
            Epochs
          </label>
          <input
            id="tr-ep"
            type="number"
            min={1}
            max={20000}
            className="field w-28"
            value={epochs}
            onChange={(e) => setEpochs(Math.max(1, Math.min(20000, Number(e.target.value) || 1)))}
          />
        </div>
        <Button variant="primary" onClick={start} disabled={running || !name} loading={running}>
          Start training
        </Button>
      </div>
      {job && running && <ProgressBar value={job.progress} label={job.message} />}
      {job?.status === "done" && <Notice tone="ok">Training finished. The checkpoint is in the training folder.</Notice>}
      {error && <ErrorCard error={error} compact onDismiss={() => setError(null)} />}
    </div>
  );
}
