from dataclasses import dataclass
from typing import Literal

import networkx as nx
import numpy as np
import numpy.typing as npt
import scipy.sparse as sp
from scipy.linalg import eigh
from scipy.sparse.csgraph import dijkstra, minimum_spanning_tree
from scipy.sparse.linalg import eigsh

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
DENSE_EIGEN_MAX = 2_000


@dataclass(frozen=True)
class Network:
    n: int
    u: IntArray
    v: IntArray
    length: FloatArray

    def adjacency(self) -> sp.csr_matrix:
        w = np.concatenate([self.length, self.length])
        rows = np.concatenate([self.u, self.v])
        cols = np.concatenate([self.v, self.u])
        return sp.coo_matrix((w, (rows, cols)), shape=(self.n, self.n)).tocsr()

    def to_networkx(self) -> nx.Graph:
        g = nx.Graph()
        g.add_nodes_from(range(self.n))
        for a, b, w in zip(self.u.tolist(), self.v.tolist(), self.length.tolist(), strict=True):
            if g.has_edge(a, b):
                g[a][b]["length"] = min(g[a][b]["length"], w)
            else:
                g.add_edge(a, b, length=w)
        return g

    def subset(self, keep: npt.NDArray[np.bool_]) -> "Network":
        return Network(self.n, self.u[keep], self.v[keep], self.length[keep])


def total_length(net: Network) -> float:
    return float(net.length.sum())


def terminal_distances(net: Network, terminals: IntArray) -> FloatArray:
    d: FloatArray = dijkstra(net.adjacency(), directed=False, indices=terminals)[:, terminals]
    return d


def global_efficiency(net: Network, terminals: IntArray) -> float:
    k = terminals.size
    if k < 2:
        return 0.0
    d = terminal_distances(net, terminals)
    off = ~np.eye(k, dtype=bool)
    with np.errstate(divide="ignore"):
        inv = np.where(np.isfinite(d) & off & (d > 0), 1.0 / d, 0.0)
    return float(inv.sum() / (k * (k - 1)))


def detour_index(
    net: Network, terminals: IntArray, straight: FloatArray, weights: FloatArray | None = None
) -> float:
    d = terminal_distances(net, terminals)
    k = terminals.size
    off = ~np.eye(k, dtype=bool)
    valid = off & np.isfinite(d) & (straight > 0)
    if not valid.any():
        return float("nan")
    ratio = np.where(valid, d / np.where(straight > 0, straight, 1.0), 0.0)
    w = np.ones((k, k)) if weights is None else np.outer(weights, weights)
    w = np.where(valid, w, 0.0)
    return float((ratio * w).sum() / w.sum())


def disconnected_pairs(net: Network, terminals: IntArray) -> int:
    d = terminal_distances(net, terminals)
    return int((~np.isfinite(d)).sum() // 2)


def fault_tolerance(
    net: Network, terminals: IntArray, weighting: Literal["length", "count"] = "length"
) -> float:
    g = net.to_networkx()
    terminal_set = set(terminals.tolist())
    harmful = 0.0
    total = 0.0
    weight = {frozenset((a, b)): d["length"] for a, b, d in g.edges(data=True)}
    for a, b in g.edges():
        total += weight[frozenset((a, b))] if weighting == "length" else 1.0
    for a, b in nx.bridges(g):
        g.remove_edge(a, b)
        side = nx.node_connected_component(g, a)
        g.add_edge(a, b, length=weight[frozenset((a, b))])
        inside = len(terminal_set & side)
        if 0 < inside < len(terminal_set):
            harmful += weight[frozenset((a, b))] if weighting == "length" else 1.0
    return 1.0 - harmful / total if total > 0 else 0.0


def algebraic_connectivity(net: Network, weighted: bool = False) -> float:
    if net.u.size == 0:
        return 0.0
    used, inverse = np.unique(np.concatenate([net.u, net.v]), return_inverse=True)
    m = used.size
    cu, cv = inverse[: net.u.size], inverse[net.u.size :]
    w = (1.0 / net.length) if weighted else np.ones_like(net.length)
    rows = np.concatenate([cu, cv, cu, cv])
    cols = np.concatenate([cv, cu, cu, cv])
    vals = np.concatenate([-w, -w, w, w])
    lap = sp.coo_matrix((vals, (rows, cols)), shape=(m, m)).tocsr()
    if m < 2:
        return 0.0
    if m <= DENSE_EIGEN_MAX:
        values = eigh(lap.toarray(), eigvals_only=True, subset_by_index=[0, 1])
    else:
        values = np.sort(eigsh(lap, k=2, sigma=-1e-6, which="LM", return_eigenvectors=False))
    return float(max(values[1], 0.0))


def edge_betweenness(net: Network, sample: int | None = None, seed: int = 0) -> FloatArray:
    g = net.to_networkx()
    k = None if sample is None or sample >= net.n else sample
    scores = nx.edge_betweenness_centrality(g, k=k, weight="length", normalized=True, seed=seed)
    out = np.array(
        [scores.get((a, b), scores.get((b, a), 0.0)) for a, b in zip(net.u, net.v, strict=True)]
    )
    return out


def bridges_and_articulation(net: Network) -> tuple[list[tuple[int, int]], list[int]]:
    g = net.to_networkx()
    return [tuple(sorted(e)) for e in nx.bridges(g)], sorted(nx.articulation_points(g))


def minimum_spanning(net: Network) -> npt.NDArray[np.bool_]:
    tree = minimum_spanning_tree(sp.triu(net.adjacency()).tocsr()).tocoo()
    chosen = {
        (min(a, b), max(a, b)) for a, b in zip(tree.row.tolist(), tree.col.tolist(), strict=True)
    }
    keep = np.zeros(net.u.size, dtype=bool)
    taken: set[tuple[int, int]] = set()
    order = np.argsort(net.length, kind="stable")
    for i in order:
        key = (int(min(net.u[i], net.v[i])), int(max(net.u[i], net.v[i])))
        if key in chosen and key not in taken:
            keep[i] = True
            taken.add(key)
    return keep


def steiner(
    net: Network, terminals: IntArray, method: Literal["kou", "mehlhorn"] = "kou"
) -> npt.NDArray[np.bool_]:
    g = net.to_networkx()
    piece = nx.node_connected_component(g, int(terminals[0]))
    if not set(terminals.tolist()) <= piece:
        raise ValueError("all terminals must lie in one connected piece of the network")
    tree = nx.algorithms.approximation.steiner_tree(
        g.subgraph(piece).copy(), terminals.tolist(), weight="length", method=method
    )
    chosen = {frozenset(e) for e in tree.edges()}
    keep = np.zeros(net.u.size, dtype=bool)
    taken: set[frozenset[int]] = set()
    for i in np.argsort(net.length, kind="stable"):
        key = frozenset((int(net.u[i]), int(net.v[i])))
        if key in chosen and key not in taken:
            keep[i] = True
            taken.add(key)
    return keep


def score(
    net: Network,
    terminals: IntArray,
    straight: FloatArray,
    population: FloatArray | None = None,
) -> dict[str, float]:
    return {
        "total_length": total_length(net),
        "global_efficiency": global_efficiency(net, terminals),
        "fault_tolerance": fault_tolerance(net, terminals),
        "detour_index": detour_index(net, terminals, straight, population),
        "algebraic_connectivity": algebraic_connectivity(net),
        "disconnected_pairs": float(disconnected_pairs(net, terminals)),
    }
