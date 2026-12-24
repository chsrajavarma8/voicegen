import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ExternalLink, FolderGit2, FolderOpen, Globe, LifeBuoy, Mail, Phone, Search, Stethoscope } from "lucide-react";
import { desktop } from "../api";
import { useApp } from "../App";
import { Badge, Button, EmptyState, PageHeader, SectionTitle, Segmented, useFeedback } from "../components/ui";

const REPO = "https://github.com/chsrajavarma8/voicegen";
const RELEASE = `${REPO}/releases/tag/v1.0.0`;
type Tab = "setup" | "troubleshooting" | "about";
type OS = "windows" | "linux";

export function A({ href, children }: { href: string; children: ReactNode }) {
  const external = /^https?:/.test(href);
  return (
    <a
      href={href}
      target={external ? "_blank" : undefined}
      rel="noreferrer"
      onClick={(e) => {
        const b = desktop();
        if (b && external) {
          e.preventDefault();
          b.openExternal(href);
        }
      }}
      className="inline-flex items-center gap-1 font-semibold text-accent underline-offset-2 hover:underline"
    >
      {children}
      {external && <ExternalLink className="h-3 w-3" aria-hidden />}
    </a>
  );
}

function Code({ children }: { children: string }) {
  return <code className="rounded bg-sunken px-1.5 py-0.5 font-mono text-[12.5px] break-all">{children}</code>;
}

function Steps({ steps }: { steps: ReactNode[] }) {
  return (
    <ol className="space-y-1.5 text-[14px] leading-relaxed">
      {steps.map((st, i) => (
        <li key={i} className="flex gap-2.5">
          <span aria-hidden className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-accent-soft text-[11px] font-semibold text-accent">
            {i + 1}
          </span>
          <span className="min-w-0">{st}</span>
        </li>
      ))}
    </ol>
  );
}

function Card({ id, title, children, aside }: { id: string; title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="panel p-5" aria-labelledby={id}>
      <SectionTitle id={id} aside={aside}>
        {title}
      </SectionTitle>
      {children}
    </section>
  );
}

export const PATHS: Record<OS, { data: string; audio: string; logs: string; app: string }> = {
  windows: { data: "%APPDATA%\\VoiceGen", audio: "Documents\\VoiceGen", logs: "%APPDATA%\\VoiceGen\\logs", app: "%LOCALAPPDATA%\\Programs\\VoiceGen" },
  linux: { data: "~/.config/VoiceGen", audio: "~/Documents/VoiceGen", logs: "~/.config/VoiceGen/logs", app: "/opt/VoiceGen (DEB) or the .AppImage file" },
};

export default function Help() {
  const { config } = useApp();
  const [params, setParams] = useSearchParams();
  const tab = (["setup", "troubleshooting", "about"].includes(params.get("tab") ?? "") ? params.get("tab") : "setup") as Tab;
  const [os, setOs] = useState<OS>(config.platform === "linux" ? "linux" : "windows");
  return (
    <div className="max-w-4xl">
      <PageHeader title="Help" description="Installation, first-time setup, voices, troubleshooting and information about VoiceGen." />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label="Help section"
          value={tab}
          onChange={(v) => setParams({ tab: v }, { replace: true })}
          options={[
            { value: "setup", label: "Setup" },
            { value: "troubleshooting", label: "Troubleshooting" },
            { value: "about", label: "About" },
          ]}
        />
        {tab !== "about" && (
          <Segmented
            label="Operating system"
            value={os}
            onChange={setOs}
            options={[
              { value: "windows", label: "Windows" },
              { value: "linux", label: "Ubuntu" },
            ]}
          />
        )}
      </div>
      {tab === "setup" && <Setup os={os} />}
      {tab === "troubleshooting" && <Troubleshooting os={os} />}
      {tab === "about" && <About />}
    </div>
  );
}

