from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.spatial import Delaunay

from naadi.models.demand import EARTH_RADIUS_M

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]
SlopeSampler = Callable[[FloatArray, FloatArray], FloatArray]

SAMPLE_SPACING_M = 1_000.0
DEFAULT_SLOPE_WEIGHT = 10.0


@dataclass(frozen=True)
class Candidates:
    u: IntArray
    v: IntArray
    length_m: FloatArray
    cost: FloatArray


def local_xy(lons: FloatArray, lats: FloatArray) -> FloatArray:
    lat0 = np.radians(np.mean(lats))
    x = np.radians(lons) * np.cos(lat0) * EARTH_RADIUS_M
    y = np.radians(lats) * EARTH_RADIUS_M
    out: FloatArray = np.column_stack([x, y])
    return out


def delaunay_edges(lons: FloatArray, lats: FloatArray) -> tuple[IntArray, IntArray]:
    if lons.size < 3:
        if lons.size == 2:
            return np.array([0]), np.array([1])
        raise ValueError("need at least two points")
    tri = Delaunay(local_xy(lons, lats))
    pairs = set()
    for simplex in tri.simplices:
        for a, b in ((0, 1), (1, 2), (0, 2)):
            i, j = int(simplex[a]), int(simplex[b])
            pairs.add((min(i, j), max(i, j)))
    ordered = sorted(pairs)
    return np.array([p[0] for p in ordered]), np.array([p[1] for p in ordered])


def haversine_m(
    lon1: FloatArray, lat1: FloatArray, lon2: FloatArray, lat2: FloatArray
) -> FloatArray:
    l1, p1, l2, p2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin((l2 - l1) / 2) ** 2
    out: FloatArray = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
    return out


def terrain_cost(
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
    slope: SlopeSampler | None,
    slope_weight: float = DEFAULT_SLOPE_WEIGHT,
) -> tuple[float, float]:
    length = float(haversine_m(np.array(lon1), np.array(lat1), np.array(lon2), np.array(lat2)))
    if slope is None or length == 0:
        return length, length
    n = max(2, int(np.ceil(length / SAMPLE_SPACING_M)) + 1)
    t = np.linspace(0.0, 1.0, n)
    mid = (t[:-1] + t[1:]) / 2
    lons = lon1 + (lon2 - lon1) * mid
    lats = lat1 + (lat2 - lat1) * mid
    s = slope(lons, lats)
    grade = np.tan(np.radians(np.clip(np.nan_to_num(s, nan=0.0), 0.0, 89.0)))
    factor = 1.0 + slope_weight * grade
    return length, float(length * factor.mean())


def build_candidates(
    lons: FloatArray,
    lats: FloatArray,
    slope: SlopeSampler | None = None,
    slope_weight: float = DEFAULT_SLOPE_WEIGHT,
) -> Candidates:
    u, v = delaunay_edges(lons, lats)
    lengths = np.empty(u.size)
    costs = np.empty(u.size)
    for k, (i, j) in enumerate(zip(u, v, strict=True)):
        lengths[k], costs[k] = terrain_cost(
            float(lons[i]), float(lats[i]), float(lons[j]), float(lats[j]), slope, slope_weight
        )
    return Candidates(u, v, lengths, costs)
