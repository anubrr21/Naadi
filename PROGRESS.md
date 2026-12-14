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
| GitHub Actions CI (API checks, web checks, full stack + health check) | 🟡 | Written; runs once the repo is pushed to GitHub |

**Phase 0 acceptance:** `docker compose up` ✅ verified locally. CI green ⏳ pending a GitHub remote.

### Decisions
- Python 3.13 (already installed). The geospatial stack supports it; `richdem` doesn't, so
  hydrology will use `pysheds` or our own tested Priority-Flood.
- npm workspaces (pnpm not installed; not needed).
- Large data lives at `NAADI_DATA_DIR=D:/NAADI-data` (223 GB free, not OneDrive-synced).
- Next.js 16 defaults kept: Cache Components on, standalone output for Docker.

### Known limitations
- Starlette warns that its test client's use of `httpx` is deprecated; harmless for now.
- The project folder is under OneDrive; `node_modules` and `.venv` may slow syncing.

## Next: Phase 1 — The Hook
⏳ WebGPU Physarum engine, MapLibre + self-hosted Protomaps basemap, real Hyderabad
population (GHS-POP), real water mask, bloom, controls, WebGL2 fallback.
