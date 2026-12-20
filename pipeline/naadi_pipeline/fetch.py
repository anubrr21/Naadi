import hashlib
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

CHUNK = 1 << 20
USER_AGENT = "naadi-pipeline/0.1"


@dataclass(frozen=True)
class RemoteFile:
    size: int
    last_modified: str | None


def head(url: str) -> RemoteFile:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return RemoteFile(
            size=int(response.headers["Content-Length"]),
            last_modified=response.headers.get("Last-Modified"),
        )


def download(url: str, dest: Path, retries: int = 8, quiet: bool = False) -> RemoteFile:
    dest.parent.mkdir(parents=True, exist_ok=True)
    remote = head(url)
    partial = dest.with_name(dest.name + ".part")
    if dest.exists() and dest.stat().st_size == remote.size:
        return remote
    for attempt in range(retries):
        done = partial.stat().st_size if partial.exists() else 0
        if done == remote.size:
            break
        request = urllib.request.Request(
            url, headers={"Range": f"bytes={done}-", "User-Agent": USER_AGENT}
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                if done and response.status != 206:
                    partial.unlink()
                    continue
                with partial.open("ab") as handle:
                    while chunk := response.read(CHUNK):
                        handle.write(chunk)
                        done += len(chunk)
                        if not quiet:
                            print(f"\r{dest.name}: {done / remote.size:6.1%}", end="", flush=True)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if not quiet:
                print(f"\n{dest.name}: attempt {attempt + 1} failed ({exc}), retrying")
            time.sleep(min(60, 2**attempt))
    if not quiet:
        print()
    size = partial.stat().st_size if partial.exists() else 0
    if size != remote.size:
        raise RuntimeError(f"{dest.name} is incomplete: {size} of {remote.size} bytes")
    partial.replace(dest)
    return remote


def md5_of(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return str(response.read().decode("utf-8"))
