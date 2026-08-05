from __future__ import annotations

import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from agentcv.application.graphs import ApplicationPipeline
from agentcv.application.use_cases import DiscoverCompaniesUseCase, MonitorResponsesUseCase
from agentcv.config.logging import get_logger, setup_logging
from agentcv.config.settings import get_settings

logger = get_logger(__name__)


async def job_daily_search() -> None:
    settings = get_settings()
    logger.info("scheduler_daily_search_start")
    result = await ApplicationPipeline(settings).run(limit_per_source=8)
    logger.info("scheduler_daily_search_done", **{k: result.get(k) for k in ("offers", "unique")})


async def job_company_discovery() -> None:
    logger.info("scheduler_company_discovery_start")
    companies, emails = await DiscoverCompaniesUseCase().execute(limit=20, discover_emails=True)
    logger.info(
        "scheduler_company_discovery_done",
        companies=len(companies),
        emails=len(emails),
    )


async def job_inbox_monitor() -> None:
    logger.info("scheduler_inbox_monitor_start")
    records = await MonitorResponsesUseCase().execute()
    logger.info("scheduler_inbox_monitor_done", count=len(records))


async def _amain() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    scheduler = AsyncIOScheduler()
    scheduler.add_job(job_daily_search, "cron", hour=7, minute=0, id="daily_search")
    scheduler.add_job(job_company_discovery, "cron", hour=8, minute=0, id="company_discovery")
    scheduler.add_job(job_inbox_monitor, "interval", minutes=30, id="inbox_monitor")
    scheduler.start()
    logger.info("worker_started")
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()


def run() -> None:
    asyncio.run(_amain())


if __name__ == "__main__":
    run()
