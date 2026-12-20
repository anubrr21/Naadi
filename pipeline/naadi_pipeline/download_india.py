import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from shapely.geometry import box, shape
from shapely.ops import unary_union

from naadi_pipeline import manifest
from naadi_pipeline.fetch import download, fetch_text, md5_of

OSM_DATE = "261219"
OSM_URL = f"https://download.geofabrik.de/asia/india/india-{OSM_DATE}.osm.pbf"
OSM_LICENSE = "Open Database License (ODbL) 1.0, © OpenStreetMap contributors"

GHS_BASE = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_POP_GLOBE_R2023A/"
    "GHS_POP_E2025_GLOBE_R2023A_4326_3ss/V1-0/tiles/"
)
GHS_TILES = [
    "R6_C25",
    "R6_C26",
    "R6_C27",
    "R6_C28",
    "R7_C25",
    "R7_C26",
    "R7_C27",
    "R7_C28",
    "R8_C26",
    "R8_C27",
    "R8_C28",
    "R9_C26",
    "R9_C27",
    "R9_C28",
]
GHS_LICENSE = (
    "© European Union, 1995-2025. Reuse of this data is authorised with proper acknowledgment "
    "of the source (European Commission reuse policy)."
)

UCDB_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_UCDB_GLOBE_R2024A/"
    "GHS_UCDB_GLOBE_R2024A/V1-2/GHS_UCDB_GLOBE_R2024A_V1_2.zip"
)

DATAMEET_COMMIT = "b3fbbde595310b397a55d718e0958ce249a4fa1f"
DATAMEET_BASE = f"https://raw.githubusercontent.com/datameet/maps/{DATAMEET_COMMIT}/"
DATAMEET_FILES = {
    "Country/india-composite.geojson": "CC0 1.0 (DataMeet Country/README.md)",
    **{
        f"Districts/Census_2011/2011_Dist.{ext}": "CC BY 2.5 India (DataMeet Districts/README.md)"
        for ext in ("shp", "shx", "dbf", "prj")
    },
    **{
        f"States/Admin2.{ext}": "CC BY 4.0 (DataMeet repository default)"
        for ext in ("shp", "shx", "dbf", "prj", "cpg")
    },
}

DEM_BASE = "https://copernicus-dem-90m.s3.amazonaws.com/"
DEM_LICENSE = (
    "Copernicus DEM GLO-90. © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved."
)
DEM_BUFFER_DEG = 0.05

PROTOMAPS_BUILD = "20261219"
PROTOMAPS_URL = f"https://build.protomaps.com/{PROTOMAPS_BUILD}.pmtiles"
INDIA_BBOX = (68.0, 6.5, 97.5, 37.2)


def get_osm(data_dir: Path) -> None:
    dest = data_dir / "raw" / "osm" / f"india-{OSM_DATE}.osm.pbf"
    remote = download(OSM_URL, dest)
    expected = fetch_text(OSM_URL + ".md5").split()[0]
    actual = md5_of(dest)
    if actual != expected:
        raise RuntimeError(f"OSM extract MD5 {actual} doesn't match Geofabrik's {expected}")
    manifest.record(
        data_dir,
        "osm_india",
        dest,
        dataset=f"OpenStreetMap India extract {OSM_DATE} (Geofabrik)",
        source_url=OSM_URL,
        md5=expected,
        last_modified=remote.last_modified,
        license=OSM_LICENSE,
    )


def get_population(data_dir: Path) -> None:
    for tile in GHS_TILES:
        name = f"GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_{tile}.zip"
        dest = data_dir / "raw" / "ghs-pop" / name
        download(GHS_BASE + name, dest, quiet=True)
        manifest.record(
            data_dir,
            f"ghs_pop_e2025_{tile.lower()}",
            dest,
            dataset=f"GHS-POP R2023A, epoch 2025, 3 arcsec, EPSG:4326, tile {tile}",
            source_url=GHS_BASE + name,
            license=GHS_LICENSE,
            publisher="European Commission, Joint Research Centre",
        )
        print(f"population {tile} done", flush=True)


