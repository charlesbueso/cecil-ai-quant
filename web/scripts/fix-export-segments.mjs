// Work around a Next.js static-export bug on Windows: segment prefetch files are
// named with path.join (backslashes), so `/chat/__PAGE__` lands in
// `out/chat/__next.chat/__PAGE__.txt` instead of `out/chat/__next.chat.__PAGE__.txt`
// (convertSegmentPathToStaticExportFilename only replaces "/"). The client then
// 404s on every prefetch. Flatten those folders. No-op on Linux/macOS builds (Vercel).
import { promises as fs } from "node:fs";
import path from "node:path";

const OUT = path.resolve(process.argv[2] ?? "out");
let moved = 0;

async function flatten(dir, prefix, parent) {
  for (const entry of await fs.readdir(dir, { withFileTypes: true })) {
    const src = path.join(dir, entry.name);
    const name = `${prefix}.${entry.name}`;
    if (entry.isDirectory()) await flatten(src, name, parent);
    else {
      await fs.rename(src, path.join(parent, name));
      moved++;
    }
  }
  await fs.rmdir(dir);
}

async function walk(dir) {
  for (const entry of await fs.readdir(dir, { withFileTypes: true })) {
    if (!entry.isDirectory()) continue;
    const full = path.join(dir, entry.name);
    if (entry.name.startsWith("__next.")) await flatten(full, entry.name, dir);
    else await walk(full);
  }
}

try {
  await walk(OUT);
  if (moved) console.log(`fix-export-segments: flattened ${moved} segment file(s)`);
} catch (err) {
  if (err.code !== "ENOENT") throw err;
}