// ================================================================ Setup
function Setup({ os }: { os: OS }) {
  const p = PATHS[os];
  return (
    <div className="space-y-4">
      <Card id="req-h" title="System requirements">
        <dl className="grid gap-x-6 gap-y-2 text-[14px] sm:grid-cols-[170px_1fr]">
          <dt className="text-muted">Operating system</dt>
          <dd>Windows 10 or 11 (64-bit), or Ubuntu 22.04 LTS / 24.04 LTS (64-bit, x86-64)</dd>
          <dt className="text-muted">Processor</dt>
          <dd>Any 64-bit x86 CPU from the last ten years. Speech is generated on the CPU, faster than real time on most computers.</dd>
          <dt className="text-muted">Memory</dt>
          <dd>4 GB RAM minimum, 8 GB recommended</dd>
          <dt className="text-muted">Disk</dt>
          <dd>About 1.6 GB for the app with its included voices, plus 60–80 MB per downloaded voice</dd>
          <dt className="text-muted">Graphics card</dt>
          <dd>Not needed and not used</dd>
          <dt className="text-muted">Internet</dt>
          <dd>Only to download VoiceGen and optional extra voices. Speech generation works fully offline.</dd>
          <dt className="text-muted">Other software</dt>
          <dd>None. Python, Node.js, a browser or a terminal are not needed: everything ships inside the installer.</dd>
        </dl>
      </Card>

      <Card id="install-h" title={os === "windows" ? "Install on Windows" : "Install on Ubuntu"}>
        {os === "windows" ? (
          <Steps
            steps={[
              <>
                Download <b>VoiceGen-Setup-1.0.0.exe</b> from the official <A href={RELEASE}>V1.0.0 release</A> on GitHub.
              </>,
              <>
                Optional: verify the download. In PowerShell run <Code>Get-FileHash .\VoiceGen-Setup-1.0.0.exe</Code> and compare with <b>SHA256SUMS.txt</b>{" "}
                from the release.
              </>,
              <>
                Run the installer. If Windows shows “Windows protected your PC”, choose <b>More info → Run anyway</b> (the installer is not code-signed yet).
              </>,
              <>
                Install <b>for the current user</b>: no administrator rights are needed. The installer creates a desktop shortcut and a Start menu entry and
                opens VoiceGen when it finishes.
              </>,
            ]}
          />
        ) : (
          <>
            <p className="mb-2 text-[14px]">
              Two packages are offered on the <A href={RELEASE}>V1.0.0 release</A>. Use the DEB package unless you cannot install software system-wide.
            </p>
            <h3 className="mb-1.5 mt-3 text-[14px] font-semibold">DEB package (recommended)</h3>
            <Steps
              steps={[
                <>
                  Download <b>voicegen_1.0.0_amd64.deb</b> and <b>SHA256SUMS.txt</b>.
                </>,
                <>
                  Optional: verify it with <Code>sha256sum -c SHA256SUMS.txt --ignore-missing</Code>
                </>,
                <>
                  Install it with <Code>sudo apt install ./voicegen_1.0.0_amd64.deb</Code> (apt installs the few system libraries it needs), or double-click the
                  file and choose <b>Install</b>.
                </>,
                <>
                  Open VoiceGen from the application menu (press the Super key and type <b>VoiceGen</b>).
                </>,
              ]}
            />
            <h3 className="mb-1.5 mt-4 text-[14px] font-semibold">AppImage (portable, no installation)</h3>
            <Steps
              steps={[
                <>
                  Download <b>VoiceGen-1.0.0-x86_64.AppImage</b>.
                </>,
                <>
                  AppImages need FUSE 2: <Code>sudo apt install libfuse2t64</Code> on Ubuntu 24.04, <Code>sudo apt install libfuse2</Code> on 22.04.
                </>,
                <>
                  Make it executable: right-click → Properties → <b>Executable as Program</b>, or <Code>chmod +x VoiceGen-1.0.0-x86_64.AppImage</Code>.
                </>,
                <>Double-click it to start VoiceGen. It does not add a menu entry by itself.</>,
              ]}
            />
          </>
        )}
      </Card>

      <Card id="first-h" title="First-time setup">
        <Steps
          steps={[
            <>
              The first start can take up to a minute{os === "windows" ? " while Windows scans the new files" : ""}. Later starts take a few seconds. Only one
              VoiceGen window opens at a time.
            </>,
            <>
              Open{" "}
              <Link className="font-semibold text-accent hover:underline" to="/settings">
                Settings
              </Link>{" "}
              and choose your <b>default language and voice</b>, speed, pitch, volume, pauses and the audio formats (MP3, WAV, FLAC) to save. Theme and motion
              settings apply immediately.
            </>,
            <>
              Open{" "}
              <Link className="font-semibold text-accent hover:underline" to="/errors">
                Errors
              </Link>{" "}
              and press <b>Run checks</b> once. Every check should pass; if not, each result explains what to do.
            </>,
            <>
              On{" "}
              <Link className="font-semibold text-accent hover:underline" to="/">
                Home
              </Link>
              , type some text and press <b>Generate speech</b> (<kbd>Ctrl</kbd> + <kbd>Enter</kbd>).
            </>,
          ]}
        />
      </Card>

      <Card id="voices-h" title="Voices and downloads">
        <p className="mb-3 text-[14px]">
          The installer includes 10 Telugu voices and 7 English voices (six American, one British). 189 more voices in 58 languages can be downloaded from the
          official Piper voice collection.
        </p>
        <Steps
          steps={[
            <>
              Open{" "}
              <Link className="font-semibold text-accent hover:underline" to="/flags">
                Flags
              </Link>{" "}
              and search for a language by name, native name or code (for example “Hindi”, “日本語” or “ja”).
            </>,
            <>
              Open the language, read the voice’s <b>licence</b> (some voices are for non-commercial use only) and press <b>Download</b>. Files are checked
              against their published MD5 checksum.
            </>,
            <>
              Press <b>Use on Home</b>. Downloaded voices are stored in <Code>{`${p.data}${os === "windows" ? "\\" : "/"}models`}</Code> and work offline.
            </>,
            <>
              To remove a voice, open its language in Flags and press <b>Remove</b>.
            </>,
          ]}
        />
        <p className="hint mt-3">
          Downloads come from huggingface.co/rhasspy/piper-voices. If your network blocks that site, voice downloads fail but everything else keeps working.
        </p>
      </Card>

      <Card id="use-h" title="Everyday use">
        <div className="grid gap-x-8 gap-y-5 md:grid-cols-2">
          <div>
            <h3 className="mb-2 text-[14px] font-semibold">Make speech</h3>
            <Steps
              steps={[
                <>
                  On <b>Home</b>, choose a language and a voice; <b>Hear voice</b> plays a sample.
                </>,
                <>Type or paste text (up to 20,000 characters). A blank line makes a paragraph pause.</>,
                <>
                  Press <b>Generate speech</b>, then play the result or download MP3, WAV or FLAC.
                </>,
                <>
                  <b>History</b> below the workspace keeps every result: search, play, download, reuse or delete.
                </>,
                <>
                  Many scripts at once: put the <code>.txt</code> files (UTF-8) in a folder, zip it, switch Home to <b>Zip of scripts</b>, choose the zip and
                  press <b>Convert</b>. <b>Download all</b> gives one zip of audio files with the same names.
                </>,
              ]}
            />
          </div>
          <div>
            <h3 className="mb-2 text-[14px] font-semibold">Your own voices</h3>
            <Steps
              steps={[
                <>
                  In <b>Voice Studio</b> press <b>New voice</b> and pick a base voice.
                </>,
                <>
                  Adjust pitch, speed, depth, tone, expression, pauses and pronunciation; press <b>Preview</b>.
                </>,
                <>
                  Press <b>Create voice</b>. It is saved permanently and appears in the Home voice list. Rename, duplicate, edit or delete it any time.
                </>,
              ]}
            />
          </div>
          <div>
            <h3 className="mb-2 text-[14px] font-semibold">Keyboard shortcuts</h3>
            <dl className="space-y-1.5 text-[14px]">
              <div className="flex justify-between gap-3">
                <dt>Generate speech</dt>
                <dd>
                  <kbd>Ctrl</kbd> + <kbd>Enter</kbd>
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt>Open a list and search it</dt>
                <dd>
                  <kbd>Enter</kbd>, then type
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt>Move between controls</dt>
                <dd>
                  <kbd>Tab</kbd>
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt>Close a list or dialog</dt>
                <dd>
                  <kbd>Esc</kbd>
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </Card>

      <FilesCard os={os} />

      <Card id="update-h" title="Update and uninstall">
        {os === "windows" ? (
          <ul className="space-y-2 text-[14px]">
            <li>
              <b>Update:</b> run the installer of a newer release; your voices, history and settings are kept.
            </li>
            <li>
              <b>Uninstall:</b> Settings → Apps → Installed apps → VoiceGen → Uninstall (or Start menu → VoiceGen → right-click → Uninstall). The program,
              shortcuts and Start menu entry are removed.
            </li>
            <li>
              Your own data is deliberately kept: delete <Code>{p.data}</Code> and <Code>{p.audio}</Code> to remove everything.
            </li>
          </ul>
        ) : (
          <ul className="space-y-2 text-[14px]">
            <li>
              <b>Update (DEB):</b> install the newer package with <Code>sudo apt install ./voicegen_&lt;version&gt;_amd64.deb</Code>; data is kept.{" "}
              <b>AppImage:</b> replace the file.
            </li>
            <li>
              <b>Uninstall (DEB):</b> <Code>sudo apt remove voicegen</Code> removes the program and its menu entry. <b>AppImage:</b> delete the file.
            </li>
            <li>
              Your own data is deliberately kept: delete <Code>{p.data}</Code>, <Code>~/.cache/VoiceGen</Code> and <Code>{p.audio}</Code> to remove everything.
            </li>
          </ul>
        )}
      </Card>
    </div>
  );
}

