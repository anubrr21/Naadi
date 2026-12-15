import argparse
import json
import os
import shutil
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from naadi_pipeline import manifest
from naadi_pipeline.domain import HYDERABAD
from naadi_pipeline.places import read_places, voronoi_population
from naadi_pipeline.population import load_population
from naadi_pipeline.water import water_mask

GHS_FILE = "GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_R8_C26.zip"
GHS_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/"
    "GHS_POP_E2025_GLOBE_R2023A_4326_3ss/V1-0/tiles/" + GHS_FILE
)
GHS_LICENSE = (
    "© European Union, 1995-2025. Reuse of this data is authorised with proper acknowledgment "
    "of the source (European Commission reuse policy)."
)
PROTOMAPS_BUILD = "20261213"
PROTOMAPS_URL = f"https://build.protomaps.com/{PROTOMAPS_BUILD}.pmtiles"
OSM_LICENSE = "Open Database License (ODbL) 1.0, © OpenStreetMap contributors"
MAX_POPULATION_DRIFT = 0.01


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def build(data_dir: Path) -> dict[str, Any]:
    domain = HYDERABAD
    ghs_zip = data_dir / "raw" / "ghs-pop" / GHS_FILE
    basemap = data_dir / "raw" / "protomaps" / "hyderabad.pmtiles"
    out = data_dir / "processed" / domain.name
    out.mkdir(parents=True, exist_ok=True)
    check(ghs_zip.exists(), f"Missing {ghs_zip}. Download it first (see pipeline/README.md).")
    check(basemap.exists(), f"Missing {basemap}. Extract it first (see pipeline/README.md).")

    ghs_entry = manifest.record(
        data_dir,
        "ghs_pop_e2025_r8_c26",
        ghs_zip,
        dataset="GHS-POP R2023A, epoch 2025, 3 arcsec, EPSG:4326, tile R8_C26",
        source_url=GHS_URL,
        license=GHS_LICENSE,
        publisher="European Commission, Joint Research Centre",
    )
    basemap_entry = manifest.record(
        data_dir,
        "protomaps_hyderabad",
        basemap,
        dataset=f"Protomaps Basemap v4 daily build {PROTOMAPS_BUILD}, Hyderabad extract z0-15",
        source_url=PROTOMAPS_URL,
        extract=(
            f"pmtiles extract --bbox={domain.west},{domain.south},{domain.east},{domain.north}"
            " --maxzoom=15"
        ),
        license=OSM_LICENSE,
    )

    with zipfile.ZipFile(ghs_zip) as zf:
        tifs = [n for n in zf.namelist() if n.lower().endswith(".tif")]
    check(len(tifs) == 1, f"Expected one GeoTIFF in {ghs_zip.name}, found {tifs}")
    raster_uri = f"zip://{ghs_zip.as_posix()}!{tifs[0]}"

    population, pop_stats = load_population(raster_uri, domain)
    check(bool(np.isfinite(population).all()), "Population grid has non-finite values")
    check(float(population.min()) >= 0, "Population grid has negative values")
    check(pop_stats["source_total"] > 0, "Population source total is zero")
    check(
        pop_stats["relative_difference"] <= MAX_POPULATION_DRIFT,
        f"Resampled population drifts {pop_stats['relative_difference']:.4f} from the source",
    )

    water, water_kinds = water_mask(basemap, domain)
    water_fraction = float(water.mean())
    check(0 < water_fraction < 0.2, f"Water fraction {water_fraction:.4f} is implausible")

    places = read_places(basemap, domain)
    check(len(places) > 0, "No named places found")
    place_features = voronoi_population(places, population, domain)
    place_total = sum(f["properties"]["population"] for f in place_features)
    check(
        abs(place_total - pop_stats["grid_total"]) / pop_stats["grid_total"] < 0.001,
        "Place populations don't add up to the grid total",
    )

    population.astype("<f4").tofile(out / "population.f32")
    water.astype(np.uint8).tofile(out / "water.u8")
    (out / "places.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": place_features}, ensure_ascii=False),
        "utf-8",
    )
    shutil.copyfile(basemap, out / "basemap.pmtiles")

    built_at = datetime.now(UTC).isoformat(timespec="seconds")
    domain_json = {**domain.to_json(), "built_at": built_at}
    (out / "domain.json").write_text(json.dumps(domain_json, indent=2) + "\n", "utf-8")

    provenance = {
        "basemap": {
            "title": "Dark basemap",
            "dataset": basemap_entry["dataset"],
            "source_url": PROTOMAPS_URL,
            "license": OSM_LICENSE,
            "version": f"Protomaps Basemap v4, OSM data as of build {PROTOMAPS_BUILD}",
            "sha256": basemap_entry["sha256"],
            "processing": [
                "Extracted the Hyderabad bounding box from the planet build with pmtiles extract.",
                "Boundary lines from the basemap are hidden in the map style.",
            ],
        },
        "population": {
            "title": "Population (food for the organism)",
            "dataset": ghs_entry["dataset"],
            "source_url": GHS_URL,
            "license": GHS_LICENSE,
            "version": "GHS-POP R2023A, epoch 2025",
            "sha256": ghs_entry["sha256"],
            "stats": pop_stats,
            "processing": [
                "Cropped the 3 arcsec (about 90 m) WGS84 tile to the domain plus a 0.02 degree"
                " margin.",
                "Converted people per cell to people per square metre using each cell's true area.",
                f"Sampled the density onto a {domain.width} x {domain.height} Web Mercator grid "
                f"({domain.cell_size:.1f} m cells) and multiplied by each grid cell's ground area.",
                f"Checked the grid total against the source total (difference "
                f"{pop_stats['relative_difference'] * 100:.3f}%).",
            ],
        },
        "water": {
            "title": "Water (barrier to the organism)",
            "dataset": "OpenStreetMap water areas from the Protomaps basemap extract",
            "source_url": PROTOMAPS_URL,
            "license": OSM_LICENSE,
            "version": f"OSM data as of build {PROTOMAPS_BUILD}",
            "sha256": basemap_entry["sha256"],
            "stats": {"water_fraction": water_fraction, "polygons_by_kind": water_kinds},
            "processing": [
                "Read water polygons from zoom 14 vector tiles.",
                "Left out swimming pools and fountains.",
                "Rasterised polygons onto the simulation grid (cell centre inside polygon).",
                "River lines without area polygons aren't part of the barrier.",
            ],
        },
        "places": {
            "title": "Named places",
            "dataset": (
                "OpenStreetMap places (city, town, suburb, village) with GHS-POP 2025 population"
            ),
            "source_url": PROTOMAPS_URL,
            "license": f"{OSM_LICENSE}; population: {GHS_LICENSE}",
            "version": f"OSM build {PROTOMAPS_BUILD}; GHS-POP R2023A epoch 2025",
            "sha256": basemap_entry["sha256"],
            "stats": {"places": len(place_features), "population_total": place_total},
            "processing": [
                "Collected named OSM places of type city, town, suburb and village.",
                "Gave every grid cell to its nearest place (a Voronoi partition).",
                "A place's population is the GHS-POP total of its cells.",
                "Places whose area reaches the edge of the domain are marked as partial.",
            ],
        },
    }
    (out / "provenance.json").write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return {
        "out": str(out),
        "population": pop_stats,
        "water_fraction": water_fraction,
        "places": len(place_features),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build NAADI's Hyderabad layers from raw data.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    try:
        summary = build(Path(args.data_dir))
    except ValidationError as exc:
        print(f"Validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
