from __future__ import annotations

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class _CredentialStubScraper:
    """Base for anti-bot sources: requires API key / credentials; returns documented stubs otherwise."""

    source: str
    job_source: JobSource
    credential_attr: str
    docs_note: str

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _has_credentials(self) -> bool:
        return bool(getattr(self.settings, self.credential_attr, ""))

    async def search(self, query: str, locations: list[str], limit: int = 50) -> list[JobOffer]:
        if not self._has_credentials():
            logger.warning(
                "scraper_credentials_missing",
                source=self.source,
                note=self.docs_note,
            )
            stub = make_offer(
                source=self.job_source,
                external_id=f"{self.source}-stub-{query}",
                title=f"{query} ({self.source} stub)",
                company=f"{self.source.title()} Partner",
                url=f"https://example.com/{self.source}",
                location=locations[0] if locations else None,
                description=(
                    f"Connecteur {self.source} inactif : {self.docs_note}. "
                    f"Renseigner {self.credential_attr} dans .env."
                ),
                raw={"stub": True, "reason": "missing_credentials"},
            )
            return [stub][:limit]
        return await self._search_authenticated(query, locations, limit)

    async def _search_authenticated(
        self, query: str, locations: list[str], limit: int
    ) -> list[JobOffer]:
        raise NotImplementedError


class LinkedInScraper(_CredentialStubScraper):
    source = JobSource.LINKEDIN.value
    job_source = JobSource.LINKEDIN
    credential_attr = "linkedin_email"
    docs_note = "LinkedIn ToS interdit le scraping non officiel; utiliser l'API partenaire."


class IndeedScraper(_CredentialStubScraper):
    source = JobSource.INDEED.value
    job_source = JobSource.INDEED
    credential_attr = "indeed_api_key"
    docs_note = "Utiliser Indeed Publisher API avec INDEED_API_KEY."


class GlassdoorScraper(_CredentialStubScraper):
    source = JobSource.GLASSDOOR.value
    job_source = JobSource.GLASSDOOR
    credential_attr = "glassdoor_api_key"
    docs_note = "Glassdoor nécessite une clé API partenaire."


class WellfoundScraper(_CredentialStubScraper):
    source = JobSource.WELLFOUND.value
    job_source = JobSource.WELLFOUND
    credential_attr = "wellfound_api_key"
    docs_note = "Wellfound (AngelList) nécessite une clé API."
