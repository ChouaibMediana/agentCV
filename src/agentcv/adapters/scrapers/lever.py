from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class LeverScraper:
    """Public Lever postings API: https://api.lever.co/v0/postings/{company}?mode=json"""

    source = JobSource.LEVER.value

    def __init__(self, companies: list[str] | None = None, client=None) -> None:
        self.companies = companies or ["netflix", "spotify", "shopify", "twilio", "palantir"]
        self._client = client

    async def _get_client(self):
        if self._client is not None:
            return self._client
        import httpx

        return httpx.AsyncClient(timeout=30.0, headers={"User-Agent": "agentcv/2.0"})

    @retry(wait=wait_exponential(multiplier=1, min=1, max=8), stop=stop_after_attempt(3))
    async def search(self, query: str, locations: list[str], limit: int = 50) -> list[JobOffer]:
        client = await self._get_client()
        owns = self._client is None
        offers: list[JobOffer] = []
        q = query.lower()
        try:
            for company in self.companies:
                url = f"https://api.lever.co/v0/postings/{company}"
                try:
                    response = await client.get(url, params={"mode": "json"})
                    if response.status_code != 200:
                        continue
                    jobs = response.json()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("lever_company_failed", company=company, error=str(exc))
                    continue
                for job in jobs:
                    title = job.get("text") or ""
                    categories = job.get("categories") or {}
                    loc = categories.get("location")
                    desc_parts = job.get("descriptionPlain") or job.get("description") or ""
                    text = f"{title} {desc_parts}".lower()
                    if q and not any(tok in text for tok in q.split()):
                        continue
                    offer = make_offer(
                        source=JobSource.LEVER,
                        external_id=f"{company}:{job.get('id')}",
                        title=title,
                        company=company.title(),
                        url=job.get("hostedUrl") or job.get("applyUrl") or "",
                        location=loc,
                        description=desc_parts if isinstance(desc_parts, str) else str(desc_parts),
                        contract_type=categories.get("commitment"),
                        raw=job,
                    )
                    offers.append(offer)
                    if len(offers) >= limit:
                        return offers
        finally:
            if owns:
                await client.aclose()
        logger.info("lever_search_done", count=len(offers), query=query)
        return offers