def get_ucdb(data_dir: Path) -> None:
    dest = data_dir / "raw" / "ghs-ucdb" / UCDB_URL.rsplit("/", 1)[1]
    download(UCDB_URL, dest)
    manifest.record(
        data_dir,
        "ghs_ucdb_r2024a_v1_2",
        dest,
        dataset="GHS Urban Centre Database R2024A, version 1.2",
        source_url=UCDB_URL,
        license=GHS_LICENSE,
        publisher="European Commission, Joint Research Centre",
    )


def get_boundaries(data_dir: Path) -> None:
    for rel, license_text in DATAMEET_FILES.items():
        dest = data_dir / "raw" / "datameet" / rel
        download(DATAMEET_BASE + rel, dest, quiet=True)
        manifest.record(
            data_dir,
            "datameet_" + rel.replace("/", "_").replace(".", "_").lower(),
            dest,
            dataset=f"DataMeet India maps, {rel}, commit {DATAMEET_COMMIT[:7]}",
            source_url=DATAMEET_BASE + rel,
            license=license_text,
        )


def dem_tiles(data_dir: Path) -> list[str]:
    boundary_path = data_dir / "raw" / "datameet" / "Country" / "india-composite.geojson"
    if not boundary_path.exists():
        raise RuntimeError("Download the boundaries first: they decide which DEM tiles to get.")
    features = json.loads(boundary_path.read_text("utf-8"))["features"]
    india = unary_union([shape(f["geometry"]) for f in features]).buffer(DEM_BUFFER_DEG)
    available = set(fetch_text(DEM_BASE + "tileList.txt").split())
    tiles = []
    min_x, min_y, max_x, max_y = india.bounds
    for lat in range(int(min_y) - 1, int(max_y) + 1):
        for lon in range(int(min_x) - 1, int(max_x) + 1):
            if not india.intersects(box(lon, lat, lon + 1, lat + 1)):
                continue
            ns = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}_00"
            ew = f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}_00"
            name = f"Copernicus_DSM_COG_30_{ns}_{ew}_DEM"
            if name in available:
                tiles.append(name)
    return tiles


def get_dem(data_dir: Path) -> None:
    tiles = dem_tiles(data_dir)
    print(f"DEM: {len(tiles)} tiles", flush=True)

    def one(name: str) -> None:
        dest = data_dir / "raw" / "dem90" / f"{name}.tif"
        download(f"{DEM_BASE}{name}/{name}.tif", dest, quiet=True)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(one, tiles))
    index = data_dir / "raw" / "dem90" / "tiles.json"
    index.write_text(json.dumps(sorted(tiles), indent=1) + "\n", "utf-8")
    manifest.record(
        data_dir,
        "copernicus_dem_glo90_india",
        index,
        dataset=f"Copernicus DEM GLO-90, {len(tiles)} tiles covering India",
        source_url=DEM_BASE,
        license=DEM_LICENSE,
    )


def get_basemap(data_dir: Path, pmtiles_exe: str) -> None:
    dest = data_dir / "raw" / "protomaps" / "india.pmtiles"
    if not dest.exists():
        partial = dest.with_name("india.pmtiles.part")
        west, south, east, north = INDIA_BBOX
        subprocess.run(
            [
                pmtiles_exe,
                "extract",
                PROTOMAPS_URL,
                str(partial),
                f"--bbox={west},{south},{east},{north}",
                "--maxzoom=15",
            ],
            check=True,
        )
        partial.replace(dest)
    manifest.record(
        data_dir,
        "protomaps_india",
        dest,
        dataset=f"Protomaps Basemap v4 daily build {PROTOMAPS_BUILD}, India extract z0-15",
        source_url=PROTOMAPS_URL,
        license=OSM_LICENSE,
    )


GROUPS = ("osm", "population", "ucdb", "boundaries", "dem", "basemap")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download raw data for all of India.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    parser.add_argument("--pmtiles", default="pmtiles")
    parser.add_argument("--only", choices=GROUPS, action="append")
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    for group in args.only or GROUPS:
        print(f"== {group}", flush=True)
        if group == "basemap":
            get_basemap(data_dir, args.pmtiles)
        else:
            {
                "osm": get_osm,
                "population": get_population,
                "ucdb": get_ucdb,
                "boundaries": get_boundaries,
                "dem": get_dem,
            }[group](data_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
