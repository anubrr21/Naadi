# NAADI progress log

Status key: ✅ verified · 🟡 done but not yet verified · ⏳ pending

## Phase 0 — Foundation (branch `phase-0/foundation`, 2026-12-14)

| Item | Status | Evidence |
|---|---|---|
| Monorepo layout (`apps/web`, `services/api`, `pipeline/`, `infra/`, `data/`, `docs/`) | ✅ | Matches SPEC.md section 7 |
| `SPEC.md` (renamed to NAADI, brand added in 6.1) and `PROGRESS.md` | ✅ | |
| FastAPI service, `GET /api/health` reporting PostGIS and Redis as observed | ✅ | pytest 1/1 passed; ruff, ruff format, mypy (strict) clean |
| Next.js 16 web app with NAADI brand shell and live system-status card | ✅ | Vitest 10/10 passed; ESLint (0 warnings), `tsc` strict, `next build` clean |
| Web app ↔ API in the browser | ✅ | Status card shows API version 0.1.0; PostGIS and Redis shown as down with the real reason; no console errors |
| Docker Compose stack (PostGIS 17-3.5, Redis 7.4, API, web) | ✅ | `docker compose up --build --wait`: all 4 containers healthy (Docker 29.10.1). `/api/health` → `status: ok`, PostGIS 3.5, Redis 7.4.12. Browser at :3000 shows all three services green |
| GitHub Actions CI (API checks, web checks, full stack + health check) | ✅ | Run 49319430631 on `main` passed all jobs, including the full Docker stack and health check |

**Phase 0 acceptance:** ✅ `docker compose up` verified locally and in CI; CI green.

### Decisions
- Python 3.13 (already installed). The geospatial stack supports it; `richdem` doesn't, so
  hydrology will use `pysheds` or our own tested Priority-Flood.
- npm workspaces (pnpm not installed; not needed).
- Large data lives at `NAADI_DATA_DIR=D:/NAADI-data` (223 GB free, not OneDrive-synced).
- Next.js 16 defaults kept: Cache Components on, standalone output for Docker.

### Known limitations
- Starlette warns that its test client's use of `httpx` is deprecated; harmless for now.
- The project folder is under OneDrive; `node_modules` and `.venv` may slow syncing.

## Phase 1 — The Hook (branch `phase-1/living-map`, 2026-12-14)

| Item | Status | Evidence |
|---|---|---|
| Raw data downloaded and recorded in `MANIFEST.json` | ✅ | GHS-POP R2023A E2025 tile R8_C26 (167,805,242 bytes, sha256 `ab14ed37…`); Protomaps build 20261213 Hyderabad extract (35 MB, sha256 `65c8cbd3…`) |
| Pipeline: population, water, places on a 2048 × 1878 Web Mercator grid (≈41 m) | ✅ | 11,669,718 people in source vs 11,688,443 on grid (0.16% drift, limit 1%); water 2.25%; 849 named places, none with zero population; 10 pytest tests incl. a real Hussain Sagar tile |
| API: domain, places, provenance and range-served binary layers | ✅ | 10 pytest tests; HTTP 206 with `Content-Range` and CORS headers checked with curl |
| Self-hosted dark basemap, boundary layers removed | ✅ | Roads, ORR, water and labels render in the browser; style test asserts no `boundaries` layer |
| WebGPU Physarum engine (Jones 2010) with water barrier, bloom, tone mapping, grain | ✅ | Runs in the browser on AMD Radeon (RDNA 2, integrated); trails form between dense areas |
| WebGL2 fallback | ✅ | `/explore?renderer=webgl2` shows the fallback notice and holds 46–60 fps with 68k–262k agents (target ≥ 30 fps); network concentrates on the dense centre like WebGPU |
| Agent count auto-scaling | ✅ | 6 unit tests. In view on this laptop: 42–54 fps with 185k–430k agents while growing, 60 fps paused |
| Controls, provenance (ⓘ) dialogs, place hover with population and source | ✅ | Panel reads 11,688,443 people fed in; data source buttons for every layer |
| Overlay stays aligned on pan and zoom | ✅ | Paused the simulation, panned and zoomed: tubes stayed fixed to the same labels and streets (grid corners are projected every frame; rotation and pitch are off) |
| Web checks | ✅ | ESLint, strict `tsc`, 24 Vitest tests, `next build` |
| Docker stack with the data folder mounted | ✅ | `docker compose up --build`: all 4 containers healthy; the API container serves the Hyderabad layers from `D:/NAADI-data` (HTTP 206 range reads) and the web container serves the MapLibre worker |

**Phase 1 acceptance:** met on this laptop's integrated graphics, with one caveat.
- The spec's 1M agents at 60 fps is for a mid-range discrete GPU, which this laptop doesn't
  have. On integrated graphics the spec asks for ≥ 45 fps with auto-scaled agents: WebGPU
  holds 43–54 fps with about 180k–430k agents. Not yet measured on a discrete GPU.

### Decisions
- The simulation runs on a fixed grid for the whole Hyderabad area instead of the viewport,
  so panning and zooming can't make it drift. Map rotation and pitch are off for now.
- GHS-POP was chosen over WorldPop as the primary population source.
- Food is proportional to population, capped at the 99.9th percentile of populated cells.
- Places get their population from a Voronoi partition of GHS-POP. OSM's own `population`
  tags in the basemap are placeholders and aren't used.
- The MapLibre worker is copied into `public/vendor` at build time, because MapLibre 6
  can't find it after bundling.

### Known limitations
- Map label fonts load from protomaps.github.io; everything else is self-hosted.
- River lines without area polygons don't block agents.
- The Claude app's browser pane gives no animation frames when the app is not in view, so
  speed has to be measured with the app in front, or in a normal browser.
