import math

import numpy as np
import pytest
from rasterio.transform import from_origin

from naadi_pipeline.dem import METRES_PER_DEG_LAT, NODATA, slope_degrees


def test_flat_ground_has_zero_slope() -> None:
    z = np.full((5, 5), 500, dtype=np.float32)
    s = slope_degrees(z, from_origin(78.0, 17.5, 0.0025, 0.0025))
    assert np.allclose(s, 0)


def test_north_south_ramp_matches_its_true_angle() -> None:
    res = 0.0025
    rise_per_row = METRES_PER_DEG_LAT * res
    z = np.repeat((np.arange(7) * rise_per_row)[:, None], 7, axis=1).astype(np.float32)
    s = slope_degrees(z, from_origin(78.0, 17.5, res, res))
    assert s[3, 3] == pytest.approx(45.0, abs=0.01)


def test_east_west_ramp_accounts_for_latitude() -> None:
    res = 0.0025
    lat = 60.0
    run_m = 111320.0 * res * math.cos(math.radians(lat))
    z = np.repeat((np.arange(7) * run_m)[None, :], 7, axis=0).astype(np.float32)
    s = slope_degrees(z, from_origin(78.0, lat + 3.5 * res, res, res))
    assert s[3, 3] == pytest.approx(45.0, abs=0.05)


def test_nodata_stays_nodata() -> None:
    z = np.full((4, 4), 100, dtype=np.float32)
    z[0, 0] = NODATA
    s = slope_degrees(z, from_origin(78.0, 17.5, 0.0025, 0.0025))
    assert s[0, 0] == NODATA
