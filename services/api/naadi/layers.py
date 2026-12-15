import json
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from naadi.config import Settings, get_settings

router = APIRouter(prefix="/api")

DOMAIN_NAME = re.compile(r"^[a-z0-9-]{1,40}$")
BINARY_LAYERS = {
    "population.f32": "application/octet-stream",
    "water.u8": "application/octet-stream",
    "basemap.pmtiles": "application/vnd.pmtiles",
}
NO_DATA = "No data available for this area."
CACHE = {"Cache-Control": "public, max-age=3600"}


def domain_dir(settings: Settings, name: str) -> Path:
    if not DOMAIN_NAME.match(name):
        raise HTTPException(status_code=404, detail=NO_DATA)
    path = Path(settings.data_dir) / "processed" / name
    if not (path / "domain.json").is_file():
        raise HTTPException(status_code=404, detail=NO_DATA)
    return path


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=NO_DATA) from exc


SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/domains/{name}")
def get_domain(name: str, settings: SettingsDep) -> Any:
    return read_json(domain_dir(settings, name) / "domain.json")


@router.get("/domains/{name}/places")
def get_places(name: str, settings: SettingsDep) -> Any:
    return read_json(domain_dir(settings, name) / "places.geojson")


@router.get("/domains/{name}/provenance")
def get_provenance(name: str, settings: SettingsDep) -> Any:
    return read_json(domain_dir(settings, name) / "provenance.json")


@router.get("/domains/{name}/provenance/{layer}")
def get_layer_provenance(name: str, layer: str, settings: SettingsDep) -> Any:
    provenance = read_json(domain_dir(settings, name) / "provenance.json")
    if layer not in provenance:
        raise HTTPException(status_code=404, detail=f"No provenance recorded for layer '{layer}'.")
    return provenance[layer]


@router.get("/domains/{name}/files/{filename}")
def get_file(name: str, filename: str, settings: SettingsDep) -> FileResponse:
    if filename not in BINARY_LAYERS:
        raise HTTPException(status_code=404, detail=NO_DATA)
    path = domain_dir(settings, name) / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail=NO_DATA)
    return FileResponse(path, media_type=BINARY_LAYERS[filename], headers=CACHE)
