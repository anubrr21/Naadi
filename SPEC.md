# NAADI (नाड़ी) — Complete Build Specification
### "Let a living organism redesign India."

> *Nāḍī* (Sanskrit): the channels that carry life through a body. Physarum builds exactly that —
> a network of tubes that carry flow, thickening where flow is strong and withering where it is not.
> (Project formerly drafted under the working name "JAAL".)

> This file is the single source of truth for the project. Work **phase by phase** (Section 14), finish each phase's acceptance criteria and tests before moving on, and discuss any change that contradicts this spec before making it. `PROGRESS.md` is the log of what's done, what's verified, and what's pending.

---

## 0. Non-negotiable rules

1. **NO DUMMY DATA. EVER.** No `Math.random()` cities, no placeholder populations, no fake hospitals, no lorem ipsum, no hard-coded mock JSON in the app.
   - Every number shown in the UI must trace back to a real, named, downloadable dataset (Section 4) or be computed from one by a documented algorithm.
   - If data for an area is missing, the UI shows **"No data available for this area"** — it never invents a value.
   - Test fixtures must be **small real extracts** (e.g., a clipped OSM extract of one Hyderabad ward), stored in `tests/fixtures/` and never imported by app code.
2. **Every layer shows provenance.** Each map layer and metric has an info (ⓘ) button showing: dataset name, source URL, license, date/version, and processing steps.
3. **Every algorithm is real and verified.** Each mathematical model (Section 5) must have unit tests against known analytical results or published results.
4. **India's map must be legally correct.** Use India's external boundary as depicted by the **Survey of India** (verify a compliant source before use — do not use a default global boundary dataset that shows disputed boundaries differently). Basemap boundary layers derived from OSM/Natural Earth are hidden and replaced by the compliant boundary.
5. **Graceful, honest failure.** Nothing crashes silently. Every async operation has loading, error, and empty states. Errors are logged and shown in human language.
6. **Performance is a feature.** Targets in Section 11 are acceptance criteria, not wishes.
7. **Licenses are respected.** Attribute OpenStreetMap (ODbL) and every other source on the map and in an `/about/data` page.
8. **Verify, don't assume.** Dataset URLs, versions, and licenses must be checked at download time; record the exact version used in `data/MANIFEST.json`. If a source has moved or changed, ask before substituting.

---

## 1. What NAADI is

NAADI is a web platform that uses the mathematics of the slime mould *Physarum polycephalum* — plus graph theory, flow networks, hydrology, and spatial optimisation — to **grow, analyse, stress-test and improve transport and lifeline networks across all of India**, on real data, with a bioluminescent visual simulation.

Three faces, one product:
- **Art:** millions of glowing agents crawling across a dark, real map of India, weaving networks in real time.
- **Science:** rigorous, published, testable models of adaptive networks, demand, resilience and accessibility.
- **Use:** practical answers — which places get cut off in a flood, which neighbourhoods are farthest from a hospital, where a feeder route or new link would help most.

**Honest positioning (About page):** NAADI is an exploration and decision-support tool. It does not replace transport engineers or official planning. All outputs are validated against real networks and labelled with their assumptions.

---

## 2. Multi-scale design

| Scale | Nodes | Edges | Where computed |
|---|---|---|---|
| **National (Bharat)** | All urban centres (GHS-UCDB + OSM cities/towns) | Contracted national road + rail graph, plus candidate greenfield links (Delaunay) | Precomputed backend + live re-runs on backend |
| **State** | Towns + district HQs | Major + secondary roads, rail | Backend, on demand, cached |
| **City** | Street intersections / H3 cells with population | Full OSM drivable/walkable graph, metro, rail | Backend on demand from local OSM extract, cached |
| **Visual layer (all scales)** | Agent simulation on a GPU texture of the viewport | — | Browser (WebGPU) |

The visual agent simulation always uses the **real population/attractor field of the area on screen**. Rigorous graph models run on the backend.

---

## 3. Feature modules

