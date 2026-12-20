# NAADI · नाड़ी

**Let a living organism redesign India.**

NAADI uses the mathematics of the slime mould *Physarum polycephalum*, together with graph
theory, flow networks, hydrology and spatial optimisation, to grow, analyse and stress-test
transport and lifeline networks across India on real data. The full specification is in
[SPEC.md](SPEC.md); what's done and verified is in [PROGRESS.md](PROGRESS.md).

NAADI is an exploration and decision-support tool. It doesn't replace transport engineers or
official planning.

## Repository layout

| Path | What |
|---|---|
| `apps/web` | Next.js 16 web app (TypeScript, strict) |
| `services/api` | FastAPI science and data API (Python 3.13) |
| `pipeline/` | Offline data pipeline (Phase 2) |
| `infra/` | Docker Compose stack: PostGIS, Redis, API, web |
| `data/` | Gitignored. Datasets and `MANIFEST.json` |
| `docs/` | Methods, data and validation notes |

## Run everything with Docker

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```powershell
docker compose up --build
```

- Web app: http://localhost:3000
- API health: http://localhost:8000/api/health
- API docs: http://localhost:8000/docs

## Run without Docker (development)

Needs Node 22+ and Python 3.13. PostGIS and Redis show as "down" on the status card until
they're running (through Docker or installed locally).

```powershell
npm install
```

```powershell
cd services/api; py -3.13 -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
```

Start the API (from `services/api`):

```powershell
.venv\Scripts\python -m uvicorn naadi.main:app --reload --port 8000
```

Start the web app (from the repo root):

```powershell
npm run dev:web
```

## Checks

```powershell
npm run lint; npm run typecheck; npm test
```

```powershell
cd services/api; .venv\Scripts\python -m ruff check .; .venv\Scripts\python -m mypy; .venv\Scripts\python -m pytest
```

CI runs all of these, then brings up the full Docker stack and checks the health endpoint
(`.github/workflows/ci.yml`).

## Configuration

Copy `.env.example` to `.env`. Large datasets go in `NAADI_DATA_DIR` (default `D:/NAADI-data`), which should be
outside OneDrive or any other synced folder.

## Machine requirements

Tested on a Ryzen 7 5700U laptop with integrated Radeon graphics and 14 GB of RAM.

| Step | Disk | Time on the tested laptop |
|---|---|---|
| Raw India data (OSM, population, urban centres, elevation, boundaries, basemap) | 9.8 GB | Download time depends on the connection |
| Intermediate files | 0.4 GB | |
| Processed India data | 0.8 GB | |
| Full build and validation (`python -m naadi_pipeline.data`, downloads already present) | | About 30 minutes |

Keep the data folder outside OneDrive or any synced folder. See [docs/data.md](docs/data.md)
for every dataset and step.

## Data and licences

No datasets are bundled. Every dataset is downloaded by the pipeline and recorded with its
source, version, licence and checksum. Map data © OpenStreetMap contributors (ODbL).
