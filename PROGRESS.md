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
- Browsers give hidden or background tabs few or no animation frames, so frame rates have to
  be measured with the page visible and in front.

## Phase 2 — Data pipeline for all of India (branch `phase-2/india-data`, 2026-12-20)

| Item | Status | Evidence |
|---|---|---|
| Downloads with checksums, resumable, recorded in `MANIFEST.json` | ✅ | OSM India 261219 (MD5 checked against Geofabrik), 14 GHS-POP tiles, GHS-UCDB R2024A v1.2, 394 Copernicus GLO-90 tiles, DataMeet boundaries pinned to commit `b3fbbde`, Protomaps India z0–15 (5.4 GB) |
| Boundaries (country, 36 states and UTs, 2011 districts) | ✅ | All valid after repair; outline and states agree to within 0.3% of area; Aksai Chin and all of J&K and Ladakh included |
| Population on H3 (res 8, 7, 6) | ✅ | 1,459,096,869 inside India, 0.33% below UN WPP 2024 for mid-2025; identical totals at every resolution; states add up to India |
| Elevation and slope, national (≈ 280 m) | ✅ | Max 8,510 m; slope tests against known angles |
| National road and rail graph, degree-2 contracted | ✅ | Road 202,239 nodes / 295,545 edges / 588,636 km, largest piece 98.65%; rail 13,914 / 17,461 / 111,098 km; contraction keeps length exactly |
| Urban centres (GHS-UCDB + OSM towns), snapped to the graph | ✅ | 1,928 + 2,795 = 4,723 centres, all inside India; 588 flagged off the road graph and reported |
| National vector tiles (`national.pmtiles`) | ✅ | 61.7 MB, roads, rail and urban centres, zoom 3–12, tippecanoe 2.79.0 in Docker |
| Validation report | ✅ | `validate_india`: 36 passed, 0 failed |
| `make data` reproducible | ✅ | `python -m naadi_pipeline.data` ran end to end in about 30 minutes; same counts; 36 checks passed |
| Pipeline tests | ✅ | 28 pytest tests, ruff, strict mypy |

**Phase 2 acceptance:** ✅ `make data` reproducible, validation passes, national graph
statistics documented in [docs/data.md](docs/data.md).

### Decisions
- Boundary: DataMeet's India composite (CC0) for now; to be replaced by Survey of India's
  Administrative Boundary Database if it can be obtained.
- Elevation at 90 m for national work; 30 m per city later.
- Basemap for all of India at street level (zoom 15).
- India-wide data selection uses the Survey of India–depicted outline, not the datasets' own
  country fields.
- Places more than 5 km from the national road graph are flagged rather than snapped silently.

### Known limitations
- Geofabrik's India extract has no OSM data beyond the line of control, so Gilgit-Baltistan,
  Pakistan-administered Kashmir and Aksai Chin have population and urban centres but no
  roads in the graph.
- District boundaries are from the 2011 Census.
- Rail length counts parallel tracks separately.

## Phase 3 — Science engine (branch `phase-3/science-engine`, 2026-12-20)

| Item | Status | Evidence |
|---|---|---|
| Gravity and radiation demand models (Simini 2012) | ✅ | 8 tests, including the radiation row-sum identity on 60 random inputs |
| Tero adaptive network: single, random-pairs and demand modes; linear, power and sigmoid responses; direct and AMG-preconditioned solves | ✅ | 10 tests, including convergence to the shortest path (Bonifaci 2012) on a maze and 25 random graphs, and flux conservation |
| Delaunay candidate links with slope-based terrain cost | ✅ | Contain the Euclidean MST; flat and steep costs checked |
| Metrics: total length, global efficiency, fault tolerance, detour index, algebraic connectivity, edge betweenness, bridges and articulation points | ✅ | Against closed forms, hand calculations and NetworkX |
| Baselines: MST, Steiner (KMB and Mehlhorn) | ✅ | Against NetworkX and the 2× bound on random graphs |
| Background jobs with progress: Redis queue, worker, cache by input hash, SSE events | ✅ | 13 API tests with real Hyderabad places, including caching, progress stream, failures and rate limits |
| API: `POST /api/tero/run`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/events`, `POST /api/metrics` | ✅ | Pydantic validation, size limits, `provenance` and `assumptions` in every result |
| Reproduction of Tero et al. (2010), Tokyo area | ✅ | [docs/validation.md](docs/validation.md): qualitative agreement on loops and the cost–fault-tolerance trade-off; documented disagreement on cost and efficiency against today's full OSM rail network |
| API tests | ✅ | 62 pytest tests, ruff, strict mypy |

**Phase 3 acceptance:** ✅ all model unit tests pass; published-result reproduction
documented, including where it doesn't agree.

### Decisions
- Models live in the API package (`services/api/naadi/models`) so the worker and the API
  share them.
- Jobs use a small Redis queue and a separate worker process rather than a framework, so
  the same code runs on Windows and in Docker.
- In the random modes, convergence is judged on a moving average of the conductivities.
- In the Kanto reproduction, links touching the coastline cost three times their length
  instead of being removed, and rail pieces within 400 m are joined as station transfers.

### Known limitations
- Candidate links don't yet carry water or protected-area penalties.
- The Tero reproduction can't use the paper's exact city set, rail map or terrain.
