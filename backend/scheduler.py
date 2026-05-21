import logging
from datetime import datetime, timezone
from typing import Callable, Awaitable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.base import JobLookupError

log = logging.getLogger(__name__)

_scheduler = AsyncIOScheduler()
_escalate_fn: Callable[[str], Awaitable[None]] | None = None


def init(escalate_fn: Callable[[str], Awaitable[None]]) -> None:
    global _escalate_fn
    _escalate_fn = escalate_fn
    _scheduler.start()
    log.info("Scheduler started")


def shutdown() -> None:
    _scheduler.shutdown(wait=False)


def schedule_checkin(user_phone: str, deadline_iso: str) -> None:
    deadline = datetime.fromisoformat(deadline_iso)
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)

    job_id = f"checkin:{user_phone}"
    cancel_checkin(user_phone)

    _scheduler.add_job(
        _escalate_fn,
        trigger="date",
        run_date=deadline,
        args=[user_phone],
        id=job_id,
        replace_existing=True,
    )
    log.info("Check-in scheduled for %s at %s", user_phone, deadline.isoformat())


def cancel_checkin(user_phone: str) -> None:
    job_id = f"checkin:{user_phone}"
    try:
        _scheduler.remove_job(job_id)
        log.info("Check-in cancelled for %s", user_phone)
    except JobLookupError:
        pass
