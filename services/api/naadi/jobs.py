import hashlib
import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import redis

Status = Literal["queued", "running", "done", "failed"]
QUEUE = "naadi:jobs"
JOB_TTL_S = 7 * 24 * 3600
Handler = Callable[[dict[str, Any], Callable[[float, str], None]], dict[str, Any]]


def input_hash(kind: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"kind": kind, "payload": payload}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _text(value: Any) -> str:
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


@dataclass
class Job:
    id: str
    kind: str
    status: Status
    progress: float
    message: str
    input_hash: str
    created_at: float
    finished_at: float | None
    cached: bool

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "progress": round(self.progress, 4),
            "message": self.message,
            "cached": self.cached,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


class JobStore:
    def __init__(self, client: redis.Redis) -> None:
        self.r = client

    def _key(self, job_id: str) -> str:
        return f"naadi:job:{job_id}"

    def _result_key(self, digest: str) -> str:
        return f"naadi:result:{digest}"

    def _write(self, job_id: str, fields: dict[str, Any]) -> None:
        self.r.hset(self._key(job_id), mapping={k: json.dumps(v) for k, v in fields.items()})
        self.r.expire(self._key(job_id), JOB_TTL_S)

    def submit(self, kind: str, payload: dict[str, Any]) -> Job:
        digest = input_hash(kind, payload)
        job_id = uuid.uuid4().hex
        cached = self.r.get(self._result_key(digest)) is not None
        now = time.time()
        fields: dict[str, Any] = {
            "kind": kind,
            "status": "done" if cached else "queued",
            "progress": 1.0 if cached else 0.0,
            "message": "Loaded from cache" if cached else "Waiting for a worker",
            "input_hash": digest,
            "created_at": now,
            "finished_at": now if cached else None,
            "cached": cached,
        }
        self._write(job_id, fields)
        if not cached:
            self.r.set(f"naadi:payload:{job_id}", json.dumps(payload), ex=JOB_TTL_S)
            self.r.lpush(QUEUE, job_id)
        job = self.get(job_id)
        assert job is not None
        return job

    def get(self, job_id: str) -> Job | None:
        raw = self.r.hgetall(self._key(job_id))
        if not raw:
            return None
        f = {_text(k): json.loads(_text(v)) for k, v in raw.items()}
        return Job(
            id=job_id,
            kind=f["kind"],
            status=f["status"],
            progress=float(f["progress"]),
            message=f["message"],
            input_hash=f["input_hash"],
            created_at=float(f["created_at"]),
            finished_at=f.get("finished_at"),
            cached=bool(f.get("cached", False)),
        )

    def result(self, job: Job) -> dict[str, Any] | None:
        raw = self.r.get(self._result_key(job.input_hash))
        if raw is None:
            return None
        out: dict[str, Any] = json.loads(_text(raw))
        return out

    def update(self, job_id: str, **fields: Any) -> None:
        self._write(job_id, fields)

    def run_next(self, handlers: dict[str, Handler], timeout: int = 5) -> str | None:
        popped = self.r.brpop([QUEUE], timeout=timeout)
        if not popped:
            return None
        job_id = _text(popped[1])
        job = self.get(job_id)
        if job is None:
            return job_id
        payload_raw = self.r.get(f"naadi:payload:{job_id}")
        handler = handlers.get(job.kind)
        if payload_raw is None or handler is None:
            self.update(
                job_id,
                status="failed",
                message=f"Unknown job kind '{job.kind}'",
                finished_at=time.time(),
            )
            return job_id
        self.update(job_id, status="running", message="Running", progress=0.0)

        def report(fraction: float, message: str) -> None:
            self.update(job_id, progress=max(0.0, min(1.0, fraction)), message=message)

        try:
            result = handler(json.loads(_text(payload_raw)), report)
        except Exception as exc:
            self.update(
                job_id,
                status="failed",
                message=f"{type(exc).__name__}: {exc}",
                finished_at=time.time(),
            )
            return job_id
        self.r.set(self._result_key(job.input_hash), json.dumps(result))
        self.update(
            job_id, status="done", progress=1.0, message="Finished", finished_at=time.time()
        )
        return job_id
