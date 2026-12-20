import argparse
import os
import shutil
import sys

from naadi_pipeline import (
    build_india_layers,
    build_india_tiles,
    build_national_graph,
    build_urban_centres,
    download_india,
    validate_india,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download, build and validate all of NAADI's India data."
    )
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    parser.add_argument("--pmtiles", default=shutil.which("pmtiles") or "pmtiles")
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args(argv)
    common = ["--data-dir", args.data_dir]
    if not args.skip_download:
        download_india.main([*common, "--only", "boundaries"])
        for group in ("osm", "population", "ucdb", "dem"):
            download_india.main([*common, "--only", group])
        download_india.main([*common, "--only", "basemap", "--pmtiles", args.pmtiles])
    build_india_layers.main(common)
    build_national_graph.main(common)
    build_urban_centres.main(common)
    build_india_tiles.main(common)
    return validate_india.main(common)


if __name__ == "__main__":
    sys.exit(main())
