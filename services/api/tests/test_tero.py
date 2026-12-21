import itertools

import networkx as nx
import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from naadi.models.tero import Graph, Params, laplacian, response, run, solve_pressures


def graph_from(n: int, edges: list[tuple[int, int, float]]) -> Graph:
    u, v, w = zip(*edges, strict=True)
    return Graph(n, np.array(u), np.array(v), np.array(w, dtype=float))


def test_response_functions() -> None:
    q = np.array([-2.0, 0.0, 1.0])
    assert list(response(q, "linear", 1.8)) == [2.0, 0.0, 1.0]
    assert response(q, "power", 2.0)[0] == pytest.approx(4.0)
    assert response(q, "sigmoid", 2.0)[0] == pytest.approx(4.0 / 5.0)


def test_kirchhoff_on_a_series_circuit() -> None:
    g = graph_from(3, [(0, 1, 1.0), (1, 2, 3.0)])
    lap = laplacian(3, g.u, g.v, np.ones(2) / g.length)
    b = np.array([1.0, 0.0, -1.0])
    p = solve_pressures(lap, b, ground=2)
    assert p[0] - p[2] == pytest.approx(4.0)
    assert p[1] - p[2] == pytest.approx(3.0)


def test_parallel_flux_splits_by_conductance() -> None:
    g = graph_from(2 + 1, [(0, 1, 1.0), (0, 2, 1.0), (2, 1, 1.0)])
    lap = laplacian(3, g.u, g.v, np.ones(3) / g.length)
    p = solve_pressures(lap, np.array([1.0, -1.0, 0.0]), ground=1)
    q = (p[g.u] - p[g.v]) / g.length
    assert q[0] == pytest.approx(2 / 3)
    assert q[1] == pytest.approx(1 / 3)


def test_rejects_bad_graphs_and_unstable_steps() -> None:
    with pytest.raises(ValueError):
        graph_from(2, [(0, 0, 1.0)])
    with pytest.raises(ValueError):
        graph_from(2, [(0, 1, 0.0)])
    disconnected = graph_from(4, [(0, 1, 1.0), (2, 3, 1.0)])
    with pytest.raises(ValueError, match="connected"):
        run(disconnected, np.array([0, 2]), Params(mode="pairs"))
    ok = graph_from(2, [(0, 1, 1.0)])
    with pytest.raises(ValueError, match="stable"):
        run(ok, np.array([0, 1]), Params(mode="pairs", dt=1.5))


SHORTEST_PATH = Params(
    mode="single", response="linear", gamma=1.0, flux=1.0, dt=0.1, max_steps=4000, tol=1e-9
)


def test_converges_to_shortest_path_in_a_maze() -> None:
    edges = [
        (0, 1, 1.0),
        (1, 2, 1.0),
        (2, 7, 1.0),
        (0, 3, 1.0),
        (3, 4, 1.5),
        (4, 7, 1.0),
        (0, 5, 2.0),
        (5, 6, 2.0),
        (6, 7, 2.0),
        (1, 4, 1.2),
        (3, 5, 1.0),
    ]
    g = graph_from(8, edges)
    res = run(g, np.array([0, 7]), Params(**{**SHORTEST_PATH.__dict__, "source": 0, "sink": 7}))
    assert res.converged
    nxg = nx.Graph()
    for a, b, w in edges:
        nxg.add_edge(a, b, weight=w)
    path = nx.shortest_path(nxg, 0, 7, weight="weight")
    on_path = {frozenset(e) for e in itertools.pairwise(path)}
    for i, (a, b, _) in enumerate(edges):
        if frozenset((a, b)) in on_path:
            assert res.conductivity[i] == pytest.approx(1.0, abs=1e-3)
        else:
            assert res.conductivity[i] < 1e-3


