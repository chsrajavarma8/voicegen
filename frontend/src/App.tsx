import { Component, createContext, useCallback, useContext, useEffect, useRef, useState, type ErrorInfo, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { AlertOctagon, Flag as FlagIcon, Home as HomeIcon, LifeBuoy, Settings as SettingsIcon, SlidersHorizontal } from "lucide-react";
import { api, flushClientErrors, reportClientError, toErrorInfo, type AppConfig, type AppErrorInfo, type UserSettings } from "./api";
import { ErrorCard, FeedbackProvider, Spinner, cx } from "./components/ui";
import Home from "./pages/Home";
import VoiceStudio from "./pages/VoiceStudio";
import Flags from "./pages/Flags";
import Errors from "./pages/Errors";
import Settings from "./pages/Settings";
import Help from "./pages/Help";

interface AppState {
  config: AppConfig;
  settings: UserSettings;
  saveSettings: (s: UserSettings) => Promise<void>;
  voicesVersion: number;
  voicesChanged: () => void;
  errorsVersion: number;
  errorsChanged: () => void;
}
const Ctx = createContext<AppState | null>(null);
export const useApp = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error("useApp outside provider");
  return c;
};

const NAV = [
  { to: "/", label: "Home", icon: HomeIcon },
  { to: "/studio", label: "Voice Studio", icon: SlidersHorizontal },
  { to: "/flags", label: "Flags", icon: FlagIcon },
  { to: "/errors", label: "Errors", icon: AlertOctagon },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
  { to: "/help", label: "Help", icon: LifeBuoy },
];

// Script errors anywhere in the window go to the central error log.
window.addEventListener("error", (e) => reportClientError(e.error ?? e.message, `window: ${location.pathname}`));
window.addEventListener("unhandledrejection", (e) => {
  const r = e.reason as { info?: unknown } | undefined;
  if (r && typeof r === "object" && "info" in r) return; // API errors are already recorded by the engine
  reportClientError(e.reason, `promise: ${location.pathname}`);
});

/** Keeps one broken page from blanking the whole window; the error is recorded and can be retried. */
class PageBoundary extends Component<{ children: ReactNode; path: string }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    reportClientError(Object.assign(error, { stack: `${error.stack ?? ""}\nComponent stack:${info.componentStack ?? ""}` }), `page: ${this.props.path}`);
  }
  componentDidUpdate(prev: { path: string }) {
    if (prev.path !== this.props.path && this.state.error) this.setState({ error: null });
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="max-w-xl">
        <ErrorCard
          error={{
            ...toErrorInfo(this.state.error),
            title: "This page could not be shown",
            category_label: "Interface",
            reason: "A programming error occurred while drawing the page. Your voices, history and settings are not affected.",
            solution: "Press Try again, or open another section. The error was added to Errors.",
          }}
          onRetry={() => this.setState({ error: null })}
        />
      </div>
    );
  }
}

