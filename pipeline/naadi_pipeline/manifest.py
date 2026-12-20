import hashlib
import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def locked(path: Path, timeout_s: float = 120) -> Iterator[None]:
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.monotonic() > deadline:
                raise TimeoutError(f"Couldn't lock {path}") from None
            time.sleep(0.2)
    try:
        yield
    finally:
        os.close(fd)
        lock.unlink(missing_ok=True)


def record(data_dir: Path, key: str, path: Path, **fields: Any) -> dict[str, Any]:
    entry = {
        "file": str(path.relative_to(data_dir)).replace("\\", "/"),
        "bytes": path.stat().st_size,
        "sha256": sha256_of(path),
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        **fields,
    }
    manifest_path = data_dir / "MANIFEST.json"
    with locked(manifest_path):
        manifest: dict[str, Any] = (
            json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
        )
        manifest[key] = entry
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", "utf-8")
    return entry
