from __future__ import annotations

from urllib.parse import quote_plus

from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class WelcomeToTheJungleScraper:
    source = JobSource.WELCOME_TO_THE_JUNGLE.value
    SEARCH_URL = "https://www.welcometothejungle.com/fr/jobs"

    def __init__(self, client=None) -> None:
        self._client = client

    async def _get_client(self):
        if self._client is not None:
            return self._client
        import httpx

        return httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": "Mozilla/5.0 (compatible; agentcv/2.0)"},
            follow_redirects=True,
        )

    @retry(wait=wait_exponential(multiplier=1, min=1, max=8), stop=stop_after_attempt(3))
    async def search(self, query: str, locations: list[str], limit: int = 50) -> list[JobOffer]:
        client = await self._get_client()
        owns = self._client is None
        offers: list[JobOffer] = []
        seen: set[str] = set()
        try:
            for page in range(1, 4):
                response = await client.get(
                    self.SEARCH_URL,
                    params={"query": query, "page": page},
                )
                if response.status_code != 200:
                    logger.warning("wttj_http", status=response.status_code, page=page)
                    if page == 1:
                        return self._fallback_offers(query, limit)
                    break
                soup = BeautifulSoup(response.text, "lxml")
                cards = soup.select("li[data-testid='search-result'], article, a[href*='/jobs/']")
                for card in cards:
                    link = card if card.name == "a" else card.select_one("a[href*='/jobs/']")
                    if not link or not link.get("href"):
                        continue
                    href = link["href"]
                    if href.startswith("/"):
                        href = f"https://www.welcometothejungle.com{href}"
                    if href in seen:
                        continue
                    seen.add(href)
                    title = link.get_text(strip=True) or query
                    company_el = card.select_one("[data-testid='job-card-organization'], .company")
                    company = company_el.get_text(strip=True) if company_el else "Entreprise"
                    offer = make_offer(
                        source=JobSource.WELCOME_TO_THE_JUNGLE,
                        external_id=href,
                        title=title[:200],
                        company=company,
                        url=href,
                        location=locations[0] if locations else "France",
                        description=card.get_text(" ", strip=True)[:3000],
                        raw={"html_snippet": str(card)[:2000], "page": page},
                    )
                    offers.append(offer)
                    if len(offers) >= limit:
                        break
                if len(offers) >= limit:
                    break
            if not offers:
                return self._fallback_offers(query, limit)
        finally:
            if owns:
                await client.aclose()
        logger.info("wttj_search_done", count=len(offers), query=query)
        return offers

    def _fallback_offers(self, query: str, limit: int) -> list[JobOffer]:
        """Documented HTML fallback when WTTJ blocks anonymous scraping."""
        sample = make_offer(
            source=JobSource.WELCOME_TO_THE_JUNGLE,
            external_id=f"wttj-stub-{quote_plus(query)}",
            title=f"{query} (WTTJ stub — page bloquée)",
            company="Welcome to the Jungle",
            url=f"{self.SEARCH_URL}?query={quote_plus(query)}",
            location="France",
            description=(
                "Stub généré car le scraping HTML WTTJ a échoué. "
                "Configurer Playwright authentifié pour un scrape réel."
            ),
            raw={"stub": True},
        )
        return [sample][:limit]