function FilesCard({ os }: { os: OS }) {
  const { config } = useApp();
  const bridge = desktop();
  const { toast } = useFeedback();
  const p = PATHS[os];
  const here = (config.platform === "linux" ? "linux" : "windows") === os;
  const rows: { which: "outputs" | "data" | "logs"; label: string; path: string }[] = [
    { which: "outputs", label: "Generated audio", path: p.audio },
    { which: "data", label: "Custom voices, downloaded voices, history and settings", path: p.data },
    { which: "logs", label: "Log files (never contain your text, passwords or tokens)", path: p.logs },
  ];
  return (
    <Card id="files-h" title="Where your files are">
      <div className="divide-y divide-line">
        {rows.map((r) => (
          <div key={r.which} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div className="min-w-0">
              <p className="text-[14px] font-semibold">{r.label}</p>
              <p className="truncate font-mono text-[12.5px] text-muted">{r.path}</p>
            </div>
            {bridge && here && (
              <Button
                size="sm"
                icon={<FolderOpen className="h-4 w-4" />}
                onClick={() => bridge.openFolder(r.which).catch(() => toast({ tone: "danger", title: "That folder could not be opened" }))}
              >
                Open
              </Button>
            )}
          </div>
        ))}
        <div className="py-2">
          <p className="text-[14px] font-semibold">Program files</p>
          <p className="font-mono text-[12.5px] text-muted">{p.app}</p>
        </div>
      </div>
      <p className="hint mt-2">
        Everything stays on this computer. VoiceGen has no account, sends no telemetry and contacts the internet only when you download a voice or open a link.
      </p>
    </Card>
  );
}

