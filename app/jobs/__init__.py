from __future__ import annotations

from datetime import time

from app.jobs.digest_job import make_digest_job, make_digest_now
from app.jobs.poller_job import make_poller_job
from app.logging_conf import get_logger

logger = get_logger(__name__)


def setup_jobs(application, services) -> None:
    job_queue = application.job_queue
    if job_queue is None:
        raise RuntimeError(
            "JobQueue is unavailable. Install the job-queue extra: "
            'pip install "python-telegram-bot[job-queue]"'
        )

    services.digest_now = make_digest_now(services, application.bot)

    digest_callback = make_digest_job(services)
    for hour, minute in services.settings.digest_time_list:
        job_queue.run_daily(
            digest_callback,
            time=time(hour=hour, minute=minute, tzinfo=services.settings.tz),
            name=f"digest-{hour:02d}{minute:02d}",
        )

    job_queue.run_repeating(
        make_poller_job(services),
        interval=services.settings.poll_interval_market_seconds,
        first=10,
        name="news-poller",
    )

    logger.info(
        "jobs_scheduled",
        extra={
            "digest_times": len(services.settings.digest_time_list),
            "poll_interval": services.settings.poll_interval_market_seconds,
        },
    )
