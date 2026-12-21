import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

from naadi.models import metrics as m
from naadi.models import tero
from naadi.models.candidates import build_candidates, haversine_m, local_xy
from naadi.models.demand import great_circle_matrix

MU_VALUES = (1.0, 1.5, 2.0)
SEEDS = (0, 1, 2)
STEPS = 4000
SEA_PENALTY = 3.0
TRANSFER_M = 400.0


def load(data_dir: Path) -> dict[str, Any]:
    path = data_dir / "processed" / "validation" / "kanto" / "kanto.json"
    data: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return data


def candidates_with_sea_penalty(data: dict[str, Any]) -> tuple[m.Network, np.ndarray]:
    lons = np.array([c["lon"] for c in data["cities"]])
    lats = np.array([c["lat"] for c in data["cities"]])
    cand = build_candidates(lons, lats)
    sea = {tuple(p) for p in data["sea_crossing_pairs"]}
    flagged = np.array([(int(a), int(b)) in sea for a, b in zip(cand.u, cand.v, strict=True)])
    return m.Network(lons.size, cand.u, cand.v, cand.length_m), flagged


def rail_serving_network(data: dict[str, Any]) -> tuple[m.Network, np.ndarray]:
    nodes = np.array(data["rail_nodes"])
    edges = np.array(data["rail_edges"])
    u, v, w = edges[:, 0].astype(np.int64), edges[:, 1].astype(np.int64), edges[:, 2]
    _, label = connected_components(m.Network(nodes.shape[0], u, v, w).adjacency(), directed=False)
    pairs = cKDTree(local_xy(nodes[:, 0], nodes[:, 1])).query_pairs(
        TRANSFER_M, output_type="ndarray"
    )
    pairs = pairs[label[pairs[:, 0]] != label[pairs[:, 1]]]
    tw = haversine_m(
        nodes[pairs[:, 0], 0], nodes[pairs[:, 0], 1], nodes[pairs[:, 1], 0], nodes[pairs[:, 1], 1]
    )
    tw = np.maximum(tw, 1.0)
    u = np.concatenate([u, pairs[:, 0].astype(np.int64)])
    v = np.concatenate([v, pairs[:, 1].astype(np.int64)])
    w = np.concatenate([w, tw])
    full = m.Network(nodes.shape[0], u, v, w)
    _, joined = connected_components(full.adjacency(), directed=False)
    main = np.bincount(joined).argmax()
    main_nodes = np.nonzero(joined == main)[0]
    city_lon = np.array([c["lon"] for c in data["cities"]])
    city_lat = np.array([c["lat"] for c in data["cities"]])
    origin = np.concatenate([nodes[:, :2], np.column_stack([city_lon, city_lat])])
    xy = local_xy(origin[:, 0], origin[:, 1])
    _, nearest = cKDTree(xy[main_nodes]).query(xy[nodes.shape[0] :])
    terminals = main_nodes[nearest].astype(np.int64)
    snap = haversine_m(city_lon, city_lat, nodes[terminals, 0], nodes[terminals, 1])
    data["rail_snap_max_km"] = round(float(snap.max()) / 1000, 2)
    _, pred = dijkstra(
        full.adjacency(), directed=False, indices=terminals, return_predecessors=True
    )
    edge_of: dict[tuple[int, int], int] = {}
    for i, (a, b, length) in enumerate(zip(u.tolist(), v.tolist(), w.tolist(), strict=True)):
        key = (min(a, b), max(a, b))
        if key not in edge_of or length < w[edge_of[key]]:
            edge_of[key] = i
    used = np.zeros(u.size, dtype=bool)
    for row, _src in enumerate(terminals):
        for dst in terminals:
            node = int(dst)
            while pred[row, node] >= 0:
                prev = int(pred[row, node])
                used[edge_of[(min(prev, node), max(prev, node))]] = True
                node = prev
    return full.subset(used), terminals


def straightened(net: m.Network, nodes: np.ndarray) -> m.Network:
    length = haversine_m(nodes[net.u, 0], nodes[net.u, 1], nodes[net.v, 0], nodes[net.v, 1])
    return m.Network(net.n, net.u, net.v, np.maximum(length, 1.0))


def score(net: m.Network, terminals: np.ndarray, straight: np.ndarray) -> dict[str, float]:
    s = m.score(net, terminals, straight)
    s["algebraic_connectivity"] = m.algebraic_connectivity(net, weighted=False)
    return s