// ================================================================ Troubleshooting
interface Problem {
  title: string;
  os?: OS;
  keywords: string;
  cause: ReactNode;
  fix: ReactNode;
}

const PROBLEMS: Problem[] = [
  {
    title: "A zip of scripts is refused, or some scripts are skipped",
    keywords: "batch zip scripts txt skipped utf-8 encoding empty too long",
    cause:
      "Only .txt and .md files are read. A script is skipped when it is empty, not saved as UTF-8, or longer than 20,000 characters; the whole zip is refused when it is damaged, has no scripts, or holds more than 200 scripts or 50 MB of text.",
    fix: (
      <>
        Open the skipped file in a text editor and save it with <b>UTF-8</b> encoding (Notepad: <b>Save as → Encoding: UTF-8</b>), split very long scripts into
        several files, then zip the folder again. The reason for each script is shown next to it.
      </>
    ),
  },
  {
    title: "“Windows protected your PC” when running the installer",
    os: "windows",
    keywords: "smartscreen unknown publisher blocked",
    cause: "The installer is not code-signed yet, so Microsoft SmartScreen does not recognise the publisher.",
    fix: (
      <>
        Check that you downloaded it from the official <A href={RELEASE}>GitHub release</A> (and optionally compare its SHA-256), then choose{" "}
        <b>More info → Run anyway</b>.
      </>
    ),
  },
  {
    title: "Antivirus quarantined voicegen-engine.exe, or the engine is missing",
    os: "windows",
    keywords: "defender virus quarantine ENGINE_MISSING",
    cause: "Some security tools flag new, unsigned programs that start a local server.",
    fix: (
      <>
        Restore the file from quarantine and add an exclusion for <Code>%LOCALAPPDATA%\Programs\VoiceGen</Code>, or reinstall VoiceGen.
      </>
    ),
  },
  {
    title: "Stuck on “Starting the speech engine…” or “The speech engine did not start”",
    keywords: "ENGINE_TIMEOUT ENGINE_EXITED BACKEND_UNREACHABLE slow start firewall",
    cause:
      "The first start after installing is slow while the system scans new files; a firewall may block connections to 127.0.0.1 (this computer only); or a file is damaged.",
    fix: (
      <>
        Wait up to two minutes and press <b>Try again</b>. Allow VoiceGen in your firewall. If it still fails, press <b>Copy details</b> on the error window and
        reinstall VoiceGen.
      </>
    ),
  },
  {
    title: "The AppImage does not start",
    os: "linux",
    keywords: "fuse libfuse2 appimage permission executable",
    cause: "FUSE 2 is missing (Ubuntu 22.04 and later do not install it by default) or the file is not marked executable.",
    fix: (
      <>
        Run <Code>sudo apt install libfuse2t64</Code> (24.04) or <Code>sudo apt install libfuse2</Code> (22.04), then{" "}
        <Code>chmod +x VoiceGen-1.0.0-x86_64.AppImage</Code>. Starting it from a terminal shows the reason if it still fails. The DEB package avoids FUSE
        entirely.
      </>
    ),
  },
  {
    title: "“The SUID sandbox helper binary was found, but is not configured correctly”",
    os: "linux",
    keywords: "sandbox apparmor userns chrome-sandbox",
    cause: "Ubuntu 24.04 restricts unprivileged user namespaces, which the Electron sandbox uses. This affects AppImages.",
    fix: (
      <>
        Use the DEB package, which installs the sandbox helper and an AppArmor profile correctly. For the AppImage, see the Ubuntu section of TROUBLESHOOTING.md
        in the repository.
      </>
    ),
  },
  {
    title: "Nothing is heard when playing audio",
    keywords: "no sound silent speaker headphones audio device",
    cause: "The wrong output device is selected, the volume is muted, or another program uses the device exclusively.",
    fix: (
      <>
        Run the checks in{" "}
        <Link className="font-semibold text-accent hover:underline" to="/errors">
          Errors
        </Link>{" "}
        (the Audio playback check lists output devices). Check the system volume and output device. The files in the audio folder can also be played with any
        media player.
      </>
    ),
  },
  {
    title: "“This text cannot be read by the selected voice”",
    keywords: "TEXT_UNSUPPORTED script garbled wrong language",
    cause: "The text is written in a script the voice was not trained on (for example Hindi text with an English voice).",
    fix: "Choose the language that matches the text, or remove the characters the voice cannot read. Mixed English words in Telugu text are handled automatically.",
  },
  {
    title: "My language is not in the Home language list",
    keywords: "missing language download flags",
    cause: "Home only lists languages with at least one installed voice.",
    fix: (
      <>
        Download a voice for it in{" "}
        <Link className="font-semibold text-accent hover:underline" to="/flags">
          Flags
        </Link>
        .
      </>
    ),
  },
  {
    title: "A voice download fails or stops",
    keywords: "download network proxy NETWORK_FAILED CHECKSUM_FAILED disk",
    cause: "No internet connection, a proxy or firewall blocks huggingface.co, the disk is full, or the file arrived damaged (checksum mismatch).",
    fix: "Check the connection and free disk space, then press Download again; partial files are resumed or replaced automatically. Already installed voices keep working offline.",
  },
  {
    title: "A voice sounds wrong or the model is reported as damaged",
    keywords: "MODEL_LOAD_FAILED MODEL_MISSING damaged corrupt model",
    cause: "A model file was changed, truncated or removed.",
    fix: (
      <>
        Run the checks in <b>Errors</b>. For a downloaded voice, remove it in Flags and download it again; for an included voice, reinstall VoiceGen.
      </>
    ),
  },
  {
    title: "Audio cannot be saved",
    keywords: "STORAGE_PERMISSION EXPORT_PERMISSION permission denied controlled folder access read-only documents",
    cause: "The audio folder is read-only, the disk is full, or (Windows) Controlled folder access blocks programs from writing to Documents.",
    fix: (
      <>
        Windows: Windows Security → Virus &amp; threat protection → Ransomware protection → Allow an app → add VoiceGen. Ubuntu: make sure you own{" "}
        <Code>~/Documents/VoiceGen</Code>. The Folder permissions check in Errors shows which folder fails.
      </>
    ),
  },
  {
    title: "Generation is slow",
    keywords: "slow performance cpu",
    cause: "Very long texts, an older CPU, or other heavy programs running at the same time.",
    fix: "Close heavy programs and split long texts. Generation runs on the CPU only; a graphics card does not speed it up.",
  },
  {
    title: "A custom voice says its base voice is missing",
    keywords: "base voice missing custom VOICE_NOT_FOUND",
    cause: "The downloaded voice it was built on was removed.",
    fix: "Download that voice again in Flags, or edit the custom voice in Voice Studio and choose another base voice.",
  },
  {
    title: "Settings were not saved or look wrong",
    keywords: "settings reset config",
    cause: "The settings file was damaged or edited by hand.",
    fix: "Open Settings and press Reset settings. The Saved settings check in Errors confirms the file is valid.",
  },
  {
    title: "Reporting a problem",
    keywords: "bug report issue github copy details",
    cause: "Something is not covered here.",
    fix: (
      <>
        Open <b>Errors</b>, expand the error and press <b>Copy error details</b> (and <b>Copy results</b> after running the checks). Paste it into a new issue
        on <A href={`${REPO}/issues`}>GitHub Issues</A>. Reports contain no text you typed and no personal folder names.
      </>
    ),
  },
];

