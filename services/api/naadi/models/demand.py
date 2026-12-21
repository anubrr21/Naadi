import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]
EARTH_RADIUS_M = 6371008.8


def great_circle_matrix(lons: FloatArray, lats: FloatArray) -> FloatArray:
    lon = np.radians(lons)[:, None]
    lat = np.radians(lats)[:, None]
    dlat = lat - lat.T
    dlon = lon - lon.T
    a = np.sin(dlat / 2) ** 2 + np.cos(lat) * np.cos(lat.T) * np.sin(dlon / 2) ** 2
    out: FloatArray = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return out


def gravity(
    population: FloatArray,
    distance: FloatArray,
    alpha: float = 1.0,
    beta: float = 1.0,
    gamma: float = 2.0,
    total_trips: float | None = None,
) -> FloatArray:
    p = np.asarray(population, dtype=np.float64)
    d = np.asarray(distance, dtype=np.float64)
    if p.ndim != 1 or d.shape != (p.size, p.size):
        raise ValueError("population must be 1-D and distance must be square and match it")
    if (p < 0).any():
        raise ValueError("population can't be negative")
    off = ~np.eye(p.size, dtype=bool)
    if (d[off] <= 0).any():
        raise ValueError("distinct places must have positive distance")
    safe_d = np.where(off, d, 1.0)
    trips: FloatArray = np.where(off, np.outer(p**alpha, p**beta) / safe_d**gamma, 0.0)
    if total_trips is not None:
        s = trips.sum()
        if s > 0:
            trips *= total_trips / s
    return trips


def intervening_population(population: FloatArray, distance: FloatArray) -> FloatArray:
    p = np.asarray(population, dtype=np.float64)
    n = p.size
    s = np.zeros((n, n))
    for i in range(n):
        order = np.argsort(distance[i], kind="stable")
        order = order[order != i]
        d_sorted = distance[i, order]
        cumulative = np.cumsum(p[order]) - p[order]
        tie_start = np.searchsorted(d_sorted, d_sorted, side="left")
        s[i, order] = cumulative[tie_start] if n > 1 else 0.0
    return s


def radiation(
    population: FloatArray,
    distance: FloatArray,
    outflow: FloatArray | None = None,
) -> FloatArray:
    m = np.asarray(population, dtype=np.float64)
    if m.ndim != 1 or distance.shape != (m.size, m.size):
        raise ValueError("population must be 1-D and distance must be square and match it")
    if (m < 0).any():
        raise ValueError("population can't be negative")
    t_out = m if outflow is None else np.asarray(outflow, dtype=np.float64)
    s = intervening_population(m, distance)
    mi = m[:, None]
    nj = m[None, :]
    denom = (mi + s) * (mi + nj + s)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = np.where(denom > 0, mi * nj / denom, 0.0)
    np.fill_diagonal(share, 0.0)
    trips: FloatArray = t_out[:, None] * share
    return trips
