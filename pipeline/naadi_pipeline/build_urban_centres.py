import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import h3.api.basic_int as h3i
import numpy as np
import osmium
import pandas as pd
from scipy.spatial import cKDTree

from naadi_pipeline.download_india import OSM_DATE

UCDB_ZIP = Path("raw") / "ghs-ucdb" / "GHS_UCDB_GLOBE_R2024A_V1_2.zip"
UCDB_GPKG = "GHS_UCDB_GLOBE_R2024A.gpkg"
UCDB_LAYER = "GHSL_UCDB_THEME_GENERAL_CHARACTERISTICS_GLOBE_R2024A"
METRIC_CRS = 7755
OSM_PLACE_TYPES = ("city", "town")
TOWN_CATCHMENT_M = 10_000
ON_GRAPH_MAX_SNAP_M = 5_000


def read_ucdb(data_dir: Path, india: Any) -> tuple[gpd.GeoDataFrame, gpd.GeoSeries]:
    uri = f"/vsizip/{(data_dir / UCDB_ZIP).as_posix()}/{UCDB_GPKG}"
    polys = gpd.read_file(uri, layer=UCDB_LAYER)
    points = gpd.read_file(uri, layer="UC_centroids").to_crs(4326)
    lookup = dict(zip(points["ID_UC_G0"], points.geometry, strict=True))
    if polys["ID_UC_G0"].map(lookup).isna().any():
        raise ValueError("Some urban centres have no centroid in UC_centroids")
    centres = gpd.GeoDataFrame(
        {
            "source": "GHS-UCDB R2024A",
            "source_id": polys["ID_UC_G0"].astype(str),
            "name": polys["GC_UCN_MAI_2025"].astype(str),
            "population": polys["GC_POP_TOT_2025"].astype(float),
            "area_km2": polys["GC_UCA_KM2_2025"].astype(float),
        },
        geometry=polys["ID_UC_G0"].map(lookup).to_numpy(),
        crs="EPSG:4326",
    )
    footprints = polys.to_crs(4326).geometry
    inside = centres.geometry.within(india)
    centres = centres[inside].reset_index(drop=True)
    return centres, footprints[inside.to_numpy()].reset_index(drop=True)


def read_osm_places(pbf: Path) -> gpd.GeoDataFrame:
    rows = []
    tag_filter = osmium.filter.TagFilter(*[("place", t) for t in OSM_PLACE_TYPES])
    for n in osmium.FileProcessor(str(pbf), osmium.osm.NODE).with_filter(tag_filter):
        if not isinstance(n, osmium.osm.Node) or not n.location.valid():
            continue
        name = n.tags.get("name:en") or n.tags.get("name")
        if not name:
            continue
        rows.append(
            {
                "osm_id": n.id,
                "name": name,
                "place": n.tags.get("place"),
                "lon": n.location.lon,
                "lat": n.location.lat,
            }
        )
    frame = pd.DataFrame(rows)
    return gpd.GeoDataFrame(
        frame, geometry=gpd.points_from_xy(frame["lon"], frame["lat"]), crs="EPSG:4326"
    )


def town_catchments(
    towns: gpd.GeoDataFrame, cells: pd.DataFrame, footprints: gpd.GeoSeries
) -> np.ndarray:
    lat_lng = np.array([h3i.cell_to_latlng(h3i.str_to_int(c)) for c in cells["h3"]])
    cell_points = gpd.GeoSeries(gpd.points_from_xy(lat_lng[:, 1], lat_lng[:, 0]), crs="EPSG:4326")
    in_ucdb = cell_points.within(footprints.union_all()).to_numpy()
    cell_xy = np.column_stack([cell_points.to_crs(METRIC_CRS).x, cell_points.to_crs(METRIC_CRS).y])
    town_m = towns.to_crs(METRIC_CRS)
    tree = cKDTree(np.column_stack([town_m.geometry.x, town_m.geometry.y]))
    dist, owner = tree.query(cell_xy, distance_upper_bound=TOWN_CATCHMENT_M)
    keep = np.isfinite(dist) & ~in_ucdb
    totals = np.bincount(
        owner[keep], weights=cells["population"].to_numpy()[keep], minlength=len(towns)
    )
    return totals


