import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import osmium
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.strtree import STRtree

from naadi_pipeline.download_validation import KANTO_DATE
from naadi_pipeline.osm_graph import (
    contract_degree_two,
    read_ways,
    split_into_edges,
    write_transport_extract,
)

BBOX = (138.9, 35.0, 140.9, 36.7)
CITY_COUNT = 36
WARD_SUFFIX = "\u533a"
ENDPOINT_TOLERANCE_DEG = 0.01


def in_bbox(lon: float, lat: float) -> bool:
    west, south, east, north = BBOX
    return west <= lon <= east and south <= lat <= north


def read_cities(pbf: Path) -> list[dict[str, Any]]:
    rows = []
    tag_filter = osmium.filter.TagFilter(("place", "city"))
    for n in osmium.FileProcessor(str(pbf), osmium.osm.NODE).with_filter(tag_filter):
        if not isinstance(n, osmium.osm.Node) or not n.location.valid():
            continue
        lon, lat = n.location.lon, n.location.lat
        raw = (n.tags.get("population") or "").replace(",", "").strip()
        if not in_bbox(lon, lat) or not raw.isdigit():
            continue
        if (n.tags.get("name") or "").endswith(WARD_SUFFIX):
            continue
        rows.append(
            {
                "osm_id": n.id,
                "name": n.tags.get("name:en") or n.tags.get("name"),
                "lon": lon,
                "lat": lat,
                "osm_population_tag": int(raw),
            }
        )
    rows.sort(key=lambda r: -int(r["osm_population_tag"] or 0))
    return rows[:CITY_COUNT]


def read_coastline(pbf: Path) -> list[LineString]:
    lines = []
    processor = osmium.FileProcessor(str(pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations()
    processor = processor.with_filter(osmium.filter.TagFilter(("natural", "coastline")))
    for w in processor:
        if not isinstance(w, osmium.osm.Way):
            continue
        pts = [(n.location.lon, n.location.lat) for n in w.nodes if n.location.valid()]
        if len(pts) >= 2:
            lines.append(LineString(pts))
    return lines


def sea_crossings(cities: list[dict[str, Any]], coast: list[LineString]) -> list[list[int]]:
    tree = STRtree(coast)
    pairs = []
    for i in range(len(cities)):
        for j in range(i + 1, len(cities)):
            a = (cities[i]["lon"], cities[i]["lat"])
            b = (cities[j]["lon"], cities[j]["lat"])
            seg = LineString([a, b])
            core = (
                seg.interpolate(ENDPOINT_TOLERANCE_DEG),
                seg.interpolate(seg.length - ENDPOINT_TOLERANCE_DEG),
            )
            if seg.length <= 2 * ENDPOINT_TOLERANCE_DEG:
                continue
            inner = LineString([core[0], core[1]])
            hits = tree.query(inner, predicate="intersects")
            if len(hits) > 0:
                pairs.append([i, j])
    return pairs


def build(data_dir: Path) -> dict[str, Any]:
    pbf = data_dir / "raw" / "validation" / f"kanto-{KANTO_DATE}.osm.pbf"
    out = data_dir / "processed" / "validation" / "kanto"
    out.mkdir(parents=True, exist_ok=True)
    cities = read_cities(pbf)
    extract = data_dir / "interim" / "kanto-transport.osm.pbf"
    if not extract.exists():
        write_transport_extract(pbf, extract)
    rail = [e for e in split_into_edges(read_ways(extract)) if e.mode == "rail"]
    rail = contract_degree_two(rail)
    node_xy: dict[int, tuple[float, float]] = {}
    for e in rail:
        node_xy.setdefault(e.u, (e.lons[0], e.lats[0]))
        node_xy.setdefault(e.v, (e.lons[-1], e.lats[-1]))
    ids = sorted(node_xy)
    index = {nid: k for k, nid in enumerate(ids)}
    xy = np.array([node_xy[i] for i in ids])
    lat0 = np.radians(np.mean(xy[:, 1]))
    scale = np.array([np.cos(lat0), 1.0])
    dist, snapped = cKDTree(xy * scale).query(
        np.array([[c["lon"], c["lat"]] for c in cities]) * scale
    )
    for c, d, s in zip(cities, dist, snapped, strict=True):
        c["rail_node"] = int(s)
        c["rail_snap_km"] = round(float(d) * 111.32, 3)
    coast = read_coastline(pbf)
    payload = {
        "source": f"OpenStreetMap Kanto extract {KANTO_DATE} (Geofabrik), ODbL",
        "bbox": BBOX,
        "cities": cities,
        "sea_crossing_pairs": sea_crossings(cities, coast),
        "rail_nodes": [[round(x, 6), round(y, 6)] for x, y in xy.tolist()],
        "rail_edges": [[index[e.u], index[e.v], round(e.length_m, 1)] for e in rail],
    }
    (out / "kanto.json").write_text(json.dumps(payload) + "\n", "utf-8")
    return {
        "cities": len(cities),
        "rail_nodes": len(ids),
        "rail_edges": len(rail),
        "rail_km": round(sum(e.length_m for e in rail) / 1000, 1),
        "coastline_ways": len(coast),
        "sea_crossing_pairs": len(payload["sea_crossing_pairs"]),
        "max_rail_snap_km": max(c["rail_snap_km"] for c in cities),
        "city_names": [c["name"] for c in cities],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare Kanto data for the Tero reproduction.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    print(json.dumps(build(Path(args.data_dir)), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
