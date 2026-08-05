from __future__ import annotations

from agentcv.adapters.scrapers.greenhouse import GreenhouseScraper
from agentcv.adapters.scrapers.lever import LeverScraper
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

# France-only branch: no Morocco scrapers (EmploiMa / ReKrute).
FRANCE_MARKERS = (
    "france",
    "paris",
    "lyon",
    "marseille",
    "toulouse",
    "nantes",
    "bordeaux",
    "lille",
    "guyancourt",
    "île-de-france",
    "ile-de-france",
    "idf",
    "hauts-de-france",
    "provence",
    "occitanie",
    "rhône",
    "rhone",
    "france métropolitaine",
    "remote france",
    "télétravail france",
    "teletravail france",
)

NON_FRANCE_MARKERS = (
    "maroc",
    "morocco",
    "casablanca",
    "rabat",
    "tanger",
    "agadir",
    "marrakech",
    "tunisia",
    "tunisie",
    "algeria",
    "algérie",
    "algerie",
)

IOS_MOBILE_KEYS = (
    "ios",
    "swift",
    "swiftui",
    "xcode",
    "objective-c",
    "objective c",
    "objc",
    "mobile",
    "iphone",
    "ipad",
    "lead mobile",
    "développeur mobile",
    "developpeur mobile",
    "ingénieur mobile",
    "ingenieur mobile",
    "app store",
    "cocoa",
    "uikit",
    "combine",
    "freelance mobile",
    "mission ios",
    "react native",
    "banking",
    "banque",
    "fintech",
    "wallet",
    "paiement",
    "payment",
    "mobile banking",
)


def is_france_location(text: str) -> bool:
    blob = (text or "").lower()
    if not blob.strip():
        return False
    has_fr = any(m in blob for m in FRANCE_MARKERS)
    has_foreign = any(m in blob for m in NON_FRANCE_MARKERS)
    if has_foreign and not has_fr:
        return False
    return has_fr


def is_france_offer(offer: JobOffer) -> bool:
    blob = " ".join(
        [
            offer.location or "",
            offer.title or "",
            offer.company or "",
            (offer.description or "")[:800],
            offer.url or "",
        ]
    ).lower()
    if any(m in blob for m in NON_FRANCE_MARKERS) and not any(m in blob for m in FRANCE_MARKERS):
        return False
    if is_france_location(offer.location or ""):
        return True
    # Remote / unspecified: keep only if France is mentioned in the posting
    return any(m in blob for m in ("france", "paris", "lyon", "guyancourt", "île-de-france", "ile-de-france"))


def is_ios_mobile_offer(offer: JobOffer) -> bool:
    blob = f"{offer.title} {offer.description[:1200]}".lower()
    return any(k in blob for k in IOS_MOBILE_KEYS)


def build_default_scrapers() -> list:
    """France-oriented public sources (WTTJ + ATS)."""
    return [
        WelcomeToTheJungleScraper(),
        RemoteOKScraper(),
        GreenhouseScraper(),
        LeverScraper(),
        SmartRecruitersScraper(),
        LinkedInScraper(),
        IndeedScraper(),
        GlassdoorScraper(),
        WellfoundScraper(),
    ]


def build_fast_scrapers() -> list:
    """Fast public APIs + WTTJ (France)."""
    return [
        WelcomeToTheJungleScraper(),
        RemoteOKScraper(),
        GreenhouseScraper(),
        LeverScraper(),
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
