import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from naadi.models.demand import (
    gravity,
    great_circle_matrix,
    intervening_population,
    radiation,
)


def line_distances(xs: list[float]) -> np.ndarray:
    a = np.array(xs, dtype=float)
    return np.abs(a[:, None] - a[None, :])


def test_great_circle_known_distance() -> None:
    d = great_circle_matrix(np.array([0.0, 1.0]), np.array([0.0, 0.0]))
    assert d[0, 1] == pytest.approx(111_195, rel=1e-3)
    assert d[0, 0] == 0
    assert d[0, 1] == d[1, 0]


def test_gravity_formula_and_scaling() -> None:
    p = np.array([100.0, 400.0, 900.0])
    d = line_distances([0, 10, 30])
    t = gravity(p, d, alpha=1, beta=1, gamma=2)
    assert t[0, 1] == pytest.approx(100 * 400 / 10**2)
    assert t[2, 0] == pytest.approx(900 * 100 / 30**2)
    assert np.all(np.diag(t) == 0)
    scaled = gravity(p, d, total_trips=1000)
    assert scaled.sum() == pytest.approx(1000)


def test_gravity_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        gravity(np.array([1.0, -1.0]), line_distances([0, 1]))
    with pytest.raises(ValueError):
        gravity(np.array([1.0, 1.0]), line_distances([0, 0]))


def test_intervening_population_excludes_origin_and_destination() -> None:
    p = np.array([10.0, 20.0, 30.0, 40.0])
    d = line_distances([0, 1, 2, 3])
    s = intervening_population(p, d)
    assert s[0, 1] == 0
    assert s[0, 2] == 20
    assert s[0, 3] == 50
    assert s[3, 0] == 50
    assert s[1, 3] == 10 + 30


def test_intervening_population_ties_count_as_not_closer() -> None:
    p = np.array([10.0, 20.0, 30.0])
    d = line_distances([0, -1, 1])
    s = intervening_population(p, d)
    assert s[0, 1] == 0
    assert s[0, 2] == 0


def test_radiation_matches_formula_by_hand() -> None:
    p = np.array([10.0, 20.0, 30.0])
    d = line_distances([0, 1, 3])
    t = radiation(p, d)
    m, n, s = 10.0, 30.0, 20.0
    assert t[0, 2] == pytest.approx(10 * m * n / ((m + s) * (m + n + s)))


@settings(max_examples=60, deadline=None)
@given(
    st.lists(st.floats(1, 1e6), min_size=2, max_size=25),
    st.integers(0, 2**31 - 1),
)
def test_radiation_row_sums_equal_one_minus_own_share(pops: list[float], seed: int) -> None:
    rng = np.random.default_rng(seed)
    p = np.array(pops)
    xy = rng.uniform(0, 1000, size=(p.size, 2))
    d = np.linalg.norm(xy[:, None] - xy[None, :], axis=-1)
    t = radiation(p, d)
    expected = p * (1 - p / p.sum())
    np.testing.assert_allclose(t.sum(axis=1), expected, rtol=1e-9)


def test_radiation_uses_given_outflow() -> None:
    p = np.array([10.0, 20.0, 30.0])
    d = line_distances([0, 1, 3])
    base = radiation(p, d)
    doubled = radiation(p, d, outflow=2 * p)
    np.testing.assert_allclose(doubled, 2 * base)
