# Data

Every dataset NAADI uses. Exact file versions, sizes and SHA-256 checksums are recorded in
`MANIFEST.json` in the data folder (`NAADI_DATA_DIR`, default `D:/NAADI-data`) when the
pipeline runs.

## Sources

| Layer | Dataset | Source | Licence |
|---|---|---|---|
| Roads, rail, places | OpenStreetMap India extract `india-261219.osm.pbf` (1.72 GB, MD5 checked against Geofabrik) | [Geofabrik](https://download.geofabrik.de/asia/india/india-261219.osm.pbf) | ODbL 1.0, © OpenStreetMap contributors |
| Population | GHS-POP R2023A, epoch 2025, 3 arcsec (≈ 90 m), 14 tiles R6–R9 × C25–C28 | [JRC GHSL](https://human-settlement.emergency.copernicus.eu/download.php?ds=pop) | © European Union, 1995–2025. Reuse authorised with acknowledgement of the source |
| Urban centres | GHS Urban Centre Database R2024A, version 1.2 | [JRC GHSL](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_UCDB_GLOBE_R2024A/) | © European Union, 1995–2025. Reuse authorised with acknowledgement of the source |
| Elevation | Copernicus DEM GLO-90, 394 tiles covering India | [AWS open data](https://copernicus-dem-90m.s3.amazonaws.com/) | © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under COPERNICUS by the European Union and ESA |
| India outline | DataMeet `Country/india-composite.geojson`, commit `b3fbbde` | [DataMeet](https://github.com/datameet/maps) | CC0 1.0 |
| States and UTs | DataMeet `States/Admin2`, 36 features (Telangana, Ladakh and the 2020 Dadra and Nagar Haveli and Daman and Diu included) | [DataMeet](https://github.com/datameet/maps) | CC BY 4.0 |
| Districts | DataMeet `Districts/Census_2011`, 641 features | [DataMeet](https://github.com/datameet/maps) | CC BY 2.5 India |
| Basemap, India | Protomaps Basemap v4 build 20261219, India extract z0–15 (5.4 GB) | [build.protomaps.com](https://build.protomaps.com/20261219.pmtiles) | ODbL 1.0, © OpenStreetMap contributors |
| Basemap, Hyderabad | Protomaps Basemap v4 build 20261213, extract z0–15 (35 MB) | [build.protomaps.com](https://build.protomaps.com/20261213.pmtiles) | ODbL 1.0, © OpenStreetMap contributors |

DataMeet's country outline states that it follows the official boundary of India as per the
Survey of India. Its geometry was assembled by DataMeet from other sources rather than drawn
by Survey of India. Survey of India's own Administrative Boundary Database will replace it
once it's obtained through the Survey of India portal.

## Running the pipeline

Needs Python 3.13, Docker (for tippecanoe) and the
[`pmtiles`](https://github.com/protomaps/go-pmtiles/releases) tool (v1.31.2 tested).

```powershell
cd pipeline; py -3.13 -m venv .venv; .venv\Scripts\python -m pip install -e ".[dev]"
```

```powershell
docker build -t naadi-tippecanoe:2.79.0 "https://github.com/felt/tippecanoe.git#2.79.0"
```

Download, build and validate everything (Windows):

```powershell
.venv\Scripts\python -m naadi_pipeline.data --pmtiles D:\NAADI-data\tools\go-pmtiles\pmtiles.exe
```

On Linux or macOS the same runs as `make data`. Each step can also run on its own:
`download_india`, `build_india_layers`, `build_national_graph`, `build_urban_centres`,
`build_india_tiles` and `validate_india`. The Hyderabad area from Phase 1 builds with
`download_hyderabad` and `build_hyderabad`. Downloads resume after interruption and skip files
that are already complete.

## Processing

### Boundaries
Read, repaired with `make_valid`, saved as GeoParquet, and also saved simplified (0.002°)
for the web. The country outline and the union of the states agree to within 0.3% of area.

### Population on H3
Each GHS-POP tile is read in 1,200-row strips. Pixels are summed in 2 × 2 blocks (≈ 180 m),
blocks are assigned to a state by rasterising the state boundaries, and every block inside
India is added to the H3 cell (resolution 8) containing its centre. Resolutions 7 and 6 are
parents of resolution 8, so every level keeps exactly the same total.

### Elevation
The 394 GLO-90 tiles are mosaicked by averaging onto a 0.0025° grid (≈ 280 m) over
68.0–97.5° E, 6.5–37.2° N. Slope is computed in degrees with the east–west cell size
corrected for latitude. The 90 m tiles stay on disk for finer work later.

### National graph
1. OSM ways tagged `highway` = motorway, trunk, primary or secondary (and their `_link`
   roads), and `railway=rail` other than yards, sidings, spurs and crossovers, are written
   with their nodes to a 97 MB extract.
2. Ways are split into edges at every node shared with another way.
3. Chains of degree-2 nodes are merged into single edges, separately for road and rail. The
   merged edge keeps the full geometry, the OSM way ids, names and refs, and the best road
   class along it. The build fails if this changes total length.

### Urban centres
GHS-UCDB centres are kept when their centroid lies inside the India outline (the database's
own country field follows a different boundary). OpenStreetMap `place=city` and
`place=town` nodes outside every GHS-UCDB footprint are added. Their population is the
GHS-POP total of the resolution-8 H3 cells, outside GHS-UCDB footprints, for which they are
the nearest town within 10 km. Each centre is linked to its nearest road junction measured in
EPSG:7755 (India NSF LCC), and flagged `on_road_graph` when that's within 5 km.

### Tiles
Roads, rail and urban centres are written to `national.pmtiles` with tippecanoe 2.79.0,
zooms 3–12. Motorways appear from zoom 3, trunk 4, primary 6, secondary 8, rail 4. Urban
centres appear from zoom 3 (≥ 1 million people), 5 (≥ 200,000), 6 (≥ 50,000) or 8.

## Results (build of 20 December 2026)

| Measure | Value |
|---|---|
| Population inside India (GHS-POP 2025) | 1,459,096,869 |
| UN World Population Prospects 2024, India, mid-2025 | 1,463,865,525 (GHS-POP is 0.33% lower) |
| H3 cells with people | 3,019,388 (res 8), 535,666 (res 7), 84,289 (res 6) |
| Most populous states | Uttar Pradesh 242.6 M, Bihar 133.2 M, Maharashtra 131.1 M, West Bengal 103.0 M |
| GHS-UCDB urban centres in India | 1,928, holding 567,562,905 people |
| OSM towns added | 2,795, holding 281,656,133 people in their catchments |
| Elevation | max 8,510 m, mean 816 m; slope max 75.9°, mean 4.8° |
| `national.pmtiles` | 61.7 MB |

### National graph

| | Road, raw | Road, contracted | Rail, raw | Rail, contracted |
|---|---|---|---|---|
| Nodes | 512,697 | 202,239 | 67,509 | 13,914 |
| Edges | 606,003 | 295,545 | 71,056 | 17,461 |
| Length | 588,636 km | 588,636 km | 111,098 km | 111,098 km |
| Connected pieces | 1,116 | 1,116 | 819 | 819 |
| Largest piece | 99.1% of nodes | 98.65% of nodes | 90.5% | 84.3% |

Road length by OSM class (raw): motorway 16,341 km, trunk 186,317 km, primary 169,331 km,
secondary 216,648 km. After contraction, junctions of degree 1, 3, 4, 5 and 6+ are 19,123,
160,886, 21,894, 257 and 70; only 9 degree-2 nodes remain, all on isolated loops.

Building the graph took about 2 minutes after the 3-minute filtering pass, on a Ryzen 7
5700U laptop with 14 GB of RAM.

## Known limits

- **Coverage of the OSM extract.** Geofabrik's India extract follows the line of control, so
  areas inside the Survey of India boundary but administered by Pakistan or China (for
  example Gilgit and Skardu) have urban centres and population but no OSM roads in the
  graph. Covering them needs the Pakistan and China extracts.
- **Off-graph towns.** Centres more than 5 km from a secondary-or-better road junction are
  flagged `on_road_graph = false`: islands (Lakshadweep, Andaman and Nicobar), Himalayan
  valleys and places reached only by smaller roads. They're reported, not hidden.
- **Rail length is track length.** OSM maps parallel tracks separately, so 111,098 km is
  closer to running track than to Indian Railways' route length.
- **Motorway tagging.** OSM India tags many access-controlled national highway sections as
  motorway, so motorway length exceeds the official expressway length.
- **GHS-UCDB naming.** Large merged urban areas carry one settlement's name, for example
  "Hajipur" for the Patna–Hajipur region and "Kozhikode" for much of Kerala's coastal belt.
- **District boundaries are from 2011.** States and UTs are current; districts aren't.
- **Population is modelled.** GHS-POP estimates where people live in 2025 at about 90 m;
  it isn't a census count.
- River lines without an area polygon don't block agents in the Hyderabad simulation, and
  map label fonts load from the Protomaps assets site on GitHub Pages.