def snap(points: gpd.GeoDataFrame, nodes: gpd.GeoDataFrame) -> tuple[np.ndarray, np.ndarray]:
    node_m = nodes.to_crs(METRIC_CRS)
    pts_m = points.to_crs(METRIC_CRS)
    tree = cKDTree(np.column_stack([node_m.geometry.x, node_m.geometry.y]))
    dist, idx = tree.query(np.column_stack([pts_m.geometry.x, pts_m.geometry.y]))
    return nodes["osm_node"].to_numpy()[idx], dist


def build(data_dir: Path) -> dict[str, Any]:
    india_dir = data_dir / "processed" / "india"
    india = gpd.read_parquet(india_dir / "boundaries" / "country.parquet").union_all()
    ucdb, footprints = read_ucdb(data_dir, india)

    places = read_osm_places(data_dir / "raw" / "osm" / f"india-{OSM_DATE}.osm.pbf")
    places = places[places.geometry.within(india)]
    outside = ~places.geometry.within(footprints.union_all())
    towns = places[outside.to_numpy()].reset_index(drop=True)
    cells = pd.read_parquet(india_dir / "population" / "h3_res8.parquet")
    towns["population"] = town_catchments(towns, cells, footprints)
    towns = towns[towns["population"] > 0]
    osm_centres = gpd.GeoDataFrame(
        {
            "source": "OpenStreetMap place + GHS-POP catchment",
            "source_id": "node/" + towns["osm_id"].astype(str),
            "name": towns["name"],
            "population": towns["population"].round(),
            "area_km2": np.nan,
        },
        geometry=towns.geometry.to_numpy(),
        crs="EPSG:4326",
    )
    centres = pd.concat([ucdb, osm_centres], ignore_index=True)
    centres = gpd.GeoDataFrame(centres, geometry="geometry", crs="EPSG:4326")

    nodes = gpd.read_parquet(india_dir / "graph" / "nodes.parquet")
    edges = pd.read_parquet(india_dir / "graph" / "edges.parquet", columns=["u", "v", "mode"])
    road_ids = np.unique(edges.loc[edges["mode"] == "road", ["u", "v"]].to_numpy())
    road_nodes = nodes[nodes["osm_node"].isin(road_ids)].reset_index(drop=True)
    centres["graph_node"], centres["snap_distance_m"] = snap(centres, road_nodes)
    centres["on_road_graph"] = centres["snap_distance_m"] <= ON_GRAPH_MAX_SNAP_M
    centres.to_parquet(india_dir / "urban_centres.parquet")

    stats = {
        "ucdb_centres": len(ucdb),
        "ucdb_population": round(float(ucdb["population"].sum())),
        "osm_towns_outside_ucdb": len(osm_centres),
        "osm_towns_population": round(float(osm_centres["population"].sum())),
        "total_centres": len(centres),
        "off_road_graph": int((~centres["on_road_graph"]).sum()),
        "off_road_graph_population": round(
            float(centres.loc[~centres["on_road_graph"], "population"].sum())
        ),
        "snap_distance_m": {
            "median": round(float(np.median(centres["snap_distance_m"])), 1),
            "p95": round(float(np.percentile(centres["snap_distance_m"], 95)), 1),
            "max": round(float(centres["snap_distance_m"].max()), 1),
        },
        "largest": centres.nlargest(10, "population")[["name", "population"]]
        .assign(population=lambda f: f["population"].round().astype(int))
        .to_dict("records"),
    }
    report_path = india_dir / "build_report.json"
    report = json.loads(report_path.read_text("utf-8")) if report_path.exists() else {}
    report["urban_centres"] = stats
    report_path.write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build India's urban centres.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    print(json.dumps(build(Path(args.data_dir)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
