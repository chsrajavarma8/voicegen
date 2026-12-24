import { useEffect, useRef, useState } from "react";
import { CheckCircle2, CircleSlash, Download, FileArchive, FileText, Loader2, Upload, Wand2, X, XCircle } from "lucide-react";
import {
  api,
  formatDuration,
  pollJob,
  toErrorInfo,
  type AppErrorInfo,
  type BatchItem,
  type BatchParams,
  type BatchResult,
  type BatchUpload,
  type Job,
} from "../api";
import { Badge, Button, Notice, ProgressBar, SectionTitle, cx } from "./ui";

const STATUS: Record<BatchItem["status"], { label: string; tone: "neutral" | "accent" | "ok" | "warn" | "danger" }> = {
  queued: { label: "Waiting", tone: "neutral" },
  running: { label: "Converting", tone: "accent" },
  done: { label: "Done", tone: "ok" },
  failed: { label: "Failed", tone: "danger" },
  skipped: { label: "Skipped", tone: "warn" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};

function StatusIcon({ status }: { status: BatchItem["status"] }) {
  const cls = "h-4 w-4 shrink-0";
  if (status === "done") return <CheckCircle2 className={cx(cls, "text-ok")} aria-hidden />;
  if (status === "failed") return <XCircle className={cx(cls, "text-danger")} aria-hidden />;
  if (status === "running") return <Loader2 className={cx(cls, "animate-spin text-accent")} aria-hidden />;
  if (status === "skipped" || status === "cancelled") return <CircleSlash className={cx(cls, "text-faint")} aria-hidden />;
  return <FileText className={cx(cls, "text-faint")} aria-hidden />;
}

/** Convert every text script in a .zip file with the voice and settings chosen on Home; download one .zip of audio. */
export default function BatchPanel({
  params,
  disabled,
  onError,
  onChanged,
}: {
  params: BatchParams | null;
  disabled?: boolean;
  onError: (e: AppErrorInfo | null) => void;
  onChanged: () => void;
}) {
  const [upload, setUpload] = useState<BatchUpload | null>(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [job, setJob] = useState<Job<BatchResult> | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const stopPoll = useRef<() => void>(() => {});
  useEffect(() => () => stopPoll.current(), []);

  const running = job?.status === "queued" || job?.status === "running";
  const finished = job && !running;
  const items: BatchItem[] = job?.result?.items ?? upload?.scripts.map((s) => ({ ...s, status: s.problem ? "skipped" : "queued" })) ?? [];

  const choose = async (file: File | undefined) => {
    if (!file) return;
    onError(null);
    if (!file.name.toLowerCase().endsWith(".zip"))
      return onError({
        code: "BATCH_ZIP_INVALID",
        title: "Choose a .zip file",
        category: "input",
        category_label: "Input",
        description: `“${file.name}” is not a .zip file.`,
        reason: "",
        solution: "Put your .txt scripts in a folder, zip the folder, and choose the .zip file.",
        technical: "",
      });
    if (upload && !job) api.discardBatch(upload.batch_id).catch(() => {});
    setJob(null);
    setUpload(null);
    setUploading(true);
    try {
      setUpload(await api.uploadBatch(file));
    } catch (e) {
      onError(toErrorInfo(e));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  const start = async () => {
    if (!upload || !params) return;
    onError(null);
    setJob({ id: "", kind: "batch", status: "queued", progress: 0, message: "Starting…", result: null, error: null, error_info: null, log_tail: [] });
    try {
      const r = await api.startBatch(upload.batch_id, params);
      stopPoll.current = pollJob<BatchResult>(r.job_id, (j) => {
        setJob(j);
        if (j.status === "failed") onError(j.error_info ?? toErrorInfo(new Error(j.error ?? "Batch conversion failed")));
        if (j.status !== "queued" && j.status !== "running") onChanged();
      });
    } catch (e) {
      setJob(null);
      onError(toErrorInfo(e));
    }
  };

  const reset = () => {
    if (upload && !job) api.discardBatch(upload.batch_id).catch(() => {});
    setUpload(null);
    setJob(null);
    onError(null);
  };

  const summary = job?.result?.summary;
  const zip = job?.result?.zip;

  return (
    <div className="mt-4 space-y-4">
      {!upload && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            choose(e.dataTransfer.files[0]);
          }}
          className={cx(
            "flex flex-col items-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
            dragging ? "border-accent bg-accent-soft" : "border-line",
          )}
        >
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-sunken text-muted">
            <FileArchive className="h-5 w-5" aria-hidden />
          </div>
          <p className="font-semibold">Drop a .zip file of scripts here</p>
          <p className="mt-1 max-w-md text-[13px] text-muted">
            Each <code>.txt</code> file in the zip (UTF-8) becomes one audio file with the same name, using the language, voice and adjustments chosen on this
            page. Folders are kept. Other files are ignored and never opened.
          </p>
          <input
            ref={inputRef}
            type="file"
            accept=".zip,application/zip"
            className="sr-only"
            id="batch-file"
            aria-label="Zip file of scripts"
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <Button className="mt-4" icon={<Upload className="h-4 w-4" />} loading={uploading} disabled={uploading} onClick={() => inputRef.current?.click()}>
            {uploading ? "Reading the zip" : "Choose zip file"}
          </Button>
        </div>
      )}

      {upload && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[14px]">
              <span className="font-semibold">{upload.file_name}</span>
              <span className="text-muted">
                {" "}
                · {upload.ready} of {upload.scripts.length} script{upload.scripts.length === 1 ? "" : "s"} ready · {upload.total_chars.toLocaleString()}{" "}
                characters
              </span>
            </p>
            {!running && (
              <Button size="sm" variant="ghost" icon={<X className="h-3.5 w-3.5" />} onClick={reset}>
                {finished ? "New batch" : "Choose another zip"}
              </Button>
            )}
          </div>
          {upload.ignored_count > 0 && (
            <Notice tone="info">
              {upload.ignored_count} file{upload.ignored_count === 1 ? " that is" : "s that are"} not a text script{" "}
              {upload.ignored_count === 1 ? "was" : "were"} ignored: {upload.ignored.slice(0, 5).join(", ")}
              {upload.ignored_count > 5 ? "…" : ""}
            </Notice>
          )}
          <ul className="scroll-area max-h-[320px] divide-y divide-line overflow-auto rounded-lg border border-line" aria-label="Scripts in the zip file">
            {items.map((it) => (
              <li key={it.path} className="flex items-start gap-3 px-3 py-2 text-[13px]" data-script={it.path} data-status={it.status}>
                <span className="mt-0.5">
                  <StatusIcon status={it.status} />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium" title={it.path}>
                    {it.path}
                  </p>
                  {it.problem && <p className={cx("mt-0.5", it.status === "failed" ? "text-danger" : "text-muted")}>{it.problem}</p>}
                </div>
                <span className="shrink-0 tabular-nums text-muted">
                  {it.duration_s ? formatDuration(it.duration_s) : it.chars ? `${it.chars.toLocaleString()} chars` : ""}
                </span>
                <Badge tone={STATUS[it.status].tone}>{STATUS[it.status].label}</Badge>
              </li>
            ))}
          </ul>
        </>
      )}

      <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
        <Button
          variant="primary"
          size="lg"
          icon={<Wand2 className="h-4 w-4" />}
          onClick={start}
          disabled={!upload || !upload.ready || !params || running || !!finished || disabled}
          loading={running}
        >
          {running ? "Converting" : upload?.ready ? `Convert ${upload.ready} script${upload.ready === 1 ? "" : "s"}` : "Convert all"}
        </Button>
        {running && job?.id && <Button onClick={() => api.cancelJob(job.id).catch(() => {})}>Cancel</Button>}
        {running && job && (
          <div className="min-w-[200px] flex-1">
            <ProgressBar value={job.progress} label={job.message} />
          </div>
        )}
      </div>

      {finished && summary && (
        <section className="rounded-lg border border-line p-4" aria-labelledby="batch-result-h">
          <SectionTitle
            id="batch-result-h"
            aside={<Badge tone={summary.failed ? "warn" : "ok"}>{job.status === "cancelled" ? "Cancelled" : "Finished"}</Badge>}
          >
            Batch result
          </SectionTitle>
          <p className="text-[14px]">
            {summary.done} converted
            {summary.failed ? `, ${summary.failed} failed` : ""}
            {summary.skipped ? `, ${summary.skipped} skipped` : ""}
            {summary.cancelled ? `, ${summary.cancelled} cancelled` : ""}. Each converted script is also in History.
          </p>
          {zip ? (
            <a
              href={zip.url}
              download={zip.name}
              className="mt-3 inline-flex h-10 items-center gap-2 rounded-lg bg-accent px-4 text-[14px] font-semibold text-white shadow-sm hover:bg-accent-strong dark:text-[#0d1330]"
            >
              <Download className="h-4 w-4" aria-hidden />
              Download all ({zip.name})
            </a>
          ) : (
            <Notice tone="warn">No audio was produced, so there is no zip file to download.</Notice>
          )}
          {zip && (
            <p className="mt-2 text-[12px] text-muted">
              The zip is also saved in your VoiceGen output folder, with a report of every script (VoiceGen-batch-report.csv).
            </p>
          )}
        </section>
      )}
    </div>
  );
}