function Troubleshooting({ os }: { os: OS }) {
  const [q, setQ] = useState("");
  const list = useMemo(() => {
    const t = q.trim().toLowerCase();
    return PROBLEMS.filter((p) => (!p.os || p.os === os) && (!t || `${p.title} ${p.keywords}`.toLowerCase().includes(t)));
  }, [q, os]);
  return (
    <div className="space-y-4">
      <div className="panel flex flex-wrap items-center gap-4 p-5">
        <Stethoscope className="h-8 w-8 shrink-0 text-accent" aria-hidden />
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-semibold">Start with the automatic checks</p>
          <p className="text-[13px] text-muted">
            The Errors section tests the engine, voices, components, folders, settings and audio devices, and lists every recorded error with a solution.
          </p>
        </div>
        <Link
          to="/errors"
          className="inline-flex h-9 items-center gap-2 rounded-lg bg-accent px-4 text-[14px] font-semibold text-white hover:bg-accent-strong dark:text-[#0d1330]"
        >
          Open Errors
        </Link>
      </div>
      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-faint" aria-hidden />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search problems, e.g. “sound” or an error code"
          aria-label="Search problems"
          className="field h-9 pl-8"
        />
      </div>
      {list.length === 0 ? (
        <EmptyState icon={<LifeBuoy className="h-5 w-5" />} title="No matching problem">
          Try other words, or run the checks in Errors.
        </EmptyState>
      ) : (
        <div className="space-y-2">
          {list.map((p) => (
            <details key={p.title} className="panel group p-0">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-5 py-3.5 text-[14px] font-semibold hover:bg-sunken">
                <span>{p.title}</span>
                {p.os && <Badge>{p.os === "windows" ? "Windows" : "Ubuntu"}</Badge>}
              </summary>
              <div className="space-y-1.5 border-t border-line px-5 py-3 text-[14px]">
                <p>
                  <span className="font-semibold">Cause: </span>
                  {p.cause}
                </p>
                <p>
                  <span className="font-semibold">Solution: </span>
                  {p.fix}
                </p>
              </div>
            </details>
          ))}
        </div>
      )}
      <p className="hint">
        More detail: <A href={`${REPO}/blob/main/docs/TROUBLESHOOTING.md`}>docs/TROUBLESHOOTING.md</A>.
      </p>
    </div>
  );
}

