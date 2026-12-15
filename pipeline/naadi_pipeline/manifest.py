import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record(data_dir: Path, key: str, path: Path, **fields: Any) -> dict[str, Any]:
    manifest_path = data_dir / "MANIFEST.json"
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
    )
    entry = {
        "file": str(path.relative_to(data_dir)).replace("\\", "/"),
        "bytes": path.stat().st_size,
        "sha256": sha256_of(path),
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        **fields,
    }
    manifest[key] = entry
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", "utf-8")
    return entry
