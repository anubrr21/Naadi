import h3.api.basic_int as h3i
import numpy as np
import pytest

from naadi_pipeline.build_india_tiles import centre_minzoom
from naadi_pipeline.population_h3 import block_sum, coarsen


def test_block_sum_preserves_total_and_shape() -> None:
    a = np.arange(16, dtype=np.float64).reshape(4, 4)
    b = block_sum(a, 2)
    assert b.shape == (2, 2)
    assert b.sum() == a.sum()
    assert b[0, 0] == 0 + 1 + 4 + 5


def test_coarsen_preserves_total_and_uses_parents() -> None:
    hyderabad = h3i.latlng_to_cell(17.385, 78.4867, 8)
    neighbours = list(h3i.grid_disk(hyderabad, 2))
    cells = {c: float(i + 1) for i, c in enumerate(neighbours)}
    parents = coarsen(cells, 7)
    assert sum(parents.values()) == pytest.approx(sum(cells.values()))
    assert all(h3i.get_resolution(p) == 7 for p in parents)
    assert set(parents) == {h3i.cell_to_parent(c, 7) for c in cells}


@pytest.mark.parametrize(
    "population,zoom", [(31_000_000, 3), (1_000_000, 3), (200_000, 5), (60_000, 6), (5_000, 8)]
)
def test_bigger_places_appear_earlier(population: float, zoom: int) -> None:
    assert centre_minzoom(population) == zoom
