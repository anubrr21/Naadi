import math
from dataclasses import asdict, dataclass

EARTH_RADIUS_M = 6378137.0
ORIGIN_SHIFT_M = math.pi * EARTH_RADIUS_M


def lon_to_merc_x(lon: float) -> float:
    return math.radians(lon) * EARTH_RADIUS_M


def lat_to_merc_y(lat: float) -> float:
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * EARTH_RADIUS_M


def merc_x_to_lon(x: float) -> float:
    return math.degrees(x / EARTH_RADIUS_M)


def merc_y_to_lat(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(y / EARTH_RADIUS_M)) - math.pi / 2)


@dataclass(frozen=True)
class Domain:
    name: str
    west: float
    south: float
    east: float
    north: float
    width: int

    @property
    def merc_min_x(self) -> float:
        return lon_to_merc_x(self.west)

    @property
    def merc_max_x(self) -> float:
        return lon_to_merc_x(self.east)

    @property
    def merc_min_y(self) -> float:
        return lat_to_merc_y(self.south)

    @property
    def merc_max_y(self) -> float:
        return lat_to_merc_y(self.north)

    @property
    def cell_size(self) -> float:
        return (self.merc_max_x - self.merc_min_x) / self.width

    @property
    def height(self) -> int:
        return round((self.merc_max_y - self.merc_min_y) / self.cell_size)

    @property
    def snapped_merc_max_y(self) -> float:
        return self.merc_min_y + self.height * self.cell_size

    def cell_center(self, col: int, row: int) -> tuple[float, float]:
        x = self.merc_min_x + (col + 0.5) * self.cell_size
        y = self.snapped_merc_max_y - (row + 0.5) * self.cell_size
        return x, y

    def ground_cell_area_m2(self, row: int) -> float:
        _, y = self.cell_center(0, row)
        scale = math.cos(math.radians(merc_y_to_lat(y)))
        return (self.cell_size * scale) ** 2

    def to_json(self) -> dict[str, object]:
        return {
            **asdict(self),
            "north_snapped": merc_y_to_lat(self.snapped_merc_max_y),
            "height": self.height,
            "crs": "EPSG:3857",
            "cell_size_m": self.cell_size,
            "merc_bounds": [
                self.merc_min_x,
                self.merc_min_y,
                self.merc_max_x,
                self.snapped_merc_max_y,
            ],
            "row_order": "north_to_south",
        }


HYDERABAD = Domain(name="hyderabad", west=78.05, south=17.10, east=78.85, north=17.80, width=2048)