### 3.1 Bharat Naadi — National network growth
- Food sources = every Indian urban centre, sized by real population.
- Network grows across real terrain (elevation/slope, rivers, water bodies, protected areas).
- Comparison with **real National Highways and Indian Railways** (OSM).
- Metrics: total length, efficiency, fault tolerance, detour index, algebraic connectivity — slime vs real vs MST vs Steiner.
- "Missing links" finder.
- Time-lapse playback with scrubber.

### 3.2 City Lab — any Indian city
- Search any city/town (geocoded from local OSM data, no paid API).
- Real street network, metro/rail lines and stations, population (GHS-POP / WorldPop).
- Physarum on the street graph between population/activity centres; compare with existing network.

### 3.3 Feeder Designer
- Seeds: real metro/suburban rail stations + population-weighted demand cells.
- Proposed feeder routes as real street paths with coverage stats.
- Export GeoJSON and a GTFS-like draft (labelled as a proposal).

### 3.4 Baadh (Flood) Stress-Test
- HAND computed from DEM, plus real observed water/flood layers where licensable.
- Scenarios by HAND threshold or painted areas.
- Live reroute: disconnected population, critical edges, travel-distance increase, best single repair link.

### 3.5 Lifeline — Emergency access
- Real facilities (OSM + Healthsites.io), coverage limits stated honestly.
- 2SFCA accessibility per H3 cell; "lifeline desert" heatmap.
- MCLP facility siting; combined with flood mode.

### 3.6 What-If Sandbox
- Add/remove food sources, delete roads, add links/metro lines; network re-adapts; metric deltas; URL-encoded state.

### 3.7 Score & Compare panel
Slime | Real | Baseline (MST/Steiner), with ⓘ formula explanations.

### 3.8 Story / Time-lapse export
1080p video (WebCodecs/MediaRecorder) with title card + attribution; high-res PNG posters.

### 3.9 Insights report
One-click PDF/HTML report: data, methods, metrics, maps, limitations.

---

## 4. Real datasets (verify each at download time)

Record exact version, URL, license, download date, checksum in `data/MANIFEST.json`.

| Need | Dataset | Notes |
|---|---|---|
| Roads, rail, metro, stations, places, facilities | **OpenStreetMap India** (Geofabrik `india-latest.osm.pbf`) | ODbL; process locally with osmium/pyrosm — no Overpass scraping |
| Population grid | **GHS-POP** (latest release, 100 m) and/or **WorldPop** constrained India | One primary, documented |
| Urban centres | **GHS-UCDB** | |
| Admin boundaries | Survey-of-India-compliant boundaries | Must depict India's external boundary per Survey of India |
| Elevation | **Copernicus DEM GLO-30** (or SRTM 30 m) | Slope cost + HAND |
| Surface water | **JRC Global Surface Water** + OSM waterways | |
| Flood hazard | NRSC Bhuvan, Global Flood Database, GloFAS where licensable | Else HAND only, stated |
| Protected areas | **WDPA** | Non-commercial license — check terms |
| Health facilities | OSM + **Healthsites.io** | Coverage gaps stated in UI |
| Night lights | **VIIRS** annual | Optional attractor weight |
| Airports | OurAirports + OSM | |
| Transit schedules | Official GTFS only | Never synthesised |
| Basemap | **Protomaps** PMTiles from OSM, self-hosted | No paid tile APIs |

If a dataset requires an API key or registration, stop and ask. Never commit keys; use `.env`.
Large data lives outside the synced project folder, at the path set by `NAADI_DATA_DIR` in `.env`.

---

## 5. Mathematical models (implement from the original papers)

### 5.1 Agent-based Physarum — Jones (2010)
Per agent step: sense trail at three sensors (angle `SA`, distance `SO`); rotate by `RA` toward strongest; move by `SS` (blocked by water/no-go mask → new heading); deposit `dep`. Trail map: diffuse (3×3 mean), decay `(1 − decayRate)`. Food sources inject attractant ∝ real population. Terrain cost mask from DEM slope + water. Parameters in an "Advanced" panel, defaults from the paper.

