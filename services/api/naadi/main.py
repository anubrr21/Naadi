from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from naadi import __version__
from naadi.config import Settings, get_settings
from naadi.health import HealthReport, build_report
from naadi.layers import router as layers_router
from naadi.science_routes import router as science_router

app = FastAPI(title="NAADI API", version=__version__)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Content-Length", "Accept-Ranges"],
)

app.include_router(layers_router)
app.include_router(science_router)


@app.get("/api/health", response_model=HealthReport)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthReport:
    return build_report(settings)
