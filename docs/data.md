# Data

Every dataset NAADI uses. Exact file versions and SHA-256 checksums are recorded in
`MANIFEST.json` in the data folder (`NAADI_DATA_DIR`) when the pipeline runs.

| Layer | Dataset | Source | Licence |
|---|---|---|---|
| Basemap, water, place names | Protomaps Basemap v4 daily build 20261213, built from OpenStreetMap | [build.protomaps.com](https://build.protomaps.com/20261213.pmtiles) | ODbL 1.0, © OpenStreetMap contributors |
| Population | GHS-POP R2023A, epoch 2025, 3 arcsec, tile R8_C26 | [JRC GHSL](https://human-settlement.emergency.copernicus.eu/download.php?ds=pop) | © European Union, 1995–2025. Reuse authorised with acknowledgement of the source |

## Getting the data

Needs the [`pmtiles`](https://github.com/protomaps/go-pmtiles/releases) command-line tool
(v1.31.2 tested).

```powershell
cd pipeline; py -3.13 -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
```

```powershell
.venv\Scripts\python -m naadi_pipeline.download_hyderabad --pmtiles D:\NAADI-data\tools\go-pmtiles\pmtiles.exe
```

```powershell
.venv\Scripts\python -m naadi_pipeline.build_hyderabad
```

| File | Size |
|---|---|
| GHS-POP tile (zip) | 160 MB |
| Hyderabad basemap extract | 35 MB |

## Known limits

- The population is GHS-POP's model of where people live in 2025, at about 90 m. It isn't
  a census count.
- River lines without an area polygon in OpenStreetMap don't block the agents. Swimming
  pools and fountains are left out of the water barrier.
- The basemap's boundary lines are removed from the map style. India's Survey of India
  boundary will be drawn from a compliant source once the map shows areas where it matters.
- Map label fonts load from the Protomaps assets site on GitHub Pages; everything else is
  self-hosted.
