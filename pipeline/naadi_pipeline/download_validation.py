import argparse
import os
import sys
from pathlib import Path

from naadi_pipeline import manifest
from naadi_pipeline.fetch import download, fetch_text, md5_of

KANTO_DATE = "261219"
KANTO_URL = f"https://download.geofabrik.de/asia/japan/kanto/kanto-{KANTO_DATE}.osm.pbf"
OSM_LICENSE = "Open Database License (ODbL) 1.0, © OpenStreetMap contributors"


def get_kanto(data_dir: Path) -> Path:
    dest = data_dir / "raw" / "validation" / f"kanto-{KANTO_DATE}.osm.pbf"
    remote = download(KANTO_URL, dest)
    expected = fetch_text(KANTO_URL + ".md5").split()[0]
    actual = md5_of(dest)
    if actual != expected:
        raise RuntimeError(f"Kanto extract MD5 {actual} doesn't match Geofabrik's {expected}")
    manifest.record(
        data_dir,
        "osm_kanto",
        dest,
        dataset=f"OpenStreetMap Kanto (Japan) extract {KANTO_DATE} (Geofabrik)",
        source_url=KANTO_URL,
        md5=expected,
        last_modified=remote.last_modified,
        license=OSM_LICENSE,
        purpose="Reproduction of Tero et al. (2010), Tokyo-area rail network",
    )
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download data used to validate the models.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    args = parser.parse_args(argv)
    print(get_kanto(Path(args.data_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
