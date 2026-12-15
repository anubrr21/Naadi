from pathlib import Path

import numpy as np
import numpy.typing as npt
from affine import Affine
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.geometry import MultiPolygon, Polygon

from naadi_pipeline.domain import Domain
from naadi_pipeline.vectortiles import read_layer

WATER_ZOOM = 14
EXCLUDED_KINDS = frozenset({"swimming_pool", "fountain"})


def domain_transform(domain: Domain) -> Affine:
    transform: Affine = from_origin(
        domain.merc_min_x, domain.snapped_merc_max_y, domain.cell_size, domain.cell_size
    )
    return transform


def water_mask(pmtiles_path: Path, domain: Domain) -> tuple[npt.NDArray[np.uint8], dict[str, int]]:
    polygons: list[Polygon | MultiPolygon] = []
    kinds: dict[str, int] = {}
    for feature in read_layer(pmtiles_path, domain, WATER_ZOOM, "water"):
        kind = str(feature.properties.get("kind", "unknown"))
        if kind in EXCLUDED_KINDS:
            continue
        if isinstance(feature.geometry, Polygon | MultiPolygon) and not feature.geometry.is_empty:
            polygons.append(feature.geometry)
            kinds[kind] = kinds.get(kind, 0) + 1
    if not polygons:
        return np.zeros((domain.height, domain.width), dtype=np.uint8), kinds
    mask = rasterize(
        ((geom, 1) for geom in polygons),
        out_shape=(domain.height, domain.width),
        transform=domain_transform(domain),
        fill=0,
        dtype="uint8",
    )
    return mask.astype(np.uint8), kinds
