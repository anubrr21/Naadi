import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated, Any

import redis
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from naadi.config import Settings, get_settings
from naadi.jobs import JobStore
from naadi.science import MetricsRequest, TeroRequest, compute_metrics

router = APIRouter(prefix="/api")

RATE_LIMIT_PER_MIN = 30
EVENT_INTERVAL_S = 0.5
EVENT_MAX_S = 3600


def get_store(settings: Annotated[Settings, Depends(get_settings)]) -> JobStore:
    return JobStore(redis.Redis.from_url(settings.redis_url, socket_timeout=5))


StoreDep = Annotated[JobStore, Depends(get_store)]


def rate_limit(store: JobStore, request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    key = f"naadi:rate:{client}:{int(time.time() // 60)}"
    try:
        count = store.r.incr(key)
        store.r.expire(key, 120)
    except redis.RedisError as exc:
        raise HTTPException(503, "The job queue (Redis) isn't reachable.") from exc
    if int(count) > RATE_LIMIT_PER_MIN:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")


@router.post("/tero/run")
def submit_tero(body: TeroRequest, store: StoreDep, request: Request) -> dict[str, Any]:
    rate_limit(store, request)
    job = store.submit("tero", body.model_dump())
    return job.public()


@router.get("/jobs/{job_id}")
def get_job(job_id: str, store: StoreDep) -> dict[str, Any]:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(404, "No job with that id.")
    out = job.public()
    if job.status == "done":
        out["result"] = store.result(job)
    return out


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, store: StoreDep) -> StreamingResponse:
    if store.get(job_id) is None:
        raise HTTPException(404, "No job with that id.")

    async def stream() -> AsyncIterator[str]:
        started = time.monotonic()
        last = None
        while time.monotonic() - started < EVENT_MAX_S:
            job = store.get(job_id)
            if job is None:
                yield 'event: error\ndata: {"message": "The job expired."}\n\n'
                return
            snapshot = job.public()
            if snapshot != last:
                yield f"data: {json.dumps(snapshot)}\n\n"
                last = snapshot
            if job.status in ("done", "failed"):
                return
            await asyncio.sleep(EVENT_INTERVAL_S)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.post("/metrics")
def metrics(body: MetricsRequest, store: StoreDep, request: Request) -> dict[str, Any]:
    rate_limit(store, request)
    try:
        return compute_metrics(body)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, str(exc)) from exc
