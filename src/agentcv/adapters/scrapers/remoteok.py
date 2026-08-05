from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class RemoteOKScraper:
    source = JobSource.REMOTEOK.value
    API_URL = "https://remoteok.com/api"

    def __init__(self, client=None) -> None:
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
        try:
            response = await client.get(self.API_URL)
            response.raise_for_status()
            data = response.json()
        finally:
            if owns:
                await client.aclose()

        offers: list[JobOffer] = []
        q = query.lower()
        for item in data:
            if not isinstance(item, dict) or "id" not in item:
                continue
            text = f"{item.get('position', '')} {item.get('tags', [])} {item.get('description', '')}".lower()
            if q and q not in text:
                continue
            offer = make_offer(
                source=JobSource.REMOTEOK,
                external_id=str(item["id"]),
                title=item.get("position") or "Untitled",
                company=item.get("company") or "Unknown",
                url=item.get("url") or f"https://remoteok.com/remote-jobs/{item['id']}",
                location=item.get("location") or "Remote",
                description=item.get("description") or "",
                contract_type="full_time",
                salary=str(item.get("salary_max") or item.get("salary_min") or "") or None,
                raw=item,
            )
            offers.append(offer)
            if len(offers) >= limit:
                break
        logger.info("remoteok_search_done", count=len(offers), query=query)
        return offers
