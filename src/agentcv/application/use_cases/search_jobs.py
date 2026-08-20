from __future__ import annotations

import re

from agentcv.adapters.scrapers import ScraperRegistry, build_default_scrapers, build_job_scrapers
from agentcv.config.logging import get_logger
from agentcv.config.settings import get_settings
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.services.job_relevance import CV_SEARCH_QUERIES, is_data_cv_offer

logger = get_logger(__name__)


def _expand_query(query: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\bOR\b", query, flags=re.IGNORECASE) if p.strip()]
    return parts or ([query.strip()] if query.strip() else [])


class SearchJobsUseCase:
    def __init__(self, registry: ScraperRegistry | None = None) -> None:
        self.registry = registry

    async def execute(
        self, query: str, locations: list[str], limit_per_source: int = 25
    ) -> list[JobOffer]:
        settings = get_settings()
        if self.registry is None:
            scrapers = build_job_scrapers() if settings.fast_mode else build_default_scrapers()
            self.registry = ScraperRegistry(scrapers)
        queries: list[str] = []
        seen_q: set[str] = set()
        for raw in [*_expand_query(query or ""), *CV_SEARCH_QUERIES]:
            key = raw.lower()
            if key in seen_q:
                continue
            seen_q.add(key)
            queries.append(raw)

        seen: set[str] = set()
        offers: list[JobOffer] = []
        per_source = max(8, min(limit_per_source, 25))
        for q in queries:
            batch = await self.registry.search_all(q, locations, per_source)
            for offer in batch:
                if not is_data_cv_offer(offer):
                    continue
                h = offer.content_hash or offer.compute_hash()
                if h in seen:
                    continue
                seen.add(h)
                offers.append(offer)
        logger.info(
            "search_jobs_done",
            total=len(offers),
            queries=len(queries),
            query=query,
            fast=settings.fast_mode,
        )
        return offers
