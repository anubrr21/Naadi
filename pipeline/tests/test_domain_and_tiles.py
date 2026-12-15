import gzip
import math
from pathlib import Path

import pytest
from shapely.geometry import Point

from naadi_pipeline.domain import (
    HYDERABAD,
    ORIGIN_SHIFT_M,
    lat_to_merc_y,
    lon_to_merc_x,
    merc_x_to_lon,
    merc_y_to_lat,
)
from naadi_pipeline.vectortiles import decode_tile, tile_bounds, tile_range

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "protomaps"
HUSSAIN_SAGAR_TILE = FIXTURES / "hussain_sagar_z14_11763_7386.mvt.gz"


@pytest.mark.parametrize("lon,lat", [(0, 0), (78.45, 17.45), (-122.4, 37.8), (179.9, -60)])
def test_mercator_round_trip(lon: float, lat: float) -> None:
    assert merc_x_to_lon(lon_to_merc_x(lon)) == pytest.approx(lon, abs=1e-9)
    assert merc_y_to_lat(lat_to_merc_y(lat)) == pytest.approx(lat, abs=1e-9)


def test_mercator_edges() -> None:
    assert lon_to_merc_x(180) == pytest.approx(ORIGIN_SHIFT_M)
    assert lat_to_merc_y(85.0511287798) == pytest.approx(ORIGIN_SHIFT_M, rel=1e-6)


def test_hyderabad_grid_is_square_cells_and_covers_bbox() -> None:
    d = HYDERABAD
    assert d.width == 2048
    assert d.height * d.cell_size == pytest.approx(d.merc_max_y - d.merc_min_y, abs=d.cell_size / 2)
    assert merc_y_to_lat(d.snapped_merc_max_y) == pytest.approx(d.north, abs=0.001)


def test_ground_cell_area_shrinks_with_latitude() -> None:
    d = HYDERABAD
    north_row, south_row = 0, d.height - 1
    assert d.ground_cell_area_m2(north_row) < d.ground_cell_area_m2(south_row)
    lat = merc_y_to_lat(d.cell_center(0, 0)[1])
    assert d.ground_cell_area_m2(0) == pytest.approx(
        (d.cell_size * math.cos(math.radians(lat))) ** 2
    )


def test_tile_bounds_at_zoom_zero_is_the_world() -> None:
    assert tile_bounds(0, 0, 0) == pytest.approx(
        (-ORIGIN_SHIFT_M, -ORIGIN_SHIFT_M, ORIGIN_SHIFT_M, ORIGIN_SHIFT_M)
    )


def test_tile_range_contains_fixture_tile() -> None:
    xs, ys = tile_range(HYDERABAD, 14)
    assert 11763 in xs
    assert 7386 in ys


def test_decode_real_tile_places_hussain_sagar_correctly() -> None:
    data = gzip.decompress(HUSSAIN_SAGAR_TILE.read_bytes())
    features = list(decode_tile(data, 14, 11763, 7386, "water"))
    label = [f for f in features if f.properties.get("name") == "Hussain Sagar"]
    assert label, "The Hussain Sagar label should be in this tile"
    centre = Point(lon_to_merc_x(78.4740), lat_to_merc_y(17.4239))
    assert label[0].geometry.distance(centre) < 1500
    areas = [f.geometry for f in features if f.geometry.geom_type in ("Polygon", "MultiPolygon")]
    assert any(g.contains(centre) for g in areas), "A water polygon should cover the lake centre"
    min_x, min_y, max_x, max_y = tile_bounds(14, 11763, 7386)
    for g in areas:
        gx0, gy0, gx1, gy1 = g.bounds
        assert gx0 >= min_x - 2000 and gx1 <= max_x + 2000
        assert gy0 >= min_y - 2000 and gy1 <= max_y + 2000
