import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import mapping

TIPPECANOE_IMAGE = "naadi-tippecanoe:2.79.0"
ROAD_MINZOOM = {"motorway": 3, "trunk": 4, "primary": 6, "secondary": 8, "rail": 4}
MAX_ZOOM = 12


def centre_minzoom(population: float) -> int:
    if population >= 1_000_000:
        return 3
    if population >= 200_000:
        return 5
    if population >= 50_000:
        return 6
    return 8


def write_geojsonseq(path: Path, features: list[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for f in features:
            handle.write(json.dumps(f, ensure_ascii=False, separators=(",", ":")) + "\n")
    return len(features)


def feature(geom: Any, props: dict[str, Any], minzoom: int) -> dict[str, Any]:
    clean = {k: v for k, v in props.items() if v is not None and v == v}
    return {
        "type": "Feature",
        "tippecanoe": {"minzoom": minzoom},
        "properties": clean,
        "geometry": mapping(geom),
    }


def export_layers(data_dir: Path) -> dict[str, int]:
    india = data_dir / "processed" / "india"
    interim = data_dir / "interim" / "tiles"
    edges = gpd.read_parquet(india / "graph" / "edges.parquet")
    counts: dict[str, int] = {}
    for mode in ("road", "rail"):
        part = edges[edges["mode"] == mode]
        counts[mode] = write_geojsonseq(
            interim / f"{mode}.geojsonseq",
            [
                feature(
                    row.geometry,
                    {
                        "class": row.road_class,
                        "length_m": row.length_m,
                        "name": row.name,
                        "ref": row.ref,
                    },
                    ROAD_MINZOOM[row.road_class],
                )
                for row in part.itertuples()
            ],
        )
    centres = gpd.read_parquet(india / "urban_centres.parquet")
    counts["urban_centres"] = write_geojsonseq(
        interim / "urban_centres.geojsonseq",
        [
            feature(
                row.geometry,
                {
                    "name": row.name,
                    "population": round(row.population),
                    "source": row.source,
                    "on_road_graph": bool(row.on_road_graph),
                },
                centre_minzoom(row.population),
            )
            for row in centres.itertuples()
        ],
    )
    return counts


def run_tippecanoe(data_dir: Path) -> Path:
    out = data_dir / "processed" / "india" / "tiles" / "national.pmtiles"
    out.parent.mkdir(parents=True, exist_ok=True)
    mount = f"{data_dir.resolve().as_posix()}:/data"
    cmd = [
        "docker",
        "run",
        "--rm",
        "-v",
        mount,
        TIPPECANOE_IMAGE,
        "tippecanoe",
        "-o",
        "/data/processed/india/tiles/national.pmtiles",
        "--force",
        "-Z",
        "3",
        "-z",
        str(MAX_ZOOM),
        "--no-tile-size-limit",
        "--simplification=4",
        "-L",
        "roads:/data/interim/tiles/road.geojsonseq",
        "-L",
        "rail:/data/interim/tiles/rail.geojsonseq",
        "-L",
        "urban_centres:/data/interim/tiles/urban_centres.geojsonseq",
        "--attribution",
        ("© OpenStreetMap contributors (ODbL); GHS-UCDB and GHS-POP © European Union"),
    ]
    subprocess.run(cmd, check=True)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build India's national vector tiles.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    counts = export_layers(data_dir)
    out = run_tippecanoe(data_dir)
    print(json.dumps({"features": counts, "pmtiles": str(out), "bytes": out.stat().st_size}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
