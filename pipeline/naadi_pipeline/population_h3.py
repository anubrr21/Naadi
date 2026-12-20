import zipfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import h3.api.basic_int as h3i
import numpy as np
import numpy.typing as npt
import rasterio
from affine import Affine
from rasterio.features import rasterize
from rasterio.windows import Window

BLOCK = 2
STRIP_ROWS = 1200
FINE_RES = 8
COARSE_RES = (7, 6)


@dataclass
class Aggregate:
    cells: dict[int, float]
    state_totals: dict[str, float]
    india_total: float
    outside_total: float
    nodata_pixels: int


def tile_uri(zip_path: Path) -> str:
    with zipfile.ZipFile(zip_path) as zf:
        tifs = [n for n in zf.namelist() if n.lower().endswith(".tif")]
    if len(tifs) != 1:
        raise ValueError(f"Expected one GeoTIFF in {zip_path.name}, found {tifs}")
    return f"zip://{zip_path.as_posix()}!{tifs[0]}"


def block_sum(a: npt.NDArray[np.float64], k: int) -> npt.NDArray[np.float64]:
    h, w = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    out: npt.NDArray[np.float64] = a[:h, :w].reshape(h // k, k, w // k, k).sum(axis=(1, 3))
    return out


def aggregate_tiles(tiles: list[Path], states: gpd.GeoDataFrame) -> Aggregate:
    states = states.to_crs(4326).reset_index(drop=True)
    names = states["ST_NM"].astype(str).tolist()
    cells: dict[int, float] = defaultdict(float)
    state_totals: dict[str, float] = defaultdict(float)
    india_total = 0.0
    outside_total = 0.0
    nodata_pixels = 0
    for tile in tiles:
        with rasterio.open(tile_uri(tile)) as src:
            if src.crs.to_epsg() != 4326:
                raise ValueError(f"{tile.name} isn't in EPSG:4326")
            nodata = src.nodata
            if src.width % BLOCK or src.height % BLOCK or STRIP_ROWS % BLOCK:
                raise ValueError(f"{tile.name} doesn't divide into {BLOCK} x {BLOCK} blocks")
            for row0 in range(0, src.height, STRIP_ROWS):
                rows = min(STRIP_ROWS, src.height - row0)
                rows -= rows % BLOCK
                if rows <= 0:
                    continue
                window = Window(0, row0, src.width - src.width % BLOCK, rows)
                data = src.read(1, window=window).astype(np.float64)
                invalid = ~np.isfinite(data) | (data < 0)
                if nodata is not None:
                    invalid |= data == nodata
                nodata_pixels += int(invalid.sum())
                data[invalid] = 0.0
                blocks = block_sum(data, BLOCK)
                if not blocks.any():
                    continue
                t = src.window_transform(window)
                bt = Affine(t.a * BLOCK, t.b, t.c, t.d, t.e * BLOCK, t.f)
                owner = rasterize(
                    ((geom, i + 1) for i, geom in enumerate(states.geometry)),
                    out_shape=blocks.shape,
                    transform=bt,
                    fill=0,
                    dtype="int32",
                )
                outside_total += float(blocks[owner == 0].sum())
                rr, cc = np.nonzero((blocks > 0) & (owner > 0))
                if rr.size == 0:
                    continue
                values = blocks[rr, cc]
                lats = bt.f + (rr + 0.5) * bt.e
                lons = bt.c + (cc + 0.5) * bt.a
                for lat, lon, v, o in zip(
                    lats.tolist(),
                    lons.tolist(),
                    values.tolist(),
                    owner[rr, cc].tolist(),
                    strict=True,
                ):
                    cells[h3i.latlng_to_cell(lat, lon, FINE_RES)] += v
                    state_totals[names[o - 1]] += v
                india_total += float(values.sum())
    return Aggregate(dict(cells), dict(state_totals), india_total, outside_total, nodata_pixels)


def coarsen(cells: dict[int, float], res: int) -> dict[int, float]:
    out: dict[int, float] = defaultdict(float)
    for cell, value in cells.items():
        out[h3i.cell_to_parent(cell, res)] += value
    return dict(out)
