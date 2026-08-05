from __future__ import annotations

import re
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)

NAV_TITLES = {
    "rechercher une offre",
    "cadres",
    "métiers it",
    "metiers it",
    "jeunes diplômés",
    "jeunes diplomes",
    "call center",
    "international",
    "entreprises qui rekrutent",
    "ils nous font confiance",
    "derniers articles",
    "actualité de l'emploi",
    "actualite de l'emploi",
    "outils rekruteurs",
    "tout pays",
    "maroc",
    "tunisie",
    "algérie",
    "algerie",
}


class ReKruteScraper:
    source = JobSource.REKRUTE.value
    BASE = "https://www.rekrute.com/offres.html"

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

    @staticmethod
    def _is_job_link(href: str, title: str) -> bool:
        h = href.lower()
        t = title.strip().lower()
        if t in NAV_TITLES or len(t) < 8:
            return False
        if any(x in h for x in ["offres-emploi-", "offre-emploi-", "-offre-", "annonce"]):
            return True
        if re.search(r"/\d{4,}", h) and "rekrute.com" in h:
            return True
        return False

    @retry(wait=wait_exponential(multiplier=1, min=1, max=8), stop=stop_after_attempt(3))
    async def search(self, query: str, locations: list[str], limit: int = 50) -> list[JobOffer]:
        client = await self._get_client()
        owns = self._client is None
        offers: list[JobOffer] = []
        try:
            response = await client.get(self.BASE, params={"keyword": query, "s": query, "p": 1})
            if response.status_code != 200:
                logger.warning("rekrute_http", status=response.status_code)
                return []
            soup = BeautifulSoup(response.text, "lxml")
            cards = soup.select(
                ".section .col-md-9 .media, .job-title, .post-title, div.section-content article, li.media"
            )
            if not cards:
                cards = soup.select("a[href*='offre']")
            seen: set[str] = set()
            for card in cards:
                link = card if card.name == "a" else card.select_one("a[href]")
                if not link or not link.get("href"):
                    continue
                href = link["href"]
                if href.startswith("/"):
                    href = f"https://www.rekrute.com{href}"
                title = link.get_text(strip=True) or query
                if href in seen or not self._is_job_link(href, title):
                    continue
                seen.add(href)
                company_el = card.select_one(".company, .entreprise, .titreEntreprise, span.info")
                company = company_el.get_text(strip=True) if company_el else "Entreprise Maroc"
                offer = make_offer(
                    source=JobSource.REKRUTE,
                    external_id=href,
                    title=title[:200],
                    company=company[:120],
                    url=href,
                    location="Maroc",
                    description=card.get_text(" ", strip=True)[:3000],
                    contract_type="internship" if any(k in title.lower() for k in ("stage", "pfe", "alternance")) else None,
                    raw={"html_snippet": str(card)[:2000]},
                )
                offers.append(offer)
                if len(offers) >= limit:
                    break
        finally:
            if owns:
                await client.aclose()
        logger.info("rekrute_search_done", count=len(offers), query=query)
        return offers
