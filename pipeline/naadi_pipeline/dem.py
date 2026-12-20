import math
from pathlib import Path

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.enums import Resampling
from rasterio.merge import merge

NATIONAL_RES_DEG = 1 / 400
NODATA = -32768.0
METRES_PER_DEG_LAT = 110574.0
METRES_PER_DEG_LON_EQUATOR = 111320.0


def mosaic(
    tiles: list[Path], bounds: tuple[float, float, float, float]
) -> tuple[npt.NDArray[np.float32], rasterio.Affine]:
    sources = [rasterio.open(t) for t in tiles]
    try:
        data, transform = merge(
            sources,
            bounds=bounds,
            res=NATIONAL_RES_DEG,
            nodata=NODATA,
            resampling=Resampling.average,
            dtype="float32",
        )
    finally:
        for s in sources:
            s.close()
    out: npt.NDArray[np.float32] = data[0].astype(np.float32)
    return out, transform


def slope_degrees(
    elevation: npt.NDArray[np.float32], transform: rasterio.Affine
) -> npt.NDArray[np.float32]:
    valid = elevation != NODATA
    z = np.where(valid, elevation, np.nan).astype(np.float64)
    rows = np.arange(z.shape[0])
    lat = transform.f + (rows + 0.5) * transform.e
    dx = abs(transform.a) * METRES_PER_DEG_LON_EQUATOR * np.cos(np.radians(lat))
    dy = abs(transform.e) * METRES_PER_DEG_LAT
    dzdy, dzdx = np.gradient(z)
    gx = dzdx / dx[:, None]
    gy = dzdy / dy
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    slope = np.where(np.isfinite(slope), slope, NODATA)
    out: npt.NDArray[np.float32] = slope.astype(np.float32)
    return out


def write_cog(path: Path, data: npt.NDArray[np.float32], transform: rasterio.Affine) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "COG",
        "width": data.shape[1],
        "height": data.shape[0],
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
        "nodata": NODATA,
        "compress": "deflate",
        "predictor": 3,
        "blocksize": 512,
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)


def stats(data: npt.NDArray[np.float32]) -> dict[str, float]:
    valid = data[data != NODATA]
    if valid.size == 0:
        return {"valid_cells": 0}
    return {
        "valid_cells": int(valid.size),
        "min": round(float(valid.min()), 1),
        "max": round(float(valid.max()), 1),
        "mean": round(float(valid.mean()), 1),
    }


def cell_size_m(lat: float) -> tuple[float, float]:
    return (
        NATIONAL_RES_DEG * METRES_PER_DEG_LON_EQUATOR * math.cos(math.radians(lat)),
        NATIONAL_RES_DEG * METRES_PER_DEG_LAT,
    )