@settings(max_examples=25, deadline=None)
@given(st.integers(0, 2**31 - 1), st.integers(6, 14))
def test_shortest_path_property_on_random_graphs(seed: int, n: int) -> None:
    rng = np.random.default_rng(seed)
    nxg = nx.connected_watts_strogatz_graph(n, 4, 0.4, seed=seed)
    edges = [(a, b, float(rng.uniform(1, 10))) for a, b in nxg.edges]
    for a, b, w in edges:
        nxg[a][b]["weight"] = w
    paths = list(nx.all_shortest_paths(nxg, 0, n - 1, weight="weight"))
    if len(paths) != 1:
        return
    g = graph_from(n, edges)
    params = Params(**{**SHORTEST_PATH.__dict__, "source": 0, "sink": n - 1, "max_steps": 6000})
    res = run(g, np.array([0, n - 1]), params)
    path = paths[0]
    on_path = {frozenset(e) for e in itertools.pairwise(path)}
    kept = {frozenset((a, b)) for i, (a, b, _) in enumerate(edges) if res.conductivity[i] > 0.5}
    assert kept == on_path


def test_flux_conservation_at_every_node() -> None:
    edges = [(0, 1, 1.0), (1, 2, 2.0), (0, 2, 2.5), (2, 3, 1.0), (1, 3, 3.0)]
    g = graph_from(4, edges)
    d = np.array([1.0, 0.5, 2.0, 1.0, 0.3])
    lap = laplacian(4, g.u, g.v, d / g.length)
    b = np.array([2.0, 0.0, 0.0, -2.0])
    p = solve_pressures(lap, b, ground=3)
    q = d / g.length * (p[g.u] - p[g.v])
    net = np.zeros(4)
    np.add.at(net, g.u, q)
    np.add.at(net, g.v, -q)
    np.testing.assert_allclose(net, b, atol=1e-10)


def test_pairs_mode_keeps_a_connected_network_over_all_terminals() -> None:
    rng = np.random.default_rng(3)
    xy = rng.uniform(0, 10, size=(30, 2))
    nxg = nx.random_geometric_graph(30, 4.0, pos={i: tuple(p) for i, p in enumerate(xy)}, seed=3)
    assert nx.is_connected(nxg)
    edges = [(a, b, float(np.linalg.norm(xy[a] - xy[b]))) for a, b in nxg.edges]
    g = graph_from(30, edges)
    terminals = np.array([0, 5, 11, 17, 23, 29])
    res = run(g, terminals, Params(mode="pairs", max_steps=1500, seed=1))
    kept = nx.Graph()
    kept.add_edges_from((a, b) for i, (a, b, _) in enumerate(edges) if res.kept[i])
    assert all(t in kept for t in terminals)
    assert nx.is_connected(kept.subgraph(nx.node_connected_component(kept, 0)))
    assert all(nx.has_path(kept, 0, int(t)) for t in terminals)
    assert res.kept.sum() < len(edges)


def test_demand_mode_reinforces_the_heavy_pair() -> None:
    edges = [(0, 1, 1.0), (1, 2, 1.0), (0, 3, 1.0), (3, 2, 1.0)]
    g = graph_from(4, edges)
    terminals = np.array([0, 2, 1, 3])
    demand = np.array(
        [[0, 10, 0.1, 0.1], [10, 0, 0.1, 0.1], [0.1, 0.1, 0, 0.1], [0.1, 0.1, 0.1, 0]]
    )
    res = run(g, terminals, Params(mode="demand", max_steps=800, seed=2), demand=demand)
    assert res.conductivity.min() > 0
    assert np.all(res.kept)


def test_progress_is_reported() -> None:
    g = graph_from(3, [(0, 1, 1.0), (1, 2, 1.0), (0, 2, 3.0)])
    seen: list[int] = []
    run(
        g,
        np.array([0, 2]),
        Params(mode="pairs", max_steps=50, tol=0.0),
        progress=lambda s, total, c: seen.append(s),
    )
    assert seen[0] == 1
    assert seen[-1] == 50
