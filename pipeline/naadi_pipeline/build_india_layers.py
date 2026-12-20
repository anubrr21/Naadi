import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import geopandas as gpd
import h3.api.basic_int as h3i
import pandas as pd

from naadi_pipeline import dem
from naadi_pipeline.download_india import GHS_TILES, INDIA_BBOX
from naadi_pipeline.population_h3 import COARSE_RES, FINE_RES, aggregate_tiles, coarsen

DATAMEET = Path("raw") / "datameet"
WEB_SIMPLIFY_DEG = 0.002


def india_out(data_dir: Path) -> Path:
    out = data_dir / "processed" / "india"
    out.mkdir(parents=True, exist_ok=True)
    return out


def build_boundaries(data_dir: Path) -> dict[str, Any]:
    out = india_out(data_dir) / "boundaries"
    out.mkdir(exist_ok=True)
    country = gpd.read_file(data_dir / DATAMEET / "Country" / "india-composite.geojson")
    states = gpd.read_file(data_dir / DATAMEET / "States" / "Admin2.shp")
    districts = gpd.read_file(data_dir / DATAMEET / "Districts" / "Census_2011" / "2011_Dist.shp")
    result: dict[str, Any] = {}
    for name, frame in (("country", country), ("states", states), ("districts_2011", districts)):
        frame = frame.to_crs(4326)
        frame["geometry"] = frame.geometry.make_valid()
        frame.to_parquet(out / f"{name}.parquet")
        web = frame.copy()
        web["geometry"] = web.geometry.simplify(WEB_SIMPLIFY_DEG, preserve_topology=True)
        web.to_file(out / f"{name}.web.geojson", driver="GeoJSON")
        result[name] = {"features": len(frame), "invalid_after_fix": int((~frame.is_valid).sum())}
    return result


def build_population(data_dir: Path) -> dict[str, Any]:
    out = india_out(data_dir) / "population"
    out.mkdir(exist_ok=True)
    tiles = [
        data_dir / "raw" / "ghs-pop" / f"GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_{t}.zip"
        for t in GHS_TILES
    ]
    missing = [t.name for t in tiles if not t.exists()]
    if missing:
        raise FileNotFoundError(f"Missing population tiles: {missing}")
    states = gpd.read_file(data_dir / DATAMEET / "States" / "Admin2.shp")
    t = time.perf_counter()
    agg = aggregate_tiles(tiles, states)
    levels = {FINE_RES: agg.cells, **{r: coarsen(agg.cells, r) for r in COARSE_RES}}
    totals: dict[str, float] = {}
    for res, cells in levels.items():
        frame = pd.DataFrame(
            {
                "h3": [h3i.int_to_str(c) for c in cells],
                "population": list(cells.values()),
            }
        )
        frame.to_parquet(out / f"h3_res{res}.parquet", index=False)
        totals[f"res{res}"] = float(frame["population"].sum())
    state_frame = pd.DataFrame(
        sorted(agg.state_totals.items(), key=lambda kv: -kv[1]), columns=["state", "population"]
    )
    state_frame.to_csv(out / "state_totals.csv", index=False)
    return {
        "india_total": agg.india_total,
        "outside_india_in_tiles": agg.outside_total,
        "nodata_pixels": agg.nodata_pixels,
        "h3_totals": totals,
        "h3_cells": {f"res{r}": len(c) for r, c in levels.items()},
        "states": len(agg.state_totals),
        "seconds": round(time.perf_counter() - t, 1),
    }


def build_dem(data_dir: Path) -> dict[str, Any]:
    out = india_out(data_dir) / "terrain"
    names = json.loads((data_dir / "raw" / "dem90" / "tiles.json").read_text("utf-8"))
    tiles = [data_dir / "raw" / "dem90" / f"{n}.tif" for n in names]
    missing = [t.name for t in tiles if not t.exists()]
    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} DEM tiles, e.g. {missing[:3]}")
    t = time.perf_counter()
    elevation, transform = dem.mosaic(tiles, INDIA_BBOX)
    slope = dem.slope_degrees(elevation, transform)
    dem.write_cog(out / "elevation_national.tif", elevation, transform)
    dem.write_cog(out / "slope_national.tif", slope, transform)
    return {
        "tiles": len(tiles),
        "resolution_deg": dem.NATIONAL_RES_DEG,
        "shape": list(elevation.shape),
        "elevation_m": dem.stats(elevation),
        "slope_deg": dem.stats(slope),
        "seconds": round(time.perf_counter() - t, 1),
    }


STEPS = {"boundaries": build_boundaries, "population": build_population, "dem": build_dem}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build India-wide layers.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    parser.add_argument("--only", choices=list(STEPS), action="append")
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    report_path = india_out(data_dir) / "build_report.json"
    report: dict[str, Any] = (
        json.loads(report_path.read_text("utf-8")) if report_path.exists() else {}
    )
    for step in args.only or list(STEPS):
        print(f"== {step}", flush=True)
        report[step] = STEPS[step](data_dir)
        report_path.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
        print(json.dumps(report[step], indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
