import math

import networkx as nx
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from naadi.models.candidates import build_candidates, delaunay_edges, haversine_m, terrain_cost
from naadi.models.metrics import (
    Network,
    algebraic_connectivity,
    bridges_and_articulation,
    detour_index,
    disconnected_pairs,
    edge_betweenness,
    fault_tolerance,
    global_efficiency,
    minimum_spanning,
    steiner,
    total_length,
)


def net(n: int, edges: list[tuple[int, int, float]]) -> Network:
    u, v, w = zip(*edges, strict=True)
    return Network(n, np.array(u), np.array(v), np.array(w, dtype=float))


def cycle(n: int) -> Network:
    return net(n, [(i, (i + 1) % n, 1.0) for i in range(n)])


def path(n: int) -> Network:
    return net(n, [(i, i + 1, 1.0) for i in range(n - 1)])


def complete(n: int) -> Network:
    return net(n, [(i, j, 1.0) for i in range(n) for j in range(i + 1, n)])


def all_nodes(n: int) -> np.ndarray:
    return np.arange(n)


def test_total_length() -> None:
    assert total_length(net(3, [(0, 1, 2.5), (1, 2, 4.0)])) == 6.5


def test_efficiency_of_complete_graph_is_one() -> None:
    assert global_efficiency(complete(6), all_nodes(6)) == pytest.approx(1.0)


def test_efficiency_of_a_path_by_hand() -> None:
    expected = (2 * (1 + 1 + 1 / 2)) / (3 * 2)
    assert global_efficiency(path(3), all_nodes(3)) == pytest.approx(expected)


def test_efficiency_matches_networkx_on_random_graphs() -> None:
    g = nx.gnp_random_graph(25, 0.2, seed=4)
    edges = [(a, b, 1.0) for a, b in g.edges]
    assert global_efficiency(net(25, edges), all_nodes(25)) == pytest.approx(
        nx.global_efficiency(g)
    )


def test_fault_tolerance_of_cycle_tree_and_mixed() -> None:
    assert fault_tolerance(cycle(6), all_nodes(6)) == 1.0
    assert fault_tolerance(path(5), all_nodes(5)) == 0.0
    mixed = net(5, [(0, 1, 1.0), (1, 2, 1.0), (2, 0, 1.0), (2, 3, 2.0), (3, 4, 1.0)])
    assert fault_tolerance(mixed, all_nodes(5)) == pytest.approx(1 - 3 / 6)
    assert fault_tolerance(mixed, all_nodes(5), weighting="count") == pytest.approx(1 - 2 / 5)


def test_fault_tolerance_ignores_bridges_that_cut_off_no_terminal() -> None:
    spur = net(4, [(0, 1, 1.0), (1, 2, 1.0), (2, 0, 1.0), (2, 3, 1.0)])
    assert fault_tolerance(spur, np.array([0, 1, 2])) == 1.0
    assert fault_tolerance(spur, np.array([0, 3])) == pytest.approx(0.75)


def test_detour_index() -> None:
    n = path(3)
    straight = np.array([[0, 1, 1.5], [1, 0, 1], [1.5, 1, 0]])
    expected = (1 + 2 / 1.5 + 1) * 2 / 6
    assert detour_index(n, all_nodes(3), straight) == pytest.approx(expected)
    w = np.array([1.0, 0.0, 1.0])
    assert detour_index(n, all_nodes(3), straight, w) == pytest.approx(2 / 1.5)


def test_disconnected_pairs() -> None:
    assert disconnected_pairs(net(4, [(0, 1, 1.0), (2, 3, 1.0)]), all_nodes(4)) == 4


@pytest.mark.parametrize("n", [3, 5, 9])
def test_algebraic_connectivity_known_values(n: int) -> None:
    assert algebraic_connectivity(path(n)) == pytest.approx(2 * (1 - math.cos(math.pi / n)))
    assert algebraic_connectivity(complete(n)) == pytest.approx(n)
    assert algebraic_connectivity(cycle(n)) == pytest.approx(2 * (1 - math.cos(2 * math.pi / n)))


def test_algebraic_connectivity_ignores_unused_nodes_and_sees_splits() -> None:
    assert algebraic_connectivity(Network(10, np.array([0, 1]), np.array([1, 2]), np.ones(2))) > 0
    split = net(4, [(0, 1, 1.0), (2, 3, 1.0)])
    assert algebraic_connectivity(split) == pytest.approx(0.0, abs=1e-9)


def test_edge_betweenness_matches_networkx() -> None:
    g = nx.karate_club_graph()
    edges = [(a, b, 1.0) for a, b in g.edges]
    ours = edge_betweenness(net(g.number_of_nodes(), edges))
    theirs = nx.edge_betweenness_centrality(g, normalized=True)
    for i, (a, b, _) in enumerate(edges):
        assert ours[i] == pytest.approx(theirs.get((a, b), theirs.get((b, a))))


