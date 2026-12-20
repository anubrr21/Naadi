import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
from shapely.geometry import LineString, Point

from naadi_pipeline.download_india import OSM_DATE
from naadi_pipeline.osm_graph import (
    Edge,
    component_sizes,
    contract_degree_two,
    degree_counts,
    km,
    length_by,
    read_ways,
    split_into_edges,
    write_transport_extract,
)

CLASS_NAMES = {1: "motorway", 2: "trunk", 3: "primary", 4: "secondary", 10: "rail"}


def mode_stats(edges: list[Edge]) -> dict[str, Any]:
    sizes = component_sizes(edges)
    nodes = sum(sizes)
    return {
        "nodes": nodes,
        "edges": len(edges),
        "length_km": km(sum(e.length_m for e in edges)),
        "length_km_by_class": {
            CLASS_NAMES.get(int(k), k): v for k, v in length_by(edges, "klass").items()
        },
        "components": len(sizes),
        "largest_component_nodes": sizes[0] if sizes else 0,
        "largest_component_share": round(sizes[0] / nodes, 4) if nodes else 0.0,
        "degree_histogram": {
            ("6+" if k == 6 else str(k)): v for k, v in degree_counts(edges).items()
        },
    }


def to_frames(edges: list[Edge]) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    node_xy: dict[int, tuple[float, float]] = {}
    for e in edges:
        node_xy.setdefault(e.u, (e.lons[0], e.lats[0]))
        node_xy.setdefault(e.v, (e.lons[-1], e.lats[-1]))
    ids = np.array(sorted(node_xy), dtype=np.int64)
    nodes = gpd.GeoDataFrame(
        {"osm_node": ids},
        geometry=[Point(node_xy[i]) for i in ids],
        crs="EPSG:4326",
    )
    edge_frame = gpd.GeoDataFrame(
        {
            "u": np.array([e.u for e in edges], dtype=np.int64),
            "v": np.array([e.v for e in edges], dtype=np.int64),
            "mode": [e.mode for e in edges],
            "road_class": [CLASS_NAMES[e.klass] for e in edges],
            "length_m": np.array([round(e.length_m, 2) for e in edges]),
            "osm_ways": [",".join(str(w) for w in e.way_ids) for e in edges],
            "name": ["; ".join(sorted(e.names)) or None for e in edges],
            "ref": ["; ".join(sorted(e.refs)) or None for e in edges],
        },
        geometry=[LineString(zip(e.lons, e.lats, strict=True)) for e in edges],
        crs="EPSG:4326",
    )
    return nodes, edge_frame


def build(data_dir: Path) -> dict[str, Any]:
    pbf = data_dir / "raw" / "osm" / f"india-{OSM_DATE}.osm.pbf"
    if not pbf.exists():
        raise FileNotFoundError(f"Missing {pbf}. Run download_india --only osm first.")
    out = data_dir / "processed" / "india" / "graph"
    out.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    t = time.perf_counter()
    extract = data_dir / "interim" / "india-transport.osm.pbf"
    if not extract.exists():
        write_transport_extract(pbf, extract)
    timings["filter_s"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    ways = read_ways(extract)
    timings["read_s"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    raw = split_into_edges(ways)
    del ways
    timings["split_s"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    stats: dict[str, Any] = {"source": pbf.name, "raw": {}, "contracted": {}}
    contracted_all: list[Edge] = []
    for mode in ("road", "rail"):
        mode_raw = [e for e in raw if e.mode == mode]
        stats["raw"][mode] = mode_stats(mode_raw)
        contracted = contract_degree_two(mode_raw)
        stats["contracted"][mode] = mode_stats(contracted)
        drift = abs(stats["contracted"][mode]["length_km"] - stats["raw"][mode]["length_km"]) / max(
            stats["raw"][mode]["length_km"], 1e-9
        )
        if drift > 1e-6:
            raise RuntimeError(f"Contraction changed {mode} length by {drift:.2e}")
        contracted_all.extend(contracted)
    timings["contract_s"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    nodes, edges = to_frames(contracted_all)
    nodes.to_parquet(out / "nodes.parquet")
    edges.to_parquet(out / "edges.parquet")
    timings["write_s"] = round(time.perf_counter() - t, 1)

    stats["timings"] = timings
    (out / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", "utf-8")
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build India's national road and rail graph.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    print(json.dumps(build(Path(args.data_dir)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
