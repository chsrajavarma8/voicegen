import { expect, test, type Page } from "@playwright/test";

// One server with isolated data for the whole file; tests run in order and build on each other.
test.describe.configure({ mode: "serial" });

const errors: string[] = [];
function watch(page: Page) {
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/favicon|status of 4(00|09|22)/.test(m.text())) errors.push(`console: ${m.text()}`);
  });
}

async function pick(page: Page, label: string, option: RegExp | string) {
  await page.getByRole("button", { name: label, exact: true }).click();
  await page.getByRole("option", { name: option }).first().click();
}

async function noHorizontalOverflow(page: Page) {
  const [sw, cw] = await page.evaluate(() => {
    const m = document.querySelector("main")!;
    return [Math.max(document.documentElement.scrollWidth, m.scrollWidth), Math.max(document.documentElement.clientWidth, m.clientWidth)];
  });
  expect(sw).toBeLessThanOrEqual(cw + 1);
}

test.beforeEach(async ({ page }) => watch(page));
test.afterAll(() => expect(errors, errors.join("\n")).toEqual([]));

test("navigation shows all six sections and nothing overflows sideways", async ({ page }) => {
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Main" });
  for (const [name, heading] of [
    ["Voice Studio", "Voice Studio"],
    ["Flags", "Flags"],
    ["Errors", "Errors"],
    ["Settings", "Settings"],
    ["Help", "Help"],
    ["Home", "Home"],
  ]) {
    await nav.getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await noHorizontalOverflow(page);
  }
  await expect(nav.getByRole("link", { name: "History" })).toHaveCount(0);
  await page.setViewportSize({ width: 800, height: 800 });
  for (const path of ["/", "/studio", "/flags", "/errors", "/settings", "/help", "/help?tab=troubleshooting", "/help?tab=about"]) {
    await page.goto(path);
    await page.waitForTimeout(400);
    await noHorizontalOverflow(page);
  }
});

