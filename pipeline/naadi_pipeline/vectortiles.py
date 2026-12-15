import gzip
import math
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mapbox_vector_tile
from pmtiles.reader import MmapSource, Reader
from shapely.affinity import affine_transform
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from naadi_pipeline.domain import ORIGIN_SHIFT_M, Domain


@dataclass(frozen=True)
class Feature:
    geometry: BaseGeometry
    properties: dict[str, Any]


def tile_range(domain: Domain, zoom: int) -> tuple[range, range]:
    n = 2**zoom
    span = 2 * ORIGIN_SHIFT_M
    x0 = math.floor((domain.merc_min_x + ORIGIN_SHIFT_M) / span * n)
    x1 = math.floor((domain.merc_max_x + ORIGIN_SHIFT_M) / span * n)
    y0 = math.floor((ORIGIN_SHIFT_M - domain.snapped_merc_max_y) / span * n)
    y1 = math.floor((ORIGIN_SHIFT_M - domain.merc_min_y) / span * n)
    return range(x0, x1 + 1), range(y0, y1 + 1)


def tile_bounds(zoom: int, x: int, y: int) -> tuple[float, float, float, float]:
    size = 2 * ORIGIN_SHIFT_M / 2**zoom
    min_x = -ORIGIN_SHIFT_M + x * size
    max_y = ORIGIN_SHIFT_M - y * size
    return min_x, max_y - size, min_x + size, max_y


def decode_tile(data: bytes, zoom: int, x: int, y: int, layer: str) -> Iterator[Feature]:
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    decoded = mapbox_vector_tile.decode(data, default_options={"y_coord_down": True})
    content = decoded.get(layer)
    if not content:
        return
    extent = content.get("extent", 4096)
    min_x, _, max_x, max_y = tile_bounds(zoom, x, y)
    scale = (max_x - min_x) / extent
    matrix = [scale, 0.0, 0.0, -scale, min_x, max_y]
    for feature in content["features"]:
        geom = affine_transform(shape(feature["geometry"]), matrix)
        yield Feature(geometry=geom, properties=dict(feature.get("properties", {})))


def read_layer(pmtiles_path: Path, domain: Domain, zoom: int, layer: str) -> Iterator[Feature]:
    with pmtiles_path.open("rb") as handle:
        reader = Reader(MmapSource(handle))
        xs, ys = tile_range(domain, zoom)
        for x in xs:
            for y in ys:
                data = reader.get(zoom, x, y)
                if data:
                    yield from decode_tile(data, zoom, x, y, layer)