// ================================================================ About
const FEATURES = [
  "Offline text to speech: text and audio never leave this computer",
  "Telugu and English included; 189 voices in 58 languages as free downloads in Flags",
  "Voice Studio: your own saved voices with pitch, speed, depth, tone, expression, pauses and pronunciation",
  "Numbers, dates, times and currency read as words; long text split into natural sentences",
  "MP3, WAV and FLAC export with loudness levelling and clipping protection",
  "History on Home with search, playback, download and reuse",
  "Central error log with causes, solutions and one-click diagnostic checks",
];

const CAPABILITIES: [string, string, string][] = [
  ["Speed", "Model parameter", "Piper’s length scale, calibrated so 1.5× is really 1.5× as fast."],
  ["Expression, rhythm variation", "Model parameters", "Piper’s noise scale and duration noise: more or less lively delivery, same speaker."],
  [
    "Speaker blending",
    "Model feature",
    "Mixes speaker identities inside multi-speaker models (for example the six US English speakers). Not available for single-speaker voices.",
  ],
  [
    "Pitch, depth, warmth, brightness",
    "Audio processing",
    "Pitch shifting, a resonance (vocal-tract size) shift and tone EQ applied around synthesis. Large changes sound less natural.",
  ],
  [
    "Pauses, pronunciation, volume",
    "Text and audio processing",
    "Sentence/paragraph/comma pauses, word replacements, digit mode, spelled-out abbreviations, loudness.",
  ],
  [
    "Voice cloning or training",
    "Not offered",
    "VoiceGen does not clone a person’s voice from a recording and does not train models. Custom voices are settings on top of the included voices.",
  ],
];

