import pytest

from naadi_pipeline.osm_graph import (
    Way,
    component_sizes,
    contract_degree_two,
    degree_counts,
    haversine_m,
    split_into_edges,
)


def way(way_id: int, refs: list[int], mode: str = "road", klass: int = 3) -> Way:
    lons = [78.0 + 0.01 * r for r in refs]
    lats = [17.0 for _ in refs]
    return Way(way_id, mode, klass, refs, lons, lats, None, None)


def test_haversine_one_degree_of_longitude_at_equator() -> None:
    import numpy as np

    d = haversine_m(np.array([0.0, 1.0]), np.array([0.0, 0.0]))
    assert d == pytest.approx(111_195, rel=1e-3)


def test_ways_split_at_shared_nodes() -> None:
    edges = split_into_edges([way(1, [1, 2, 3, 4]), way(2, [10, 3, 11])])
    pairs = sorted((e.u, e.v) for e in edges)
    assert pairs == [(1, 3), (3, 4), (3, 11), (10, 3)]


def test_contraction_merges_chains_but_keeps_junctions_and_length() -> None:
    raw = split_into_edges([way(1, [1, 2, 3]), way(2, [3, 4, 5]), way(3, [5, 6]), way(4, [5, 7])])
    before = sum(e.length_m for e in raw)
    merged = contract_degree_two(raw)
    assert sorted(tuple(sorted((e.u, e.v))) for e in merged) == [(1, 5), (5, 6), (5, 7)]
    assert sum(e.length_m for e in merged) == pytest.approx(before)
    chain = next(e for e in merged if {e.u, e.v} == {1, 5})
    assert len(chain.lons) == 5
    assert chain.way_ids == [1, 2] or chain.way_ids == [2, 1]


def test_contraction_keeps_the_best_road_class() -> None:
    merged = contract_degree_two(
        split_into_edges([way(1, [1, 2], klass=4), way(2, [2, 3], klass=2)])
    )
    assert len(merged) == 1
    assert merged[0].klass == 2


def test_road_and_rail_meeting_end_to_end_are_not_merged() -> None:
    merged = contract_degree_two(
        split_into_edges([way(1, [1, 2], mode="road"), way(2, [2, 3], mode="rail", klass=10)])
    )
    assert len(merged) == 2


def test_isolated_cycle_survives_contraction() -> None:
    merged = contract_degree_two(split_into_edges([way(1, [1, 2, 3, 1])]))
    assert sum(len(e.lons) - 1 for e in merged) == 3


def test_components_and_degrees() -> None:
    edges = split_into_edges([way(1, [1, 2, 3]), way(2, [3, 4]), way(3, [10, 11])])
    assert component_sizes(edges) == [3, 2]
    assert degree_counts(edges) == {1: 4, 2: 1}
