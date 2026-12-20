import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import osmium

ROAD_CLASS = {
    "motorway": 1,
    "motorway_link": 1,
    "trunk": 2,
    "trunk_link": 2,
    "primary": 3,
    "primary_link": 3,
    "secondary": 4,
    "secondary_link": 4,
}
RAIL_CLASS = 10
EXCLUDED_RAIL_SERVICE = frozenset({"yard", "siding", "spur", "crossover"})
EARTH_RADIUS_M = 6371008.8


@dataclass
class Way:
    way_id: int
    mode: str
    klass: int
    refs: list[int]
    lons: list[float]
    lats: list[float]
    name: str | None
    ref: str | None


@dataclass
class Edge:
    u: int
    v: int
    mode: str
    klass: int
    length_m: float
    lons: list[float]
    lats: list[float]
    way_ids: list[int] = field(default_factory=list)
    names: set[str] = field(default_factory=set)
    refs: set[str] = field(default_factory=set)


def haversine_m(lons: np.ndarray, lats: np.ndarray) -> float:
    lon = np.radians(lons)
    lat = np.radians(lats)
    dlat = np.diff(lat)
    dlon = np.diff(lon)
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:-1]) * np.cos(lat[1:]) * np.sin(dlon / 2) ** 2
    return float(2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0, 1))).sum())


def transport_filter() -> osmium.filter.TagFilter:
    pairs = [("highway", k) for k in ROAD_CLASS] + [("railway", "rail")]
    return osmium.filter.TagFilter(*pairs)


def write_transport_extract(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part.pbf")
    with osmium.BackReferenceWriter(str(partial), ref_src=str(src), overwrite=True) as writer:
        for obj in osmium.FileProcessor(str(src), osmium.osm.WAY).with_filter(transport_filter()):
            writer.add(obj)
    partial.replace(dest)


def classify(tags: osmium.osm.TagList) -> tuple[str, int] | None:
    highway = tags.get("highway")
    if highway in ROAD_CLASS:
        return "road", ROAD_CLASS[highway]
    if tags.get("railway") == "rail" and tags.get("service") not in EXCLUDED_RAIL_SERVICE:
        return "rail", RAIL_CLASS
    return None


def read_ways(extract: Path) -> list[Way]:
    ways: list[Way] = []
    processor = osmium.FileProcessor(
        str(extract), osmium.osm.NODE | osmium.osm.WAY
    ).with_locations()
    for w in processor:
        if not isinstance(w, osmium.osm.Way):
            continue
        kind = classify(w.tags)
        if kind is None:
            continue
        refs, lons, lats = [], [], []
        for n in w.nodes:
            if not n.location.valid():
                continue
            refs.append(n.ref)
            lons.append(n.location.lon)
            lats.append(n.location.lat)
        if len(refs) < 2:
            continue
        ways.append(
            Way(w.id, kind[0], kind[1], refs, lons, lats, w.tags.get("name"), w.tags.get("ref"))
        )
    return ways


def split_into_edges(ways: list[Way]) -> list[Edge]:
    usage: dict[int, int] = defaultdict(int)
    for w in ways:
        for r in w.refs:
            usage[r] += 1
        usage[w.refs[0]] += 1
        usage[w.refs[-1]] += 1
    edges: list[Edge] = []

    def emit(w: Way, a: int, b: int) -> None:
        lons = w.lons[a : b + 1]
        lats = w.lats[a : b + 1]
        edges.append(
            Edge(
                u=w.refs[a],
                v=w.refs[b],
                mode=w.mode,
                klass=w.klass,
                length_m=haversine_m(np.array(lons), np.array(lats)),
                lons=list(lons),
                lats=list(lats),
                way_ids=[w.way_id],
                names={w.name} if w.name else set(),
                refs={w.ref} if w.ref else set(),
            )
        )

    for w in ways:
        start = 0
        for i in range(1, len(w.refs)):
            if usage[w.refs[i]] > 1 or i == len(w.refs) - 1:
                if w.refs[start] != w.refs[i]:
                    emit(w, start, i)
                elif i - start >= 2:
                    mid = (start + i) // 2
                    emit(w, start, mid)
                    emit(w, mid, i)
                start = i
    return edges


def _oriented(edge: Edge, start: int) -> tuple[list[float], list[float], int]:
    if edge.u == start:
        return edge.lons, edge.lats, edge.v
    return edge.lons[::-1], edge.lats[::-1], edge.u


def contract_degree_two(edges: list[Edge]) -> list[Edge]:
    incident: dict[int, list[int]] = defaultdict(list)
    for i, e in enumerate(edges):
        incident[e.u].append(i)
        incident[e.v].append(i)

    def through(node: int) -> bool:
        ids = incident[node]
        if len(ids) != 2 or ids[0] == ids[1]:
            return False
        a, b = edges[ids[0]], edges[ids[1]]
        return a.mode == b.mode

    used = [False] * len(edges)
    out: list[Edge] = []
    for i, e in enumerate(edges):
        if used[i]:
            continue
        if through(e.u) and through(e.v):
            continue
        start = e.u if not through(e.u) else e.v
        out.append(_walk(edges, incident, used, i, start, through))
    for i in range(len(edges)):
        if not used[i]:
            out.append(_walk(edges, incident, used, i, edges[i].u, lambda n: False))
    return out


def _walk(
    edges: list[Edge],
    incident: dict[int, list[int]],
    used: list[bool],
    first: int,
    start: int,
    through: Callable[[int], bool],
) -> Edge:
    lons, lats, node = _oriented(edges[first], start)
    lons, lats = list(lons), list(lats)
    seed = edges[first]
    merged = Edge(
        u=start,
        v=node,
        mode=seed.mode,
        klass=seed.klass,
        length_m=seed.length_m,
        lons=lons,
        lats=lats,
        way_ids=list(seed.way_ids),
        names=set(seed.names),
        refs=set(seed.refs),
    )
    used[first] = True
    current = first
    while node != start and through(node):
        nxt = next(j for j in incident[node] if j != current)
        if used[nxt]:
            break
        e = edges[nxt]
        more_lons, more_lats, node = _oriented(e, node)
        merged.lons.extend(more_lons[1:])
        merged.lats.extend(more_lats[1:])
        merged.length_m += e.length_m
        merged.klass = min(merged.klass, e.klass)
        merged.way_ids.extend(e.way_ids)
        merged.names |= e.names
        merged.refs |= e.refs
        used[nxt] = True
        current = nxt
    merged.v = node
    return merged


def component_sizes(edges: list[Edge]) -> list[int]:
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in edges:
        ru, rv = find(e.u), find(e.v)
        if ru != rv:
            parent[ru] = rv
    counts: dict[int, int] = defaultdict(int)
    for n in list(parent):
        counts[find(n)] += 1
    return sorted(counts.values(), reverse=True)


def degree_counts(edges: list[Edge]) -> dict[int, int]:
    deg: dict[int, int] = defaultdict(int)
    for e in edges:
        deg[e.u] += 1
        deg[e.v] += 1
    hist: dict[int, int] = defaultdict(int)
    for d in deg.values():
        hist[min(d, 6)] += 1
    return dict(sorted(hist.items()))


def km(x: float) -> float:
    return round(x / 1000, 1)


def length_by(edges: list[Edge], key: str) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for e in edges:
        totals[str(getattr(e, key))] += e.length_m
    return {k: km(v) for k, v in sorted(totals.items())}


def is_finite(e: Edge) -> bool:
    return math.isfinite(e.length_m) and e.length_m > 0
