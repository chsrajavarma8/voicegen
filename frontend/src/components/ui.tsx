import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { AlertTriangle, Check, CheckCircle2, ChevronDown, ChevronRight, Copy, Info, Loader2, RotateCcw, Search, X, XCircle } from "lucide-react";
import { copyToClipboard, errorReport, type AppErrorInfo } from "../api";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");
export { cx };

// ---------------------------------------------------------------- buttons
type Variant = "primary" | "secondary" | "ghost" | "danger";
const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-white hover:bg-accent-strong dark:text-[#0d1330] shadow-sm",
  secondary: "border border-line bg-surface text-ink hover:border-faint hover:bg-sunken",
  ghost: "text-muted hover:bg-sunken hover:text-ink",
  danger: "bg-danger text-white hover:opacity-90 dark:text-[#2a0a0e]",
};
const SIZES = { sm: "h-8 px-3 text-[13px] gap-1.5", md: "h-9 px-4 text-[14px] gap-2", lg: "h-11 px-6 text-[15px] gap-2" };

export function Button({
  variant = "secondary",
  size = "md",
  icon,
  loading,
  className,
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: keyof typeof SIZES; icon?: ReactNode; loading?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      disabled={disabled || loading}
      className={cx(
        "inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap rounded-lg font-semibold transition-colors active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
    >
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

export function IconButton({ label, icon, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; icon: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...rest}
      className={cx(
        "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted transition-colors hover:bg-sunken hover:text-ink disabled:opacity-40",
        className,
      )}
    >
      {icon}
    </button>
  );
}

// ---------------------------------------------------------------- select (listbox)
export interface Option<T extends string = string> {
  value: T;
  label: string;
  description?: string;
  icon?: ReactNode;
  group?: string;
  disabled?: boolean;
  keywords?: string;
}

export function Select<T extends string>({
  value,
  options,
  onChange,
  label,
  placeholder = "Choose…",
  searchable,
  id,
  disabled,
  className,
  emptyText = "Nothing matches your search.",
}: {
  value: T | "";
  options: Option<T>[];
  onChange: (v: T) => void;
  label?: string;
  placeholder?: string;
  searchable?: boolean;
  id?: string;
  disabled?: boolean;
  className?: string;
  emptyText?: string;
}) {
  const autoId = useId();
  const btnId = id ?? `sel-${autoId}`;
  const listId = `${btnId}-list`;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [up, setUp] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const selected = options.find((o) => o.value === value);

  const filtered = useMemo(() => {
    // every typed word must match ("male 03" finds "Male Voice 03")
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return options;
    return options.filter((o) => {
      const hay = `${o.label} ${o.description ?? ""} ${o.keywords ?? ""} ${o.group ?? ""}`.toLowerCase();
      const tokens = hay.split(/[^\p{L}\p{M}\p{N}_-]+/u).filter(Boolean);
      // word starts ("male" does not match "female"); numbers by value ("3" matches "03"); codes like en_us by prefix
      return words.every((w) => tokens.some((t) => t.startsWith(w) || (/^\d+$/.test(w) && /^\d+$/.test(t) && Number(t) === Number(w))));
    });
  }, [options, query]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  useLayoutEffect(() => {
    if (!open) {
      setQuery("");
      return;
    } // a closed list never keeps an old search
    if (!root.current) return;
    const r = root.current.getBoundingClientRect();
    setUp(window.innerHeight - r.bottom < 300 && r.top > window.innerHeight - r.bottom);
    const i = Math.max(
      0,
      filtered.findIndex((o) => o.value === value),
    );
    setActive(i);
    (searchable ? searchRef.current : listRef.current)?.focus();
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  const choose = (o?: Option<T>) => {
    if (!o || o.disabled) return;
    onChange(o.value);
    setOpen(false);
    setQuery("");
    btnRef.current?.focus();
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(filtered.length - 1, a + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(0, a - 1));
    } else if (e.key === "Home") {
      e.preventDefault();
      setActive(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setActive(filtered.length - 1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(filtered[active]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      btnRef.current?.focus();
    } else if (e.key === "Tab") setOpen(false);
  };

  let lastGroup: string | undefined;
  return (
    <div ref={root} className={cx("relative", className)}>
      {label && (
        <label htmlFor={btnId} className="label">
          {label}
        </label>
      )}
      <button
        ref={btnRef}
        id={btnId}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key) && !open) {
            e.preventDefault();
            setOpen(true);
          }
        }}
        className={cx("field flex min-h-9 items-center gap-2 text-left", open && "border-accent ring-2 ring-accent/20")}
      >
        {selected?.icon}
        <span className={cx("min-w-0 flex-1 truncate", !selected && "text-faint")}>{selected?.label ?? placeholder}</span>
        <ChevronDown aria-hidden className={cx("h-4 w-4 shrink-0 text-muted transition-transform duration-150", open && "rotate-180")} />
      </button>
      {open && (
        <div
          className={cx(
            "absolute left-0 right-0 z-50 overflow-hidden rounded-xl border border-line bg-surface shadow-[0_12px_32px_-8px_rgba(24,32,51,0.25)] animate-pop",
            up ? "bottom-full mb-1.5 origin-bottom" : "top-full mt-1.5 origin-top",
          )}
        >
          {searchable && (
            <div className="flex items-center gap-2 px-3 pt-1.5">
              <Search className="h-4 w-4 shrink-0 text-faint" aria-hidden />
              <input
                ref={searchRef}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActive(0);
                }}
                onKeyDown={onKey}
                placeholder="Type to search"
                aria-label="Search options"
                aria-controls={listId}
                autoComplete="off"
                spellCheck={false}
                className="h-9 w-full border-0 bg-transparent text-[14px] text-ink shadow-none outline-none ring-0 placeholder:text-faint focus:outline-none focus:ring-0 focus-visible:outline-none"
              />
            </div>
          )}
          <ul
            ref={listRef}
            id={listId}
            role="listbox"
            tabIndex={-1}
            aria-labelledby={btnId}
            onKeyDown={onKey}
            aria-activedescendant={filtered[active] ? `${listId}-${active}` : undefined}
            className="scroll-area max-h-72 p-1 outline-none"
          >
            {filtered.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-muted">{emptyText}</li>}
            {filtered.map((o, i) => {
              const header = o.group && o.group !== lastGroup ? o.group : null;
              lastGroup = o.group;
              return (
                <li key={o.value} role="presentation">
                  {header && <div className="px-2.5 pb-1 pt-2.5 text-[12px] font-semibold text-faint">{header}</div>}
                  <div
                    id={`${listId}-${i}`}
                    role="option"
                    data-index={i}
                    aria-selected={o.value === value}
                    aria-disabled={o.disabled}
                    onMouseEnter={() => setActive(i)}
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={() => choose(o)}
                    className={cx(
                      "flex cursor-pointer items-center gap-2.5 rounded-lg px-2.5 py-2",
                      i === active && "bg-sunken",
                      o.disabled && "cursor-not-allowed opacity-45",
                    )}
                  >
                    {o.icon}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[14px]">{o.label}</span>
                      {o.description && <span className="block truncate text-[12px] text-muted">{o.description}</span>}
                    </span>
                    {o.value === value && <Check className="h-4 w-4 shrink-0 text-accent" aria-hidden />}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- slider, switch, segmented
export function Slider({
  id,
  label,
  value,
  min,
  max,
  step,
  onChange,
  format,
  hint,
  defaultValue,
  disabled,
}: {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  format: (v: number) => string;
  hint?: string;
  defaultValue?: number;
  disabled?: boolean;
}) {
  const fill = ((value - min) / (max - min)) * 100;
  return (
    <div className={cx(disabled && "opacity-50")}>
      <div className="mb-1 flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-[13px] font-semibold">
          {label}
        </label>
        <span className="flex items-center gap-1">
          <output htmlFor={id} className="tabular-nums text-[13px] text-muted">
            {format(value)}
          </output>
          {defaultValue !== undefined && value !== defaultValue && (
            <IconButton label={`Reset ${label}`} icon={<RotateCcw className="h-3.5 w-3.5" />} className="h-6 w-6" onClick={() => onChange(defaultValue)} />
          )}
        </span>
      </div>
      <input
        id={id}
        type="range"
        className="slider"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        style={{ "--fill": `${fill}%` } as React.CSSProperties}
        aria-valuetext={format(value)}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      {hint && <p className="hint mt-0.5">{hint}</p>}
    </div>
  );
}

export function Switch({
  checked,
  onChange,
  label,
  description,
  id,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  description?: string;
  id?: string;
}) {
  const auto = useId();
  const sid = id ?? `sw-${auto}`;
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <label htmlFor={sid} className="text-[14px] font-semibold">
          {label}
        </label>
        {description && <p className="hint mt-0.5">{description}</p>}
      </div>
      <button
        id={sid}
        type="button"
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={cx("relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors", checked ? "bg-accent" : "bg-line")}
      >
        <span className={cx("absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-[left] duration-150", checked ? "left-[22px]" : "left-0.5")} />
      </button>
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-lg border border-line bg-sunken p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={cx(
            "h-7 rounded-md px-3 text-[13px] font-semibold transition-colors",
            value === o.value ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- small pieces
type Tone = "neutral" | "accent" | "ok" | "warn" | "danger";
const TONES: Record<Tone, string> = {
  neutral: "bg-sunken text-muted",
  accent: "bg-accent-soft text-accent",
  ok: "bg-ok-soft text-ok",
  warn: "bg-warn-soft text-warn",
  danger: "bg-danger-soft text-danger",
};
export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span
      title={title}
      className={cx("inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[12px] font-semibold", TONES[tone])}
    >
      {children}
    </span>
  );
}

export function Flag({ region, className }: { region?: string; className?: string }) {
  const [broken, setBroken] = useState(false);
  if (!region || broken) return <span aria-hidden className={cx("inline-block rounded-[3px] bg-line", className ?? "h-[15px] w-5")} />;
  return (
    <img
      src={`/flags/${region.toLowerCase()}.svg`}
      alt=""
      aria-hidden
      onError={() => setBroken(true)}
      className={cx("inline-block shrink-0 rounded-[3px] object-cover shadow-[0_0_0_1px_rgba(0,0,0,0.08)]", className ?? "h-[15px] w-5")}
    />
  );
}

export function ProgressBar({ value, label, indeterminate }: { value: number; label: string; indeterminate?: boolean }) {
  const pct = Math.round(value * 100);
  return (
    <div>
      <div className="mb-1.5 flex justify-between text-[13px]">
        <span aria-live="polite" className="text-muted">
          {label}
        </span>
        {!indeterminate && <span className="tabular-nums text-muted">{pct}%</span>}
      </div>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : pct}
        aria-label={label}
        className="h-1.5 w-full overflow-hidden rounded-full bg-sunken"
      >
        <div className="h-full rounded-full bg-accent transition-[width] duration-300" style={{ width: `${indeterminate ? 35 : Math.max(2, pct)}%` }} />
      </div>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2 text-[13px] text-muted">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
      {label}
    </span>
  );
}

export function EmptyState({ icon, title, children, action }: { icon: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-sunken text-muted">{icon}</div>
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-1 max-w-sm text-[13px] text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Notice({ tone = "warn", children }: { tone?: "warn" | "info" | "ok" | "danger"; children: ReactNode }) {
  const map = {
    warn: ["bg-warn-soft text-warn", AlertTriangle],
    info: ["bg-accent-soft text-accent", Info],
    ok: ["bg-ok-soft text-ok", CheckCircle2],
    danger: ["bg-danger-soft text-danger", XCircle],
  } as const;
  const [cls, Icon] = map[tone];
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={cx("flex gap-2.5 rounded-lg px-3 py-2.5 text-[13px] leading-snug", cls)}>
      <Icon className="mt-px h-4 w-4 shrink-0" aria-hidden />
      <div className="min-w-0 text-ink">{children}</div>
    </div>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="font-[family-name:var(--font-display)] text-[26px] font-semibold leading-tight tracking-[-0.01em]">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-[14px] text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function SectionTitle({ children, aside, id }: { children: ReactNode; aside?: ReactNode; id?: string }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-3">
      <h2 id={id} className="text-[15px] font-semibold">
        {children}
      </h2>
      {aside}
    </div>
  );
}

// ---------------------------------------------------------------- error card
export function ErrorCard({
  error,
  onRetry,
  onDismiss,
  version,
  compact,
}: {
  error: AppErrorInfo;
  onRetry?: () => void;
  onDismiss?: () => void;
  version?: string;
  compact?: boolean;
}) {
  const [showTech, setShowTech] = useState(false);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    if (await copyToClipboard(errorReport(error, version))) {
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    }
  };
  return (
    <div role="alert" className="animate-rise rounded-xl border border-danger/30 bg-danger-soft p-4 text-ink">
      <div className="flex items-start gap-3">
        <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-danger" aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold">{error.title}</p>
            <Badge tone="danger">{error.category_label || error.category}</Badge>
          </div>
          <p className="mt-1 text-[13px]">{error.description}</p>
          {!compact && error.reason && (
            <p className="mt-2 text-[13px]">
              <span className="font-semibold">Possible reason: </span>
              {error.reason}
            </p>
          )}
          {error.solution && (
            <p className="mt-1 text-[13px]">
              <span className="font-semibold">What to do: </span>
              {error.solution}
            </p>
          )}
          {showTech && (
            <pre className="scroll-area mt-2 max-h-40 whitespace-pre-wrap break-words rounded-lg bg-surface p-2.5 text-[12px] text-muted">
              {`Code: ${error.code}${error.technical ? `\n${error.technical}` : ""}`}
            </pre>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {onRetry && (
              <Button size="sm" variant="primary" onClick={onRetry}>
                Try again
              </Button>
            )}
            <Button size="sm" icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />} onClick={copy}>
              {copied ? "Copied" : "Copy error details"}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              icon={<ChevronRight className={cx("h-3.5 w-3.5 transition-transform", showTech && "rotate-90")} />}
              aria-expanded={showTech}
              onClick={() => setShowTech((s) => !s)}
            >
              Technical details
            </Button>
          </div>
        </div>
        {onDismiss && <IconButton label="Dismiss error" icon={<X className="h-4 w-4" />} onClick={onDismiss} />}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- dialog
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = "md",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "md" | "lg";
}) {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const el = ref.current;
    const focusables = () =>
      Array.from(el?.querySelectorAll<HTMLElement>('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])') ?? []).filter(
        (x) => !x.hasAttribute("disabled"),
      );
    (focusables()[0] ?? el)?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose();
      }
      if (e.key === "Tab") {
        const f = focusables();
        if (!f.length) return;
        if (e.shiftKey && document.activeElement === f[0]) {
          e.preventDefault();
          f[f.length - 1].focus();
        } else if (!e.shiftKey && document.activeElement === f[f.length - 1]) {
          e.preventDefault();
          f[0].focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev?.focus();
    };
  }, [open, onClose]);
  if (!open) return null;
  const w = { sm: "max-w-md", md: "max-w-xl", lg: "max-w-3xl" }[size];
  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-[#0d1220]/45 p-4 animate-fade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cx("flex max-h-[min(88vh,760px)] w-full flex-col rounded-2xl border border-line bg-surface shadow-2xl animate-pop", w)}
      >
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <div className="min-w-0">
            <h2 id={titleId} className="text-[17px] font-semibold">
              {title}
            </h2>
            {description && <p className="mt-0.5 text-[13px] text-muted">{description}</p>}
          </div>
          <IconButton label="Close" icon={<X className="h-4 w-4" />} onClick={onClose} />
        </div>
        {children && <div className="scroll-area min-h-0 flex-1 px-5 py-4">{children}</div>}
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</div>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- confirm + toasts (app-wide)
interface ConfirmOpts {
  title: string;
  description?: ReactNode;
  confirmLabel: string;
  danger?: boolean;
}
interface ToastItem {
  id: number;
  tone: "ok" | "danger" | "info";
  title: string;
  description?: string;
}
interface Feedback {
  confirm: (o: ConfirmOpts) => Promise<boolean>;
  toast: (t: Omit<ToastItem, "id">) => void;
}
const FeedbackCtx = createContext<Feedback>({ confirm: async () => false, toast: () => {} });
export const useFeedback = () => useContext(FeedbackCtx);

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<(ConfirmOpts & { resolve: (v: boolean) => void }) | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const confirm = useCallback((o: ConfirmOpts) => new Promise<boolean>((resolve) => setPending({ ...o, resolve })), []);
  const toast = useCallback((t: Omit<ToastItem, "id">) => {
    const id = Date.now() + Math.random();
    setToasts((ts) => [...ts.slice(-3), { ...t, id }]);
    setTimeout(() => setToasts((ts) => ts.filter((x) => x.id !== id)), t.tone === "danger" ? 7000 : 3500);
  }, []);
  const close = (v: boolean) => {
    pending?.resolve(v);
    setPending(null);
  };
  const value = useMemo(() => ({ confirm, toast }), [confirm, toast]);
  return (
    <FeedbackCtx.Provider value={value}>
      {children}
      <Dialog
        open={!!pending}
        onClose={() => close(false)}
        title={pending?.title ?? ""}
        description={pending?.description}
        size="sm"
        footer={
          <>
            <Button onClick={() => close(false)}>Cancel</Button>
            <Button variant={pending?.danger ? "danger" : "primary"} onClick={() => close(true)}>
              {pending?.confirmLabel}
            </Button>
          </>
        }
      />
      <div aria-live="polite" className="pointer-events-none fixed bottom-4 right-4 z-[110] flex w-80 flex-col gap-2">
        {toasts.map((t) => {
          const Icon = t.tone === "ok" ? CheckCircle2 : t.tone === "danger" ? XCircle : Info;
          return (
            <div key={t.id} role="status" className="pointer-events-auto flex gap-3 rounded-xl border border-line bg-surface p-3 shadow-lg animate-rise">
              <Icon className={cx("mt-0.5 h-4 w-4 shrink-0", t.tone === "ok" ? "text-ok" : t.tone === "danger" ? "text-danger" : "text-accent")} aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="text-[13px] font-semibold">{t.title}</p>
                {t.description && <p className="text-[12px] text-muted">{t.description}</p>}
              </div>
              <IconButton
                label="Dismiss"
                className="h-6 w-6"
                icon={<X className="h-3.5 w-3.5" />}
                onClick={() => setToasts((ts) => ts.filter((x) => x.id !== t.id))}
              />
            </div>
          );
        })}
      </div>
    </FeedbackCtx.Provider>
  );
}
