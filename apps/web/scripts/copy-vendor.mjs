import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const maplibreDist = dirname(require.resolve("maplibre-gl/dist/maplibre-gl.mjs"));
const outDir = join(import.meta.dirname, "..", "public", "vendor");
mkdirSync(outDir, { recursive: true });
copyFileSync(join(maplibreDist, "maplibre-gl-worker.mjs"), join(outDir, "maplibre-gl-worker.mjs"));
