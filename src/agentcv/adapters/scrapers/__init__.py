from __future__ import annotations

from agentcv.adapters.scrapers.emploi_ma import EmploiMaScraper
from agentcv.adapters.scrapers.greenhouse import GreenhouseScraper
from agentcv.adapters.scrapers.lever import LeverScraper
from agentcv.adapters.scrapers.rekrute import ReKruteScraper
from agentcv.adapters.scrapers.remoteok import RemoteOKScraper
from agentcv.adapters.scrapers.smartrecruiters import SmartRecruitersScraper
from agentcv.adapters.scrapers.stubs import (
    GlassdoorScraper,
    IndeedScraper,
    LinkedInScraper,
    WellfoundScraper,
)
from agentcv.adapters.scrapers.wttj import WelcomeToTheJungleScraper
from agentcv.domain.entities.models import JobOffer


def build_default_scrapers() -> list:
    return [
        RemoteOKScraper(),
        GreenhouseScraper(),
        LeverScraper(),
        SmartRecruitersScraper(),
        EmploiMaScraper(),
        ReKruteScraper(),
        WelcomeToTheJungleScraper(),
        LinkedInScraper(),
        IndeedScraper(),
        GlassdoorScraper(),
        WellfoundScraper(),
    ]


def build_fast_scrapers() -> list:
    """Only fast public APIs — skip slow HTML scrapers."""
    return [
        RemoteOKScraper(),
        GreenhouseScraper(),
        LeverScraper(),
    ]


def build_job_scrapers() -> list:
    """Public APIs + Morocco/France boards, without authenticated stubs."""
    return [
        RemoteOKScraper(),
        GreenhouseScraper(),
        LeverScraper(),
        SmartRecruitersScraper(),
        EmploiMaScraper(),
        ReKruteScraper(),
        WelcomeToTheJungleScraper(),
    ]


class ScraperRegistry:
    def __init__(self, scrapers: list | None = None) -> None:
        self.scrapers = scrapers or build_default_scrapers()

    async def search_all(
        self, query: str, locations: list[str], limit_per_source: int = 25
    ) -> list[JobOffer]:
        results: list[JobOffer] = []
        for scraper in self.scrapers:
            try:
                batch = await scraper.search(query, locations, limit=limit_per_source)
                results.extend(batch)
            except Exception:  # noqa: BLE001
                continue
        return results
