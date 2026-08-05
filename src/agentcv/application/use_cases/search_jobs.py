from __future__ import annotations

from agentcv.adapters.scrapers import (
    ScraperRegistry,
    build_default_scrapers,
    build_fast_scrapers,
    is_france_offer,
    is_ios_mobile_offer,
)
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
            limit_per_source = min(max(limit_per_source, 10), 25)

        # Force France-focused locations on this branch
        locs = locations or settings.location_list
        if not any("france" in (loc or "").lower() or loc.lower() in {"paris", "lyon", "nantes", "bordeaux", "toulouse", "lille"} for loc in locs):
            locs = settings.location_list

        offers = await self.registry.search_all(query, locs, limit_per_source)
        france_offers = [o for o in offers if is_france_offer(o)]
        # Prefer iOS/mobile; if none match keywords, keep France offers for LLM scoring
        ios_offers = [o for o in france_offers if is_ios_mobile_offer(o)]
        filtered = ios_offers or france_offers

        logger.info(
            "search_jobs_done",
            total=len(offers),
            france=len(france_offers),
            ios_mobile=len(ios_offers),
            returned=len(filtered),
            query=query,
            fast=settings.fast_mode,
        )
        return filtered