export function applyTheme(theme: string, reduceMotion = false) {
  const dark = theme === "dark" || (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
  document.documentElement.classList.toggle("reduce-motion", reduceMotion);
}

function Logo() {
  return (
    <svg aria-hidden viewBox="0 0 32 32" className="h-8 w-8 shrink-0">
      <rect width="32" height="32" rx="9" className="fill-accent" />
      <path d="M8 17v-2M12 21v-10M16 24V8M20 20v-8M24 17v-2" stroke="white" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [settings, setSettingsState] = useState<UserSettings | null>(null);
  const [error, setError] = useState<AppErrorInfo | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [voicesVersion, setVoicesVersion] = useState(0);
  const [errorsVersion, setErrorsVersion] = useState(0);
  const [newErrors, setNewErrors] = useState(0);
  const location = useLocation();
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    let cancelled = false;
    let tries = 0;
    const load = async () => {
      try {
        const [c, s] = await Promise.all([api.config(), api.settings()]);
        if (cancelled) return;
        setConfig(c);
        setSettingsState(s);
        applyTheme(s.theme, s.reduce_motion);
        setError(null);
        flushClientErrors();
      } catch (e) {
        if (cancelled) return;
        if (++tries < 40)
          setTimeout(load, 500); // the engine may still be starting
        else setError(toErrorInfo(e));
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  useEffect(() => {
    if (!settings || settings.theme !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = () => applyTheme("system", settings.reduce_motion);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [settings]);

  useEffect(() => {
    main.current?.scrollTo({ top: 0 });
  }, [location.pathname]);

  const saveSettings = useCallback(async (s: UserSettings) => {
    const saved = await api.saveSettings(s);
    setSettingsState(saved);
    applyTheme(saved.theme, saved.reduce_motion);
  }, []);
  const voicesChanged = useCallback(() => setVoicesVersion((v) => v + 1), []);
  const errorsChanged = useCallback(() => setErrorsVersion((v) => v + 1), []);

  // badge: errors recorded since the Errors section was last opened (checked every 15 s and on navigation)
  useEffect(() => {
    if (!config) return;
    let stop = false;
    const tick = async () => {
      if (location.pathname === "/errors") {
        setNewErrors(0);
        return;
      }
      try {
        const seen = localStorage.getItem("voicegen.errorsSeenAt") ?? "";
        const rows = await api.errors({ limit: 100 });
        if (!stop) setNewErrors(rows.filter((r) => !seen || new Date(r.last_seen) > new Date(seen)).length);
      } catch {
        /* engine busy or restarting */
      }
    };
    tick();
    const id = setInterval(tick, 15_000);
    return () => {
      stop = true;
      clearInterval(id);
    };
  }, [config, location.pathname, errorsVersion]);

  if (!config || !settings) {
    return (
      <div className="flex h-full items-center justify-center p-6">
        {error ? (
          <div className="w-full max-w-xl">
            <ErrorCard
              error={error}
              onRetry={() => {
                setError(null);
                setAttempt((a) => a + 1);
              }}
            />
          </div>
        ) : (
          <div className="flex flex-col items-center gap-4">
            <Logo />
            <Spinner label="Starting the speech engine…" />
          </div>
        )}
      </div>
    );
  }

  return (
    <Ctx.Provider value={{ config, settings, saveSettings, voicesVersion, voicesChanged, errorsVersion, errorsChanged }}>
      <FeedbackProvider>
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[120] focus:rounded-lg focus:bg-surface focus:p-2">
          Skip to content
        </a>
        <div className="flex h-full">
          <aside className="flex w-[64px] shrink-0 flex-col border-r border-line bg-surface md:w-[216px]">
            <div className="flex h-16 items-center gap-2.5 px-4">
              <Logo />
              <div className="hidden min-w-0 md:block">
                <div className="font-[family-name:var(--font-display)] text-[17px] font-semibold leading-none">VoiceGen</div>
                <div className="mt-1 text-[11px] text-faint">Offline text to speech</div>
              </div>
            </div>
            <nav aria-label="Main" className="flex-1 px-2.5 py-2">
              <ul className="space-y-0.5">
                {NAV.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <NavLink
                      to={to}
                      end={to === "/"}
                      title={label}
                      className={({ isActive }) =>
                        cx(
                          "group relative flex h-10 items-center gap-3 rounded-lg px-3 text-[14px] font-semibold transition-colors",
                          isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-sunken hover:text-ink",
                        )
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {isActive && <span aria-hidden className="absolute -left-2.5 top-2 bottom-2 w-1 rounded-r bg-accent" />}
                          <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
                          <span className="hidden md:inline">{label}</span>
                          {to === "/errors" && newErrors > 0 && (
                            <span
                              className="absolute right-1.5 top-1 grid h-[18px] min-w-[18px] place-items-center rounded-full bg-danger px-1 text-[11px] font-bold text-white md:static md:ml-auto"
                              aria-label={`${newErrors} new error${newErrors === 1 ? "" : "s"}`}
                            >
                              {newErrors > 99 ? "99+" : newErrors}
                            </span>
                          )}
                        </>
                      )}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </nav>
            <div className="hidden border-t border-line px-4 py-3 text-[12px] text-faint md:block">
              <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-ok align-middle" aria-hidden />
              Engine ready · V{config.version}
            </div>
          </aside>
          <main id="main" ref={main} className="scroll-area min-w-0 flex-1" tabIndex={-1}>
            {config.web_mode && (
              <div role="status" className="bg-warn-soft px-6 py-2 text-center text-[13px] text-warn">
                Web mode: text is limited to {config.max_text_chars.toLocaleString()} characters and changes (voices, settings, downloads) are disabled.
              </div>
            )}
            <div className="mx-auto w-full max-w-[1180px] px-5 py-7 md:px-8">
              <PageBoundary path={location.pathname}>
                <Routes>
                  <Route path="/" element={<Home />} />
                  <Route path="/studio" element={<VoiceStudio />} />
                  <Route path="/flags" element={<Flags />} />
                  <Route path="/errors" element={<Errors />} />
                  <Route path="/settings" element={<Settings />} />
                  <Route path="/help" element={<Help />} />
                  <Route path="/about" element={<Navigate to="/help?tab=about" replace />} />
                  <Route path="*" element={<NotFound />} />
                </Routes>
              </PageBoundary>
            </div>
          </main>
        </div>
      </FeedbackProvider>
    </Ctx.Provider>
  );
}

function NotFound(): ReactNode {
  return (
    <div className="space-y-3">
      <p className="text-muted">This page does not exist. Use the menu on the left.</p>
      <NavLink to="/" className="inline-flex h-8 items-center rounded-lg border border-line bg-surface px-3 text-[13px] font-semibold hover:bg-sunken">
        Go to Home
      </NavLink>
    </div>
  );
}