const STACK: [string, string][] = [
  ["Speech engine", "Piper (VITS neural TTS) on ONNX Runtime, CPU only; espeak-ng, OpenJTalk, TLTK and g2pW text processors"],
  ["Audio", "NumPy, SciPy, librosa, soundfile (libsndfile with LAME for MP3)"],
  ["Backend", "Python 3.12, FastAPI, Uvicorn, SQLite — bundled with PyInstaller, listening on 127.0.0.1 only"],
  ["Interface", "React 19, TypeScript, Tailwind CSS 4, Vite"],
  ["Desktop", "Electron; NSIS installer for Windows, DEB and AppImage for Ubuntu (electron-builder)"],
];

const ACK: [string, string, string][] = [
  ["Piper TTS", "GPL-3.0", "https://github.com/OHF-Voice/piper1-gpl"],
  ["Piper voices", "per voice, shown in Flags", "https://huggingface.co/rhasspy/piper-voices"],
  ["espeak-ng", "GPL-3.0", "https://github.com/espeak-ng/espeak-ng"],
  ["ONNX Runtime", "MIT", "https://github.com/microsoft/onnxruntime"],
  ["FastAPI", "MIT", "https://github.com/fastapi/fastapi"],
  ["librosa", "ISC", "https://github.com/librosa/librosa"],
  ["libsndfile", "LGPL-2.1", "https://github.com/libsndfile/libsndfile"],
  ["React", "MIT", "https://github.com/facebook/react"],
  ["Tailwind CSS", "MIT", "https://github.com/tailwindlabs/tailwindcss"],
  ["Lucide icons", "ISC", "https://github.com/lucide-icons/lucide"],
  ["flag-icons", "MIT", "https://github.com/lipis/flag-icons"],
  ["Electron", "MIT", "https://github.com/electron/electron"],
];

