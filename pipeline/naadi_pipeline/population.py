import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.windows import from_bounds

from naadi_pipeline.domain import Domain, merc_x_to_lon, merc_y_to_lat

MEAN_EARTH_RADIUS_M = 6371008.8
MARGIN_DEG = 0.02


@dataclass(frozen=True)
class SourceCrop:
    people: npt.NDArray[np.float64]
    west: float
    north: float
    res_deg: float
    nodata_cells: int

    def cell_area_m2(self) -> npt.NDArray[np.float64]:
        rows = np.arange(self.people.shape[0])
        lat = np.radians(self.north - (rows + 0.5) * self.res_deg)
        step = math.radians(self.res_deg)
        area = (MEAN_EARTH_RADIUS_M * step) ** 2 * np.cos(lat)
        return np.repeat(area[:, None], self.people.shape[1], axis=1)

    def total_inside(self, west: float, south: float, east: float, north: float) -> float:
        rows = np.arange(self.people.shape[0])
        cols = np.arange(self.people.shape[1])
        lat = self.north - (rows + 0.5) * self.res_deg
        lon = self.west + (cols + 0.5) * self.res_deg
        r = (lat >= south) & (lat < north)
        c = (lon >= west) & (lon < east)
        return float(self.people[np.ix_(r, c)].sum())


def read_crop(raster_uri: str, domain: Domain) -> SourceCrop:
    north = merc_y_to_lat(domain.snapped_merc_max_y)
    with rasterio.open(raster_uri) as src:
        if src.crs.to_epsg() != 4326:
            raise ValueError(f"Expected EPSG:4326 population raster, got {src.crs}")
        b = src.bounds
        if not (
            b.left <= domain.west
            and b.right >= domain.east
            and b.bottom <= domain.south
            and b.top >= north
        ):
            raise ValueError(f"Population tile {tuple(b)} doesn't cover the domain")
        window = (
            from_bounds(
                domain.west - MARGIN_DEG,
                domain.south - MARGIN_DEG,
                domain.east + MARGIN_DEG,
                north + MARGIN_DEG,
                src.transform,
            )
            .round_offsets()
            .round_lengths()
        )
        data = src.read(1, window=window).astype(np.float64)
        transform = src.window_transform(window)
        nodata = src.nodata
    invalid = ~np.isfinite(data) | (data < 0)
    if nodata is not None:
        invalid |= data == nodata
    data[invalid] = 0.0
    return SourceCrop(
        people=data,
        west=transform.c,
        north=transform.f,
        res_deg=transform.a,
        nodata_cells=int(invalid.sum()),
    )


def resample_to_domain(crop: SourceCrop, domain: Domain) -> npt.NDArray[np.float32]:
    density = crop.people / crop.cell_area_m2()
    xs = np.array([domain.cell_center(c, 0)[0] for c in range(domain.width)])
    ys = np.array([domain.cell_center(0, r)[1] for r in range(domain.height)])
    lons = np.array([merc_x_to_lon(x) for x in xs])
    lats = np.array([merc_y_to_lat(y) for y in ys])
    cols = np.clip(((lons - crop.west) / crop.res_deg).astype(int), 0, density.shape[1] - 1)
    rows = np.clip(((crop.north - lats) / crop.res_deg).astype(int), 0, density.shape[0] - 1)
    areas = np.array([domain.ground_cell_area_m2(r) for r in range(domain.height)])
    grid: npt.NDArray[np.float32] = (density[np.ix_(rows, cols)] * areas[:, None]).astype(
        np.float32
    )
    return grid


def load_population(
    raster_uri: str, domain: Domain
) -> tuple[npt.NDArray[np.float32], dict[str, float]]:
    crop = read_crop(raster_uri, domain)
    grid = resample_to_domain(crop, domain)
    north = merc_y_to_lat(domain.snapped_merc_max_y)
    source_total = crop.total_inside(domain.west, domain.south, domain.east, north)
    grid_total = float(grid.sum(dtype=np.float64))
    stats = {
        "source_total": source_total,
        "grid_total": grid_total,
        "relative_difference": abs(grid_total - source_total) / source_total
        if source_total
        else 0.0,
        "max_cell": float(grid.max()),
        "nodata_cells_in_crop": float(crop.nodata_cells),
    }
    return grid, stats