### 5.2 Adaptive flow network — Tero et al. (2007; 2010)
Kirchhoff: `Σ_j (D_ij/L_ij)(p_i − p_j) = b_i` → sparse Laplacian `L(D)p = b`, solved with PCG / AMG (pyamg), one node grounded. Flux `Q_ij = (D_ij/L_ij)(p_i − p_j)`. Adaptation `dD/dt = f(|Q|) − γD`, `f(Q) = Q^μ/(1+Q^μ)`. Euler/RK4 adaptive step; stop on relative change < ε. Multi-source by pair cycling or OD matrix. Output = edges with `D` above threshold.
**Test:** single source/sink converges to the shortest path (Bonifaci, Mehlhorn & Varma 2012).

### 5.3 Demand models
Gravity `T_ij = k·P_i^α·P_j^β/d_ij^γ` (network distance, documented parameters). Radiation (Simini 2012) `T_ij = T_i·(m_i n_j)/((m_i+s_ij)(m_i+n_j+s_ij))` — default at national scale.

### 5.4 Candidate edges
Delaunay of urban centres; edge cost = integral of terrain cost along the geodesic.

### 5.5 Network metrics
Total cost; global efficiency (Latora & Marchiori 2001); fault tolerance (Tero 2010); population-weighted detour index; algebraic connectivity (Fiedler value); edge betweenness (Brandes, sampled at national scale); bridges/articulation points (Tarjan). Baselines: MST (Kruskal), Steiner (KMB/Mehlhorn 2-approx).

### 5.6 Hydrology
Priority-Flood pit filling (Barnes 2014) → D8 → flow accumulation → drainage → HAND (Rennó 2008). Tested on a small real DEM tile.

### 5.7 Resilience
Random vs targeted edge removal percolation curves; population cut off; greedy best repair link.

### 5.8 Accessibility & siting
2SFCA / E2SFCA (Luo & Wang 2003) on network distance; isochrones; MCLP (Church & ReVelle 1974) exact via OR-Tools for small instances, greedy (1−1/e) for large — report which.

### 5.9 Spatial indexing
Uber H3, resolution per scale.

---

## 6. Visual design

- **Mood:** bioluminescent organism over a dark India. Near-black navy, land lit by real night-lights, trails in cyan → gold → magenta by intensity.
- **Rendering:** WebGPU compute (1–5M agents), HDR bloom, tone mapping, film grain; WebGL2 fallback with user notice.
- **Map:** MapLibre GL custom dark style; agent texture locked to map projection on pan/zoom.
- **Food sources:** pulsing points sized by real population; hover shows name + population + source.
- **Graph results:** deck.gl glowing tubes, thickness ∝ `D`, flow particles ∝ `Q`.
- **Flood mode:** ripple shader, flooded roads fade, visible rerouting.
- **UI:** premium glass panels; Devanagari-accented brand "नाड़ी"; English UI with i18n structure for Hindi/Bengali/Telugu.
- **Motion:** smooth fly-tos national → state → city.
- **Landing:** full-screen live simulation of India + "Enter NAADI".
- **Accessibility:** colour-blind safe palette, keyboard nav, reduced motion.

### 6.1 Brand
- **Name:** NAADI (नाड़ी). Tagline: "Let a living organism redesign India."
- **Logo:** cities as glowing nodes joined by organic tubes whose thickness shows flow, converging on a pulsing golden hub, with one redundant loop (fault tolerance). Gradient cyan `#3FF2E0` → gold `#FFC857` → magenta `#FF4FA3` on `#070B18`.

---

## 7. Architecture

```
naadi/
├── apps/web/                # Next.js (App Router) + TypeScript + React
│   └── src/{sim,map,modes,ui,workers}
├── services/api/            # FastAPI (Python 3.13)
│   ├── naadi/models/        # tero, demand, metrics, hydrology, access, siting, resilience
│   ├── naadi/graph/
│   ├── naadi/data/
│   └── tests/
├── pipeline/{download,process,validate}
├── data/                    # gitignored; raw/, processed/, MANIFEST.json (or NAADI_DATA_DIR)
├── infra/                   # docker-compose: api, postgis, redis, web
├── docs/
├── SPEC.md
└── PROGRESS.md
```

Backend: FastAPI, PostGIS, Redis (cache keyed by input hash), NetworkX for correctness + igraph/SciPy sparse for speed, SciPy/NumPy, pyamg, OR-Tools, h3-py, rasterio, pyrosm/osmium, pysheds. Long jobs run in background with SSE/WebSocket progress. Tiles: PMTiles, served statically. Everything runs locally with `docker compose up`.

