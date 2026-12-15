import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from naadi_pipeline.build_hyderabad import GHS_FILE, GHS_URL, PROTOMAPS_URL
from naadi_pipeline.domain import HYDERABAD

CHUNK = 1 << 20


def remote_size(url: str) -> int:
    request = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(request, timeout=60) as response:
        return int(response.headers["Content-Length"])


def download_resumable(url: str, dest: Path) -> None:
    total = remote_size(url)
    done = dest.stat().st_size if dest.exists() else 0
    if done == total:
        print(f"{dest.name}: already complete ({total} bytes)")
        return
    request = urllib.request.Request(url, headers={"Range": f"bytes={done}-"})
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("ab") as handle:
        while chunk := response.read(CHUNK):
            handle.write(chunk)
            done += len(chunk)
            print(f"\r{dest.name}: {done / total:6.1%}", end="", flush=True)
    print()
    if dest.stat().st_size != total:
        raise RuntimeError(f"{dest.name} is incomplete: {dest.stat().st_size} of {total} bytes")


def extract_basemap(pmtiles_exe: str, dest: Path) -> None:
    if dest.exists():
        print(f"{dest.name}: already present")
        return
    d = HYDERABAD
    subprocess.run(
        [
            pmtiles_exe,
            "extract",
            PROTOMAPS_URL,
            str(dest),
            f"--bbox={d.west},{d.south},{d.east},{d.north}",
            "--maxzoom=15",
        ],
        check=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download raw data for the Hyderabad domain.")
    parser.add_argument("--data-dir", default=os.environ.get("NAADI_DATA_DIR", "D:/NAADI-data"))
    parser.add_argument("--pmtiles", default=shutil.which("pmtiles") or "pmtiles")
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    (data_dir / "raw" / "ghs-pop").mkdir(parents=True, exist_ok=True)
    (data_dir / "raw" / "protomaps").mkdir(parents=True, exist_ok=True)
    download_resumable(GHS_URL, data_dir / "raw" / "ghs-pop" / GHS_FILE)
    extract_basemap(args.pmtiles, data_dir / "raw" / "protomaps" / "hyderabad.pmtiles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
