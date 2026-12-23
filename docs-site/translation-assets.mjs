import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const docs = fileURLToPath(new URL("../docs/", import.meta.url));

// Blume copies relative image links verbatim into the deeper locale folders.
for (const locale of ["en", "zh-CN", "zh-TW"]) {
  const root = resolve(docs, locale);
  for (const file of readdirSync(root, { recursive: true })) {
    if (!file.endsWith(".md")) continue;
    const path = resolve(root, file);
    const images = relative(dirname(path), resolve(docs, "assets")).split(sep).join("/");
    const text = readFileSync(path, "utf8");
    const fixed = text.replace(/(!\[[^\n]*?\]\()(?:\.\.?\/)+assets\//g, `$1${images}/`);
    if (fixed !== text) writeFileSync(path, fixed);
  }
}
