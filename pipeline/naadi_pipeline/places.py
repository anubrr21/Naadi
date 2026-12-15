from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy.spatial import cKDTree
from shapely.geometry import Point

from naadi_pipeline.domain import Domain, merc_x_to_lon, merc_y_to_lat
from naadi_pipeline.vectortiles import read_layer

PLACES_ZOOM = 14
PLACE_TYPES = frozenset({"city", "town", "suburb", "village"})


@dataclass(frozen=True)
class Place:
    name: str
    place_type: str
    x: float
    y: float
    wikidata: str | None


def read_places(pmtiles_path: Path, domain: Domain) -> list[Place]:
    seen: dict[tuple[str, int, int], Place] = {}
    for feature in read_layer(pmtiles_path, domain, PLACES_ZOOM, "places"):
        props = feature.properties
        place_type = str(props.get("kind_detail", ""))
        name = props.get("name")
        geom = feature.geometry
        if place_type not in PLACE_TYPES or not name or not isinstance(geom, Point):
            continue
        if not (
            domain.merc_min_x <= geom.x < domain.merc_max_x
            and domain.merc_min_y <= geom.y < domain.snapped_merc_max_y
        ):
            continue
        key = (str(name), round(geom.x / 50), round(geom.y / 50))
        seen.setdefault(
            key,
            Place(
                name=str(name),
                place_type=place_type,
                x=geom.x,
                y=geom.y,
                wikidata=props.get("wikidata"),
            ),
        )
    return sorted(seen.values(), key=lambda p: (p.name, p.x, p.y))


def voronoi_population(
    places: list[Place], population: npt.NDArray[np.float32], domain: Domain
) -> list[dict[str, Any]]:
    tree = cKDTree(np.array([[p.x, p.y] for p in places]))
    xs = domain.merc_min_x + (np.arange(domain.width) + 0.5) * domain.cell_size
    ys = domain.snapped_merc_max_y - (np.arange(domain.height) + 0.5) * domain.cell_size
    gx, gy = np.meshgrid(xs, ys)
    _, owner = tree.query(np.column_stack([gx.ravel(), gy.ravel()]))
    owner = owner.reshape(population.shape)
    totals = np.bincount(
        owner.ravel(), weights=population.ravel().astype(np.float64), minlength=len(places)
    )
    cells = np.bincount(owner.ravel(), minlength=len(places))
    row_area_km2 = np.array([domain.ground_cell_area_m2(r) for r in range(domain.height)]) / 1e6
    area_grid = np.repeat(row_area_km2[:, None], domain.width, axis=1)
    areas = np.bincount(owner.ravel(), weights=area_grid.ravel(), minlength=len(places))
    edge_owners = set(np.unique(np.concatenate([owner[0], owner[-1], owner[:, 0], owner[:, -1]])))
    features: list[dict[str, Any]] = []
    for i, place in enumerate(places):
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [
                        round(merc_x_to_lon(place.x), 6),
                        round(merc_y_to_lat(place.y), 6),
                    ],
                },
                "properties": {
                    "name": place.name,
                    "place_type": place.place_type,
                    "population": round(float(totals[i])),
                    "voronoi_cells": int(cells[i]),
                    "voronoi_area_km2": round(float(areas[i]), 3),
                    "touches_domain_edge": i in edge_owners,
                    "wikidata": place.wikidata,
                },
            }
        )
    return features
