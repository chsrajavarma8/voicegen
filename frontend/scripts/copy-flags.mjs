// Copies only the flag SVGs VoiceGen needs (flag-icons, MIT) into public/flags.
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const catalog = JSON.parse(readFileSync(join(here, "../../voicegen/models/piper_catalog.json"), "utf8"));
const regions = new Set(["IN", "US", "GB"]);
for (const v of catalog.voices) regions.add(v.language.region);
const src = join(here, "../node_modules/flag-icons/flags/4x3");
const out = join(here, "../public/flags");
if (existsSync(out)) rmSync(out, { recursive: true });
mkdirSync(out, { recursive: true });
let n = 0;
for (const r of regions) {
  const f = `${r.toLowerCase()}.svg`;
  if (readdirSync(src).includes(f)) { copyFileSync(join(src, f), join(out, f)); n++; }
  else console.warn(`no flag for ${r}`);
}
console.log(`copied ${n} flags`);
