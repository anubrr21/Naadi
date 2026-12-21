import argparse
import signal
import sys
from types import FrameType

import redis

from naadi.config import get_settings
from naadi.jobs import JobStore
from naadi.science import HANDLERS

running = True


def stop(signum: int, frame: FrameType | None) -> None:
    global running
    running = False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run NAADI background jobs.")
    parser.add_argument("--once", action="store_true", help="Process one job and exit.")
    args = parser.parse_args(argv)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    store = JobStore(redis.Redis.from_url(get_settings().redis_url))
    print("NAADI worker ready", flush=True)
    while running:
        job_id = store.run_next(HANDLERS, timeout=2)
        if job_id:
            job = store.get(job_id)
            print(f"job {job_id}: {job.status if job else 'missing'}", flush=True)
            if args.once:
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