function About() {
  const { config } = useApp();
  return (
    <div className="space-y-4">
      <section className="panel flex flex-wrap items-center gap-5 p-6">
        <svg aria-hidden viewBox="0 0 32 32" className="h-16 w-16 shrink-0">
          <rect width="32" height="32" rx="9" className="fill-accent" />
          <path d="M8 17v-2M12 21v-10M16 24V8M20 20v-8M24 17v-2" stroke="white" strokeWidth="2.6" strokeLinecap="round" />
        </svg>
        <div className="min-w-0 flex-1">
          <h2 className="font-[family-name:var(--font-display)] text-[28px] font-semibold leading-tight">VoiceGen</h2>
          <p className="text-[14px] text-muted">Version V{config.version} · Offline text to speech for Windows and Ubuntu</p>
          <p className="mt-2 max-w-2xl text-[14px]">
            VoiceGen turns text into natural speech entirely on your computer. It speaks Telugu, English, Hindi and many more languages, and lets you design
            your own voices without sending text or audio to any server.
          </p>
        </div>
      </section>

      <div className="grid gap-4 md:grid-cols-2">
        <Card id="dev-h" title="Developer">
          <p className="text-[15px] font-semibold">Chekuri Satyanarayana Raja Varma</p>
          <ul className="mt-3 space-y-2 text-[14px]">
            <li className="flex items-center gap-2">
              <Phone className="h-4 w-4 text-muted" aria-hidden />
              <A href="tel:+917993416574">+91 7993416574</A>
            </li>
            <li className="flex items-center gap-2">
              <Mail className="h-4 w-4 text-muted" aria-hidden />
              <A href="mailto:chsrajavarma@gmail.com">chsrajavarma@gmail.com</A>
            </li>
            <li className="flex items-center gap-2">
              <Globe className="h-4 w-4 text-muted" aria-hidden />
              <A href="https://rajavarma.site">rajavarma.site</A>
            </li>
            <li className="flex items-center gap-2">
              <FolderGit2 className="h-4 w-4 text-muted" aria-hidden />
              <A href={REPO}>github.com/chsrajavarma8/voicegen</A>
            </li>
          </ul>
          <p className="mt-4 text-[13px] text-muted">
            Report problems on <A href={`${REPO}/issues`}>GitHub Issues</A>. Downloads: <A href={`${REPO}/releases`}>Releases</A>.
          </p>
        </Card>
        <Card id="lic-h" title="System and licence">
          <dl className="space-y-2 text-[14px]">
            <div>
              <dt className="text-[12px] text-muted">Supported systems</dt>
              <dd>Windows 10 and 11 (64-bit); Ubuntu 22.04 and 24.04 LTS (64-bit)</dd>
            </div>
            <div>
              <dt className="text-[12px] text-muted">Licence</dt>
              <dd>
                GNU GPL v3.0 or later (it includes Piper TTS and espeak-ng). <A href={`${REPO}/blob/main/LICENSE`}>Read the licence</A>
              </dd>
            </div>
            <div>
              <dt className="text-[12px] text-muted">Voice licences</dt>
              <dd>Each voice has its own licence, shown in Flags. Some are non-commercial only; CC BY voices require credit when you publish audio.</dd>
            </div>
            <div>
              <dt className="text-[12px] text-muted">Privacy</dt>
              <dd>No account, no telemetry, no cloud processing. Logs and error reports never contain your text, passwords or tokens.</dd>
            </div>
          </dl>
        </Card>
      </div>

      <Card id="cap-h" title="What VoiceGen can and cannot do">
        <p className="hint -mt-2 mb-3">Which voice controls are real model features and which are audio effects, so nothing is overstated.</p>
        <dl className="divide-y divide-line text-[14px]">
          {CAPABILITIES.map(([k, kind, v]) => (
            <div key={k} className="grid gap-1 py-2 sm:grid-cols-[200px_1fr]">
              <dt className="font-semibold">
                {k}
                <span className="block text-[12px] font-normal text-muted">{kind}</span>
              </dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card id="feat-h" title="Features">
        <ul className="grid gap-x-6 gap-y-2 text-[14px] sm:grid-cols-2">
          {FEATURES.map((f) => (
            <li key={f} className="flex gap-2">
              <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
              {f}
            </li>
          ))}
        </ul>
      </Card>

      <Card id="stack-h" title="Technology">
        <dl className="divide-y divide-line text-[14px]">
          {STACK.map(([k, v]) => (
            <div key={k} className="grid gap-1 py-2 sm:grid-cols-[160px_1fr]">
              <dt className="text-muted">{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card id="ack-h" title="Third-party software">
        <p className="hint -mt-2 mb-3">
          VoiceGen is built on these open-source projects. Full notices, including every bundled library, are in THIRD_PARTY_LICENSES in the installation folder
          and the repository.
        </p>
        <ul className="grid gap-x-6 gap-y-1.5 text-[14px] sm:grid-cols-2">
          {ACK.map(([n, l, u]) => (
            <li key={n} className="flex items-baseline justify-between gap-3 border-b border-line py-1.5">
              <A href={u}>{n}</A>
              <span className="text-[12px] text-muted">{l}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