def relative(s: dict[str, float], mst: dict[str, float]) -> dict[str, float]:
    return {
        "cost_vs_mst": s["total_length"] / mst["total_length"],
        "efficiency_vs_mst": s["global_efficiency"] / mst["global_efficiency"],
        "fault_tolerance": s["fault_tolerance"],
        "detour_index": s["detour_index"],
        "disconnected_pairs": s["disconnected_pairs"],
    }


def run(data_dir: Path) -> dict[str, Any]:
    data = load(data_dir)
    lons = np.array([c["lon"] for c in data["cities"]])
    lats = np.array([c["lat"] for c in data["cities"]])
    straight = great_circle_matrix(lons, lats)
    cities = np.arange(lons.size, dtype=np.int64)
    cand, flagged = candidates_with_sea_penalty(data)
    model_length = cand.length / 1000.0 * np.where(flagged, SEA_PENALTY, 1.0)
    graph = tero.Graph(cand.n, cand.u, cand.v, model_length)

    mst_net = cand.subset(m.minimum_spanning(cand))
    steiner_net = cand.subset(m.steiner(cand, cities))
    mst = score(mst_net, cities, straight)
    rows: dict[str, Any] = {
        "MST": relative(mst, mst),
        "Steiner (KMB)": relative(score(steiner_net, cities, straight), mst),
        "Candidate links (all)": relative(score(cand, cities, straight), mst),
    }
    rail_net, rail_terminals = rail_serving_network(data)
    rail = score(rail_net, rail_terminals, straight)
    rows["Real rail (OSM, lines serving the 36 cities)"] = relative(rail, mst)
    rail_nodes = np.array(data["rail_nodes"])
    rows["Real rail, straight-line link lengths"] = relative(
        score(straightened(rail_net, rail_nodes), rail_terminals, straight), mst
    )

    slime_runs = []
    for mu in MU_VALUES:
        for seed in SEEDS:
            params = tero.Params(
                mode="pairs",
                response="sigmoid",
                mu=mu,
                flux=2.0,
                dt=0.05,
                max_steps=STEPS,
                tol=1e-7,
                threshold=1e-3,
                seed=seed,
            )
            t0 = time.perf_counter()
            res = tero.run(graph, cities, params)
            kept = cand.subset(res.kept)
            r = relative(score(kept, cities, straight), mst)
            r.update(
                {
                    "mu": mu,
                    "seed": seed,
                    "steps": res.steps,
                    "converged": res.converged,
                    "edges_kept": int(res.kept.sum()),
                    "seconds": round(time.perf_counter() - t0, 1),
                }
            )
            slime_runs.append(r)
    for mu in MU_VALUES:
        runs = [r for r in slime_runs if r["mu"] == mu]
        rows[f"Tero model, mu = {mu}"] = {
            k: float(np.mean([r[k] for r in runs]))
            for k in (
                "cost_vs_mst",
                "efficiency_vs_mst",
                "fault_tolerance",
                "detour_index",
                "disconnected_pairs",
            )
        }
    result = {
        "cities": [c["name"] for c in data["cities"]],
        "candidate_links": int(cand.u.size),
        "links_touching_coastline": int(flagged.sum()),
        "sea_penalty": SEA_PENALTY,
        "rail_network_km": round(float(rail_net.length.sum()) / 1000, 1),
        "rail_snap_max_km": data["rail_snap_max_km"],
        "rail_transfer_m": TRANSFER_M,
        "mst_km": round(mst["total_length"] / 1000, 1),
        "rows": rows,
        "slime_runs": slime_runs,
    }
    out = data_dir / "processed" / "validation" / "kanto" / "results.json"
    out.write_text(json.dumps(result, indent=2) + "\n", "utf-8")
    return result


def table(result: dict[str, Any]) -> str:
    lines = [
        "| Network | Cost / MST | Efficiency / MST | Fault tolerance | Detour index |",
        "|---|---|---|---|---|",
    ]
    for name, r in result["rows"].items():
        lines.append(
            f"| {name} | {r['cost_vs_mst']:.2f} | {r['efficiency_vs_mst']:.2f} | "
            f"{r['fault_tolerance']:.2f} | {r['detour_index']:.2f} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproduce Tero et al. (2010) on Kanto.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    result = run(Path(args.data_dir))
    print(table(result))
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("rows", "slime_runs")},
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
