from __future__ import annotations

from agentcv.adapters.scrapers import ScraperRegistry, build_default_scrapers, build_fast_scrapers
from agentcv.config.logging import get_logger
from agentcv.config.settings import get_settings
from agentcv.domain.entities.models import JobOffer

logger = get_logger(__name__)


class SearchJobsUseCase:
    def __init__(self, registry: ScraperRegistry | None = None) -> None:
        self.registry = registry

    async def execute(
        self, query: str, locations: list[str], limit_per_source: int = 25
    ) -> list[JobOffer]:
        settings = get_settings()
        if self.registry is None:
            scrapers = build_fast_scrapers() if settings.fast_mode else build_default_scrapers()
            self.registry = ScraperRegistry(scrapers)
        if settings.fast_mode:
            limit_per_source = min(limit_per_source, 5)
        offers = await self.registry.search_all(query, locations, limit_per_source)
        logger.info("search_jobs_done", total=len(offers), query=query, fast=settings.fast_mode)
        return offers
