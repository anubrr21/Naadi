import time
from typing import Literal

import psycopg
import redis
from pydantic import BaseModel

from naadi import __version__
from naadi.config import Settings


class ServiceStatus(BaseModel):
    ok: bool
    latency_ms: float | None = None
    detail: str


class HealthReport(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    services: dict[str, ServiceStatus]


def check_postgis(settings: Settings) -> ServiceStatus:
    start = time.perf_counter()
    try:
        with psycopg.connect(
            settings.database_url, connect_timeout=max(1, int(settings.dependency_timeout_s))
        ) as conn:
            row = conn.execute("SELECT postgis_version()").fetchone()
        version = str(row[0]).split()[0] if row else "unknown"
        return ServiceStatus(
            ok=True,
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
            detail=f"PostGIS {version}",
        )
    except Exception as exc:
        return ServiceStatus(ok=False, detail=f"Can't reach PostGIS: {type(exc).__name__}")


def check_redis(settings: Settings) -> ServiceStatus:
    start = time.perf_counter()
    try:
        client = redis.Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=settings.dependency_timeout_s,
            socket_timeout=settings.dependency_timeout_s,
        )
        client.ping()
        info = client.info("server")
        client.close()
        return ServiceStatus(
            ok=True,
            latency_ms=round((time.perf_counter() - start) * 1000, 1),
            detail=f"Redis {info.get('redis_version', 'unknown')}",
        )
    except Exception as exc:
        return ServiceStatus(ok=False, detail=f"Can't reach Redis: {type(exc).__name__}")


def build_report(settings: Settings) -> HealthReport:
    services = {"postgis": check_postgis(settings), "redis": check_redis(settings)}
    status: Literal["ok", "degraded"] = "ok" if all(s.ok for s in services.values()) else "degraded"
    return HealthReport(status=status, version=__version__, services=services)