test("Home generates Telugu speech with numbers, plays it and offers downloads", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Text", { exact: true }).fill("నమస్కారం! ఈ రోజు 23-12-2026, సమయం 10:30. ధర ₹1,250 మాత్రమే.");
  await page.getByRole("button", { name: "Generate speech" }).click();
  await expect(page.getByRole("heading", { name: "Your audio" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("link", { name: "Download MP3", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download WAV", exact: true })).toBeVisible();
  const href = await page.getByRole("link", { name: "Download WAV", exact: true }).getAttribute("href");
  const res = await page.request.get(href!);
  expect(res.ok()).toBeTruthy();
  expect((await res.body()).length).toBeGreaterThan(20_000);
  await page.getByText("Show the text as it was read").click();
  await expect(page.getByText(/రెండు వేల ఇరవై ఆరు|ఇరవై మూడు/).first()).toBeVisible();
  // history shows the entry with language and voice
  const row = page.locator("#history-h").locator("xpath=../..").getByRole("listitem").first();
  await expect(row).toContainText("Telugu");
  await expect(row).toContainText("Female Voice 01");
});

test("Home: English voice, adjustments, long text with cancel, validation errors", async ({ page }) => {
  await page.goto("/");
  await pick(page, "Language", /English/);
  await pick(page, "Voice", /English Female 04/);
  await page
    .getByLabel("Text", { exact: true })
    .fill('Dr. Smith paid $42.50 on Jan 5, 2026 — then said: "Wait, what?" The NASA report (page 7) was 3.5% longer.');
  await page.getByLabel("Speed", { exact: true }).fill("1.3");
  await page.getByRole("button", { name: "Generate speech" }).click();
  await expect(page.getByRole("heading", { name: "Your audio" })).toBeVisible({ timeout: 60_000 });
  await page.getByText("Show the text as it was read").click();
  await expect(page.getByText(/forty[- ]two dollars/i)).toBeVisible();

  // long text: progress appears and cancel works
  await page.getByLabel("Text", { exact: true }).fill(Array(200).fill("This is a fairly long sentence that keeps the engine busy for a while.").join(" "));
  await page.getByRole("button", { name: "Generate speech" }).click();
  await expect(page.getByRole("progressbar")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Generation cancelled")).toBeVisible({ timeout: 30_000 });

  // wrong script for the chosen language → structured error with copy button
  await page.getByLabel("Text", { exact: true }).fill("这是中文");
  await page.getByRole("button", { name: "Generate speech" }).click();
  const alert = page.getByRole("alert").filter({ hasText: "Copy error details" });
  await expect(alert).toBeVisible();
  await alert.getByRole("button", { name: "Technical details" }).click();
  await expect(alert.getByText(/Code: /)).toBeVisible();
  await alert.getByRole("button", { name: "Dismiss error" }).click();
  await expect(alert).toHaveCount(0);
});

test("History: search, reuse, play, delete", async ({ page }) => {
  await page.goto("/");
  const search = page.getByLabel("Search history", { exact: true });
  await search.fill("NASA");
  await expect(page.getByText(/NASA report/).first()).toBeVisible();
  await search.fill("zzzz-not-there");
  await expect(page.getByText("No matches")).toBeVisible();
  await search.fill("");
  const items = page.locator("section[aria-labelledby=history-h] li");
  await expect.poll(() => items.count()).toBeGreaterThanOrEqual(2);
  const before = await items.count();
  await items.first().getByRole("button", { name: "Use this text again" }).click();
  await expect(page.getByLabel("Text", { exact: true })).not.toHaveValue("");
  const playable = page.getByRole("button", { name: /^Play History entry/ }).first();
  await playable.click();
  await expect(page.getByRole("button", { name: /^Pause History entry/ }).first()).toBeVisible();
  await page
    .getByRole("button", { name: /^Pause History entry/ })
    .first()
    .click();
  await items.first().getByRole("button", { name: "Delete entry" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("Entry deleted")).toBeVisible();
  await expect(items).toHaveCount(before - 1);
});

// A minimal "stored" zip writer, so the test needs no extra packages.
function makeZip(files: Record<string, string>): Buffer {
  const crcTable = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc32 = (b: Buffer) => {
    let c = 0xffffffff;
    for (const x of b) c = crcTable[(c ^ x) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const locals: Buffer[] = [];
  const centrals: Buffer[] = [];
  let offset = 0;
  for (const [name, text] of Object.entries(files)) {
    const n = Buffer.from(name, "utf8");
    const d = Buffer.from(text, "utf8");
    const crc = crc32(d);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(0x0800, 6); // UTF-8 names
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(d.length, 18);
    local.writeUInt32LE(d.length, 22);
    local.writeUInt16LE(n.length, 26);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(d.length, 20);
    central.writeUInt32LE(d.length, 24);
    central.writeUInt16LE(n.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(local, n, d);
    centrals.push(central, n);
    offset += 30 + n.length + d.length;
  }
  const cd = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(Object.keys(files).length, 8);
  end.writeUInt16LE(Object.keys(files).length, 10);
  end.writeUInt32LE(cd.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, cd, end]);
}

test("Home: zip of scripts converts every script and downloads one zip", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("radio", { name: "Zip of scripts" }).click();
  await expect(page.getByText("Drop a .zip file of scripts here")).toBeVisible();
  const zip = makeZip({
    "story/part1.txt": "నమస్కారం. ఇది మొదటి భాగం.",
    "story/part2.txt": "ఇది రెండవ భాగం.",
    "story/empty.txt": "",
    "story/cover.png": "not an image",
  });
  await page.getByLabel("Zip file of scripts").setInputFiles({ name: "story.zip", mimeType: "application/zip", buffer: zip });
  const list = page.getByRole("list", { name: "Scripts in the zip file" });
  await expect(list.locator("li")).toHaveCount(3);
  await expect(page.getByText("2 of 3 scripts ready")).toBeVisible();
  await expect(page.getByText(/not a text script was ignored: story\/cover.png/)).toBeVisible();
  await expect(list.locator('[data-script="story/empty.txt"]')).toHaveAttribute("data-status", "skipped");

  await page.getByRole("button", { name: "Convert 2 scripts" }).click();
  await expect(page.getByRole("heading", { name: "Batch result" })).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText("2 converted, 1 skipped.", { exact: false })).toBeVisible();
  await expect(list.locator('[data-status="done"]')).toHaveCount(2);

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: /Download all/ }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^VoiceGen-batch-\d{8}-\d{6}(-\d+)?\.zip$/);
  const bytes = await (await import("node:fs/promises")).readFile((await file.path())!);
  const names = bytes.toString("latin1");
  expect(names).toContain("story/part1.mp3");
  expect(names).toContain("story/part2.mp3");
  expect(names).toContain("VoiceGen-batch-report.csv");

  // the converted scripts are in History, and text mode still works
  await expect(page.getByRole("list").filter({ hasText: "ఇది రెండవ భాగం." }).first()).toBeVisible();
  await page.getByRole("button", { name: "New batch" }).click();
  await page.getByRole("radio", { name: "Text" }).click();
  await expect(page.getByLabel("Text", { exact: true })).toBeVisible();
});

test("Voice Studio: create, preview, save, rename, duplicate, use on Home, delete", async ({ page }) => {
  await page.goto("/studio");
  await page.getByRole("button", { name: "New voice" }).first().click();
  await page.getByLabel("Voice name", { exact: true }).fill("Warm Narrator");
  await pick(page, "Start from", /English Male 01/);
  await page.getByRole("radio", { name: "Narration" }).click();
  await page.getByRole("button", { name: "Blend speakers" }).click();
  await page.getByLabel("Pitch", { exact: true }).fill("-2");
  await page.getByLabel("Warmth (bass)", { exact: true }).fill("4");
  await page.getByRole("button", { name: "Add word" }).click();
  await page.getByLabel("Word 1", { exact: true }).fill("VoiceGen");
  await page.getByLabel("Say 1", { exact: true }).fill("voice generator");
  await page.getByLabel("Preview text", { exact: true }).fill("VoiceGen reads this, with a pause, and then continues.");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByRole("button", { name: /Play Voice preview|Pause Voice preview/ })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Create voice" }).click();
  await expect(page.getByText("Voice created")).toBeVisible();
  await expect(page.getByText("All changes saved")).toBeVisible();

  // persistence across reload
  await page.reload();
  await page.getByRole("button", { name: /Warm Narrator/ }).click();
  await expect(page.getByLabel("Voice name", { exact: true })).toHaveValue("Warm Narrator");
  await expect(page.getByLabel("Pitch", { exact: true })).toHaveValue("-2");
  await expect(page.getByLabel("Word 1", { exact: true })).toHaveValue("VoiceGen");

  // edit + save
  await page.getByLabel("Speed", { exact: true }).fill("0.8");
  await expect(page.getByText("Unsaved changes")).toBeVisible();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Voice saved")).toBeVisible();

  // rename
  await page.getByRole("button", { name: "Rename" }).click();
  await page.getByRole("dialog").getByLabel("Name", { exact: true }).fill("Deep Narrator");
  await page.getByRole("dialog").getByRole("button", { name: "Rename" }).click();
  await expect(page.getByText("Voice renamed")).toBeVisible();
  await expect(page.getByLabel("Voice name", { exact: true })).toHaveValue("Deep Narrator");

  // duplicate
  await page.getByRole("button", { name: "Duplicate" }).click();
  await expect(page.getByText("Voice duplicated")).toBeVisible();
  await expect(page.getByRole("button", { name: /Deep Narrator \(copy\)/ })).toBeVisible();

  // use on Home and generate
  await page.getByRole("button", { name: "Use on Home" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Home" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Voice", exact: true })).toContainText("Deep Narrator");
  await expect(page.getByLabel("Speed", { exact: true })).toHaveValue("0.8");
  await page.getByLabel("Text", { exact: true }).fill("VoiceGen custom voice test.");
  await page.getByRole("button", { name: "Generate speech" }).click();
  await expect(page.getByRole("heading", { name: "Your audio" })).toBeVisible({ timeout: 60_000 });
  await page.getByText("Show the text as it was read").click();
  await expect(page.getByText(/voice generator custom voice test/i)).toBeVisible();

  // delete the copy
  await page.goto("/studio");
  await page.getByRole("button", { name: /Deep Narrator \(copy\)/ }).click();
  await page.getByRole("button", { name: "Delete" }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete voice" }).click();
  await expect(page.getByText("Voice deleted")).toBeVisible();
  await expect(page.getByRole("button", { name: /Deep Narrator \(copy\)/ })).toHaveCount(0);

  // unsaved-changes guard
  await page.getByRole("button", { name: /Deep Narrator/ }).click();
  await page.getByLabel("Volume", { exact: true }).fill("1.5");
  await page.getByRole("button", { name: "New voice" }).first().click();
  await expect(page.getByRole("dialog", { name: "Discard unsaved changes?" })).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Revert" }).click();
  await expect(page.getByText("All changes saved")).toBeVisible();

  // recordings tab: hidden in the desktop app (no engine), honest explanation in a source install
  const desktopMode = await page.evaluate(async () => (await (await fetch("/api/config")).json()).desktop);
  if (desktopMode) await expect(page.getByRole("radio", { name: "From recordings" })).toHaveCount(0);
  else {
    await page.getByRole("radio", { name: "From recordings" }).click();
    await expect(page.getByText(/does not include one in the desktop app/)).toBeVisible();
  }
});

test("Flags: search by name and code, open a language", async ({ page }) => {
  await page.goto("/flags");
  const search = page.getByLabel("Search languages", { exact: true });
  await search.fill("te");
  await expect(page.getByRole("button", { name: /^Telugu:/ })).toBeVisible();
  await search.fill("en-GB");
  await expect(page.getByRole("button", { name: /^English:/ })).toBeVisible();
  await search.fill("Deutsch");
  await expect(page.getByRole("button", { name: /^German:/ })).toBeVisible();
  await search.fill("qqqq");
  await expect(page.getByText("No language matches")).toBeVisible();
  await search.fill("");
  await page.getByRole("radio", { name: /Ready/ }).click();
  await expect(page.getByRole("button", { name: /^Telugu:/ })).toBeVisible();
  await page.getByRole("button", { name: /^English:/ }).click();
  const dlg = page.getByRole("dialog");
  await expect(dlg.getByText("en_GB-cori-medium")).toBeVisible();
  await expect(dlg.getByText(/^(Installed|Included)$/).first()).toBeVisible();
  await dlg.getByRole("button", { name: "Use on Home" }).click();
  await expect(page.getByRole("button", { name: "Language", exact: true })).toContainText("English");
});

test("Settings: theme persists, defaults save and survive a reload, reset", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/settings");
  await page.getByRole("radio", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("radio", { name: "Light" }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
  await page.getByLabel("Pause between sentences", { exact: true }).fill("500");
  await page.getByRole("button", { name: "Save defaults" }).click();
  await expect(page.getByText("Settings saved")).toBeVisible();
  await page.goto("/");
  await expect(page.getByLabel("Pause between sentences", { exact: true })).toHaveValue("500");
  const saved = await (await page.request.get("/api/settings")).json();
  expect(saved.pause_ms).toBe(500);
  await page.goto("/settings");
  await page.getByRole("button", { name: "Reset settings" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset settings" }).click();
  await expect(page.getByText("Settings reset")).toBeVisible();
});

test("Errors: diagnostic checks, error log with details, copy, filter, delete, clear", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  // a real failing request is recorded by the engine; a secret in an interface report is redacted
  expect(
    (
      await page.request.post("/api/tts", { data: { text: "hello", voice_id: "no-such-voice", language: "en", quality: "standard", formats: ["wav"] } })
    ).status(),
  ).toBe(404);
  await page.request.post("/api/errors", {
    data: { title: "Test interface error", description: "From the e2e test", technical: "api_key=SECRET123 Bearer abcdefghijklmnop", context: "e2e" },
  });
  await page.goto("/");
  await expect(page.getByLabel(/new errors?/)).toBeVisible({ timeout: 20_000 });
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: /Errors/ })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Errors" })).toBeVisible();

  await page.getByRole("button", { name: "Run checks" }).click();
  await expect(page.locator("[data-check=engine]")).toBeVisible({ timeout: 90_000 });
  const statuses = await page.locator("[data-check]").evaluateAll((els) => els.map((e) => e.getAttribute("data-status")));
  expect(statuses).toHaveLength(8);
  expect(statuses).not.toContain("fail");
  await expect(page.locator("[data-check=engine][data-status=ok]")).toBeVisible();
  await page.getByRole("button", { name: "Copy results" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("diagnostic checks");

  const log = page.getByRole("list", { name: "Recorded errors" });
  await expect(log.locator("[data-error-code=VOICE_NOT_FOUND]")).toBeVisible();
  await log.locator("[data-error-code=UI_ERROR]").getByRole("button").first().click();
  await expect(page.getByText("api_key=<redacted>")).toBeVisible();
  await page.getByRole("button", { name: "Copy error details" }).click();
  const clip = await page.evaluate(() => navigator.clipboard.readText());
  expect(clip).toContain("Test interface error");
  expect(clip).not.toContain("SECRET123");
  expect(clip).not.toContain("abcdefghijklmnop");
  await page.getByLabel("Search errors").fill("Voice not found");
  await expect(log.locator("[data-error-code]")).toHaveCount(1);
  await page.getByLabel("Search errors").fill("");
  await log.locator("[data-error-code=UI_ERROR]").getByRole("button", { name: "Delete" }).click();
  await expect(log.locator("[data-error-code=UI_ERROR]")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "System information" })).toBeVisible();
  await expect(page.getByText("ONNX Runtime", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Copy system information" }).click();
  const sys = await page.evaluate(() => navigator.clipboard.readText());
  expect(sys).toContain("VoiceGen diagnostics");
  expect(sys).not.toMatch(/C:\\Users\\[^\\~]+\\/);
  await page.getByRole("button", { name: "Clear log" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Clear log" }).click();
  await expect(page.getByText("No errors recorded")).toBeVisible();
});

test("Help: setup per operating system, searchable troubleshooting", async ({ page }) => {
  await page.goto("/help");
  await expect(page.getByRole("heading", { name: "System requirements" })).toBeVisible();
  await page.getByRole("radio", { name: "Ubuntu" }).click();
  await expect(page.getByText("sudo apt install ./voicegen_1.0.0_amd64.deb")).toBeVisible();
  await page.getByRole("radio", { name: "Windows" }).click();
  await expect(page.getByText("VoiceGen-Setup-1.0.0.exe").first()).toBeVisible();
  await page.getByRole("radio", { name: "Troubleshooting" }).click();
  await page.getByLabel("Search problems").fill("sound");
  await page.getByText("Nothing is heard when playing audio").click();
  await expect(page.getByText("Audio playback check lists output devices", { exact: false })).toBeVisible();
  await page.getByLabel("Search problems").fill("zzzz-nothing");
  await expect(page.getByText("No matching problem")).toBeVisible();
});

test("About shows version, developer and working links", async ({ page }) => {
  await page.goto("/about");
  await expect(page).toHaveURL(/\/help\?tab=about/);
  await expect(page.getByText("Version V1.0.0")).toBeVisible();
  await expect(page.getByText("Chekuri Satyanarayana Raja Varma")).toBeVisible();
  await expect(page.getByRole("link", { name: "+91 7993416574" })).toHaveAttribute("href", "tel:+917993416574");
  await expect(page.getByRole("link", { name: "rajavarma.site" })).toHaveAttribute("href", "https://rajavarma.site");
  await expect(page.getByRole("link", { name: /github.com\/chsrajavarma8\/voicegen/ })).toHaveAttribute("href", "https://github.com/chsrajavarma8/voicegen");
});
