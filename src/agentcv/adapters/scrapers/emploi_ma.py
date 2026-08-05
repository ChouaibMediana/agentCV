from __future__ import annotations

from urllib.parse import quote_plus

from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class EmploiMaScraper:
    source = JobSource.EMPLOI_MA.value
    BASE = "https://www.emploi.ma/recherche-jobs-maroc"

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
        try:
            url = f"{self.BASE}/{quote_plus(query)}"
            response = await client.get(url)
            if response.status_code != 200:
                logger.warning("emploi_ma_http", status=response.status_code)
                return []
            soup = BeautifulSoup(response.text, "lxml")
            cards = soup.select(".card-job, .job-item, article.job-search-card, .job-title")
            if not cards:
                cards = soup.select("a[href*='/emploi/'], a[href*='/offre']")
            seen: set[str] = set()
            for card in cards:
                link = card if card.name == "a" else card.select_one("a[href]")
                if not link or not link.get("href"):
                    continue
                href = link["href"]
                if href.startswith("/"):
                    href = f"https://www.emploi.ma{href}"
                if href in seen:
                    continue
                seen.add(href)
                title = link.get_text(strip=True) or query
                company_el = card.select_one(".card-job-company, .company, .employeur")
                company = company_el.get_text(strip=True) if company_el else "Entreprise"
                loc_el = card.select_one(".card-job-location, .location, .ville")
                location = loc_el.get_text(strip=True) if loc_el else "Maroc"
                offer = make_offer(
                    source=JobSource.EMPLOI_MA,
                    external_id=href,
                    title=title,
                    company=company,
                    url=href,
                    location=location,
                    description=card.get_text(" ", strip=True)[:3000],
                    raw={"html_snippet": str(card)[:2000]},
                )
                offers.append(offer)
                if len(offers) >= limit:
                    break
        finally:
            if owns:
                await client.aclose()
        logger.info("emploi_ma_search_done", count=len(offers), query=query)
        return offers
