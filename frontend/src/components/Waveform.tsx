import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { cx } from "./ui";

const BARS = 120;
let current: HTMLAudioElement | null = null; // only one player sounds at a time

async function peaksOf(url: string, signal: AbortSignal): Promise<number[]> {
  const buf = await (await fetch(url, { signal })).arrayBuffer();
  const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new Ctx();
  try {
    const audio = await ctx.decodeAudioData(buf);
    const data = audio.getChannelData(0);
    const size = Math.max(1, Math.floor(data.length / BARS));
    const out: number[] = [];
    for (let i = 0; i < BARS; i++) {
      let peak = 0;
      for (let j = i * size; j < Math.min(data.length, (i + 1) * size); j += 8) peak = Math.max(peak, Math.abs(data[j]));
      out.push(peak);
    }
    const max = Math.max(...out, 1e-4);
    return out.map((p) => Math.max(0.04, Math.sqrt(p / max)));
  } finally {
    ctx.close();
  }
}

function fmt(t: number) {
  if (!isFinite(t)) return "0:00";
  const m = Math.floor(t / 60);
  return `${m}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
}

export default function Waveform({
  src,
  autoPlay,
  label = "Generated speech",
  compact,
  onError,
  knownDuration,
}: {
  src: string;
  autoPlay?: boolean;
  label?: string;
  compact?: boolean;
  onError?: (msg: string) => void;
  knownDuration?: number;
}) {
  const audio = useRef<HTMLAudioElement>(null);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(knownDuration ?? 0);
  const [wanted, setWanted] = useState(!compact); // compact players (history) draw peaks only after first play

  useEffect(() => {
    if (!wanted) return;
    const ctrl = new AbortController();
    setPeaks(null);
    peaksOf(src, ctrl.signal)
      .then(setPeaks)
      .catch(() => {
        if (!ctrl.signal.aborted) setPeaks(Array(BARS).fill(0.15));
      });
    return () => ctrl.abort();
  }, [src, wanted]);

  useEffect(() => {
    const a = audio.current;
    return () => {
      a?.pause();
      if (current === a) current = null;
    };
  }, [src]);

  const toggle = () => {
    const a = audio.current;
    if (!a) return;
    if (a.paused) {
      if (current && current !== a) current.pause();
      current = a;
      a.play().catch((e) => onError?.(String(e)));
    } else a.pause();
  };
  const seek = (frac: number) => {
    const a = audio.current;
    if (!a || !isFinite(a.duration)) return;
    a.currentTime = Math.min(Math.max(0, frac), 1) * a.duration;
  };
  const progress = duration ? time / duration : 0;
  const h = compact ? 28 : 56;

  return (
    <div className="flex items-center gap-3">
      <audio
        ref={audio}
        src={src}
        preload={compact ? "none" : "metadata"}
        autoPlay={autoPlay}
        aria-label={label}
        onPlay={() => {
          setWanted(true);
          if (current && current !== audio.current) current.pause();
          current = audio.current;
          setPlaying(true);
        }}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onDurationChange={(e) => setDuration(e.currentTarget.duration)}
        onError={() => onError?.("The audio file could not be played. It may have been deleted or is damaged.")}
      />
      <button
        type="button"
        onClick={toggle}
        aria-label={playing ? `Pause ${label}` : `Play ${label}`}
        className={cx(
          "flex shrink-0 items-center justify-center rounded-full bg-accent text-white transition-transform hover:scale-105 dark:text-[#0d1330]",
          compact ? "h-8 w-8" : "h-11 w-11",
        )}
      >
        {playing ? (
          <Pause className={compact ? "h-3.5 w-3.5" : "h-5 w-5"} fill="currentColor" />
        ) : (
          <Play className={cx(compact ? "h-3.5 w-3.5" : "h-5 w-5", "translate-x-px")} fill="currentColor" />
        )}
      </button>
      <div
        role="slider"
        tabIndex={0}
        aria-label={`${label} position`}
        aria-valuemin={0}
        aria-valuemax={Math.round(duration)}
        aria-valuenow={Math.round(time)}
        aria-valuetext={`${fmt(time)} of ${fmt(duration)}`}
        onKeyDown={(e) => {
          if (e.key === "ArrowRight") {
            e.preventDefault();
            seek(progress + 0.05);
          }
          if (e.key === "ArrowLeft") {
            e.preventDefault();
            seek(progress - 0.05);
          }
          if (e.key === " " || e.key === "Enter") {
            e.preventDefault();
            toggle();
          }
        }}
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          seek((e.clientX - r.left) / r.width);
        }}
        className="relative flex min-w-0 flex-1 cursor-pointer items-center gap-[2px] rounded-md"
        style={{ height: h }}
      >
        {(peaks ?? Array(BARS).fill(0.08)).map((p, i) => {
          const played = (i + 0.5) / BARS <= progress;
          return (
            <span
              key={i}
              className={cx(
                "min-w-0 flex-1 rounded-full transition-colors",
                peaks ? (played ? "bg-accent" : "bg-line") : wanted ? "animate-pulse bg-line" : played ? "bg-accent" : "bg-line",
              )}
              style={{ height: `${Math.round(p * 100)}%` }}
            />
          );
        })}
        {duration > 0 && peaks && (
          <span aria-hidden className="pointer-events-none absolute top-0 bottom-0 w-0.5 rounded bg-signal" style={{ left: `${progress * 100}%` }} />
        )}
      </div>
      <span className="w-[78px] shrink-0 text-right tabular-nums text-[12px] text-muted">
        {fmt(time)} / {fmt(duration)}
      </span>
    </div>
  );
}