---

## 8. Data pipeline
1. `make data` downloads with checksums, resumable, logged in `MANIFEST.json`.
2. Idempotent, deterministic, documented processing.
3. Validation fails the pipeline on error (CRS, nulls, population totals vs published, connectivity, facilities inside India).
4. National graph: motorway/trunk/primary/secondary + rail, degree-2 contraction, urban centres snapped, geometry mapping kept.
5. City graphs on demand from local PBF, cached.
6. Machine requirements in README.

---

## 9. API (minimum)
`GET /api/cities?q=` · `GET /api/scale/{national|state|city}/{id}/graph` · `POST /api/tero/run` · `GET /api/jobs/{id}` (+SSE) · `POST /api/metrics` · `POST /api/flood/scenario` · `POST /api/access/2sfca` · `POST /api/siting/mclp` · `POST /api/feeder` · `GET /api/provenance/{layer}`.
Pydantic-validated inputs; every output has a `provenance` block and an `assumptions` list.

---

## 10. Quality & testing
pytest for every model (Tero→shortest path, MST/Steiner, efficiency/fault tolerance, 2SFCA, HAND, radiation row sums); reproduce a published result (`docs/validation.md`); Vitest + Playwright for every mode on WebGPU and WebGL2; Hypothesis for graph utilities; strict TS, mypy; GitHub Actions CI; timeouts, retries, human errors, GPU device-lost recovery. Nothing is "done" without tests, browser verification and a `PROGRESS.md` entry.

---

## 11. Performance targets
≥ 60 fps with 1M agents on mid-range discrete GPU; auto-scale to hold ≥ 45 fps on integrated; WebGL2 ≥ 30 fps. Landing FMP < 2.5 s. Cached large-metro graph < 3 s. National Tero with progress; cached < 1 s. Main thread never blocked.

## 12. Security & privacy
No accounts or personal data in v1. Rate limits; geometry size limits. Secrets only in `.env`.

## 13. Documentation
`README.md`, `docs/methods.md`, `docs/data.md`, `docs/validation.md`, in-app `/about/methods` and `/about/data`.

---

## 14. Build phases
- **Phase 0 — Foundation:** monorepo, docker-compose (PostGIS, Redis, API, web), CI, lint/typecheck, SPEC.md, PROGRESS.md. ✅ `docker compose up` runs empty app + API health check; CI green.
- **Phase 1 — The Hook:** WebGPU agents, MapLibre dark Protomaps basemap, real Hyderabad population, real water mask, bloom, controls, WebGL2 fallback. ✅ 1M agents at target fps, aligned on pan/zoom, all inputs real and provenance-labelled.
- **Phase 2 — India data pipeline.** ✅ `make data` reproducible; validation passes; national graph stats documented.
- **Phase 3 — Science engine.** ✅ Model tests pass; published-result reproduction documented.
- **Phase 4 — Bharat Naadi.** ✅ Playwright E2E; metrics match backend.
- **Phase 5 — City Lab + Feeder Designer.**
- **Phase 6 — Baadh flood stress-test.**
- **Phase 7 — Lifeline.**
- **Phase 8 — Sandbox, sharing, exports.**
- **Phase 9 — Polish & launch.**

## 15. Working agreement
Restate each phase before starting; state dataset sizes and storage location before large downloads; never fake data; after each phase run all tests, update `PROGRESS.md`, and give exact commands to see the result; correctness → performance → features; cite papers in `docs/methods.md`.

### Key references
Tero, Kobayashi, Nakagaki (2007) *J. Theor. Biol.* · Tero et al. (2010) *Science* · Jones (2010) *Artificial Life* · Adamatzky & Jones (2010) · Bonifaci, Mehlhorn, Varma (2012) *J. Theor. Biol.* · Simini et al. (2012) *Nature* · Latora & Marchiori (2001) *PRL* · Luo & Wang (2003) · Rennó et al. (2008) · Barnes, Lehman, Mulla (2014) · Church & ReVelle (1974).