def test_bridges_and_articulation_points() -> None:
    mixed = net(5, [(0, 1, 1.0), (1, 2, 1.0), (2, 0, 1.0), (2, 3, 2.0), (3, 4, 1.0)])
    bridges, cuts = bridges_and_articulation(mixed)
    assert sorted(bridges) == [(2, 3), (3, 4)]
    assert cuts == [2, 3]


def test_minimum_spanning_tree_by_hand() -> None:
    square = net(4, [(0, 1, 1.0), (1, 2, 2.0), (2, 3, 1.0), (3, 0, 3.0), (0, 2, 2.5)])
    keep = minimum_spanning(square)
    assert keep.sum() == 3
    assert total_length(square.subset(keep)) == 4.0


@settings(max_examples=30, deadline=None)
@given(st.integers(0, 2**31 - 1))
def test_mst_matches_networkx(seed: int) -> None:
    rng = np.random.default_rng(seed)
    g = nx.connected_watts_strogatz_graph(20, 4, 0.3, seed=seed)
    edges = [(a, b, float(rng.uniform(1, 9))) for a, b in g.edges]
    for a, b, w in edges:
        g[a][b]["weight"] = w
    ours = total_length(net(20, edges).subset(minimum_spanning(net(20, edges))))
    theirs = sum(d["weight"] for _, _, d in nx.minimum_spanning_edges(g, data=True))
    assert ours == pytest.approx(theirs)


def test_steiner_finds_the_hub_on_a_star() -> None:
    star = net(4, [(0, 1, 1.0), (0, 2, 1.0), (0, 3, 1.0), (1, 2, 2.5), (2, 3, 2.5), (1, 3, 2.5)])
    for method in ("kou", "mehlhorn"):
        keep = steiner(star, np.array([1, 2, 3]), method=method)
        assert total_length(star.subset(keep)) == pytest.approx(3.0)


@settings(max_examples=20, deadline=None)
@given(st.integers(0, 2**31 - 1))
def test_steiner_is_within_twice_optimal_and_spans_terminals(seed: int) -> None:
    rng = np.random.default_rng(seed)
    g = nx.connected_watts_strogatz_graph(12, 4, 0.3, seed=seed)
    edges = [(a, b, float(rng.uniform(1, 9))) for a, b in g.edges]
    terminals = np.array(sorted(rng.choice(12, size=4, replace=False).tolist()))
    n = net(12, edges)
    keep = steiner(n, terminals)
    sub = n.subset(keep)
    assert disconnected_pairs(sub, terminals) == 0
    assert total_length(sub) <= total_length(n.subset(minimum_spanning(n))) * 2 + 1e-9


def test_delaunay_on_a_square_with_centre() -> None:
    lons = np.array([78.0, 78.1, 78.1, 78.0, 78.05])
    lats = np.array([17.0, 17.0, 17.1, 17.1, 17.05])
    u, v = delaunay_edges(lons, lats)
    pairs = set(zip(u.tolist(), v.tolist(), strict=True))
    assert {(0, 4), (1, 4), (2, 4), (3, 4)} <= pairs
    assert len(pairs) == 8


def test_delaunay_contains_the_euclidean_mst() -> None:
    rng = np.random.default_rng(7)
    lons = rng.uniform(77, 79, 40)
    lats = rng.uniform(16, 18, 40)
    cand = build_candidates(lons, lats)
    complete_g = nx.Graph()
    for i in range(40):
        for j in range(i + 1, 40):
            complete_g.add_edge(i, j, weight=float(haversine_m(lons[i], lats[i], lons[j], lats[j])))
    mst_full = sum(d["weight"] for _, _, d in nx.minimum_spanning_edges(complete_g, data=True))
    cand_net = Network(40, cand.u, cand.v, cand.length_m)
    assert total_length(cand_net.subset(minimum_spanning(cand_net))) == pytest.approx(
        mst_full, rel=1e-6
    )


def test_terrain_cost_is_length_on_flat_ground_and_grows_on_slopes() -> None:
    def flat(lons: np.ndarray, lats: np.ndarray) -> np.ndarray:
        return np.zeros_like(lons)

    def steep(lons: np.ndarray, lats: np.ndarray) -> np.ndarray:
        return np.full_like(lons, 45.0)

    length, cost = terrain_cost(78.0, 17.0, 78.2, 17.0, flat)
    assert cost == pytest.approx(length)
    _, steep_cost = terrain_cost(78.0, 17.0, 78.2, 17.0, steep, slope_weight=10.0)
    assert steep_cost == pytest.approx(length * 11.0)
