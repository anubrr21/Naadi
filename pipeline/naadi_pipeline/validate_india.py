import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from naadi_pipeline.download_india import GHS_TILES

UN_WPP_2024_INDIA_2025 = 1_463_865_525
UN_WPP_SOURCE = "UN World Population Prospects 2024, medium variant, India, mid-2025"
POPULATION_TOLERANCE = 0.05
MIN_ROAD_LCC_SHARE = 0.9
EXPECTED_MANIFEST = [
    "osm_india",
    "ghs_ucdb_r2024a_v1_2",
    "copernicus_dem_glo90_india",
    "protomaps_india",
    "datameet_country_india-composite_geojson",
    "datameet_states_admin2_shp",
    *[f"ghs_pop_e2025_{t.lower()}" for t in GHS_TILES],
]


@dataclass
class Check:
    name: str
    passed: bool
    detail: str

    def __post_init__(self) -> None:
        self.passed = bool(self.passed)


def check_manifest(data_dir: Path) -> list[Check]:
    path = data_dir / "MANIFEST.json"
    manifest: dict[str, Any] = json.loads(path.read_text("utf-8")) if path.exists() else {}
    out = []
    for key in EXPECTED_MANIFEST:
        entry = manifest.get(key)
        ok = bool(entry and entry.get("sha256") and (data_dir / entry["file"]).exists())
        out.append(Check(f"manifest: {key}", ok, entry["file"] if entry else "missing"))
    return out


def check_population(india: Path) -> list[Check]:
    report = json.loads((india / "build_report.json").read_text("utf-8")).get("population")
    if not report:
        return [Check("population built", False, "build_india_layers --only population not run")]
    total = report["india_total"]
    drift = (total - UN_WPP_2024_INDIA_2025) / UN_WPP_2024_INDIA_2025
    checks = [
        Check(
            "population: India total vs UN WPP 2024",
            abs(drift) <= POPULATION_TOLERANCE,
            f"GHS-POP {total:,.0f} vs {UN_WPP_SOURCE} {UN_WPP_2024_INDIA_2025:,} ({drift:+.2%})",
        ),
        Check(
            "population: no missing pixels",
            report["nodata_pixels"] == 0,
            f"{report['nodata_pixels']} no-data pixels",
        ),
    ]
    for res, value in report["h3_totals"].items():
        checks.append(
            Check(
                f"population: H3 {res} keeps the total",
                abs(value - total) < 1,
                f"{value:,.1f} vs {total:,.1f}",
            )
        )
    states = pd.read_csv(india / "population" / "state_totals.csv")
    checks.append(
        Check(
            "population: states add up to India",
            abs(states["population"].sum() - total) < 1,
            f"{len(states)} states and UTs",
        )
    )
    for res in report["h3_totals"]:
        frame = pd.read_parquet(india / "population" / f"h3_{res}.parquet")
        checks.append(
            Check(
                f"population: H3 {res} has no nulls or negatives",
                bool(frame["population"].notna().all() and (frame["population"] >= 0).all()),
                f"{len(frame):,} cells",
            )
        )
    return checks


def check_graph(india: Path) -> list[Check]:
    stats_path = india / "graph" / "stats.json"
    if not stats_path.exists():
        return [Check("graph built", False, "build_national_graph not run")]
    stats = json.loads(stats_path.read_text("utf-8"))
    road = stats["contracted"]["road"]
    checks = [
        Check(
            "graph: road network is mostly one connected piece",
            road["largest_component_share"] >= MIN_ROAD_LCC_SHARE,
            f"largest component holds {road['largest_component_share']:.1%} of road nodes",
        ),
    ]
    edges = gpd.read_parquet(india / "graph" / "edges.parquet")
    checks.append(
        Check(
            "graph: stored in EPSG:4326", edges.crs.to_epsg() == 4326, f"EPSG:{edges.crs.to_epsg()}"
        )
    )
    checks.append(
        Check(
            "graph: every edge has positive length",
            bool((edges["length_m"] > 0).all()),
            f"{len(edges):,} edges",
        )
    )
    return checks


def check_inside_india(india: Path, layer: str, path: Path) -> list[Check]:
    if not path.exists():
        return [Check(f"{layer} built", False, f"{path.name} missing")]
    points = gpd.read_parquet(path)
    country = gpd.read_parquet(india / "boundaries" / "country.parquet").union_all()
    outside = int((~points.geometry.within(country.buffer(0.01))).sum())
    return [
        Check(
            f"{layer}: stored in EPSG:4326",
            points.crs.to_epsg() == 4326,
            f"EPSG:{points.crs.to_epsg()}",
        ),
        Check(
            f"{layer}: every point inside India",
            outside == 0,
            f"{outside} of {len(points)} outside",
        ),
    ]


def run(data_dir: Path) -> list[Check]:
    india = data_dir / "processed" / "india"
    checks = check_manifest(data_dir)
    checks += check_population(india)
    checks += check_graph(india)
    checks += check_inside_india(india, "urban centres", india / "urban_centres.parquet")
    uc = json.loads((india / "build_report.json").read_text("utf-8")).get("urban_centres", {})
    if "off_road_graph" in uc:
        checks.append(
            Check(
                "urban centres: reported if more than 5 km from the road graph",
                True,
                f"{uc['off_road_graph']} of {uc['total_centres']} centres "
                f"({uc['off_road_graph_population']:,} people) are off the national road graph",
            )
        )
    tiles = india / "tiles" / "national.pmtiles"
    checks.append(
        Check(
            "tiles: national PMTiles built",
            tiles.exists() and tiles.stat().st_size > 0,
            f"{tiles.stat().st_size:,} bytes" if tiles.exists() else "missing",
        )
    )
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate India-wide processed data.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    checks = run(data_dir)
    failed = [c for c in checks if not c.passed]
    out = data_dir / "processed" / "india" / "validation_report.json"
    out.write_text(
        json.dumps({"passed": not failed, "checks": [asdict(c) for c in checks]}, indent=2) + "\n",
        "utf-8",
    )
    for c in checks:
        print(f"{'PASS' if c.passed else 'FAIL'}  {c.name}: {c.detail}")
    print(f"\n{len(checks) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
