from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class GreenhouseScraper:
    """Public Greenhouse board API: https://boards-api.greenhouse.io/v1/boards/{board}/jobs"""

    source = JobSource.GREENHOUSE.value

    def __init__(self, boards: list[str] | None = None, client=None) -> None:
        self.boards = boards or [
            "openai",
            "anthropic",
            "stripe",
            "datadog",
            "notion",
            "huggingface",
            "mistralai",
            "deepmind",
            "scaleai",
        ]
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
            for board in self.boards:
                url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs"
                try:
                    response = await client.get(url, params={"content": "true"})
                    if response.status_code != 200:
                        continue
                    jobs = response.json().get("jobs", [])
                except Exception as exc:  # noqa: BLE001
                    logger.warning("greenhouse_board_failed", board=board, error=str(exc))
                    continue
                for job in jobs:
                    title = job.get("title") or ""
                    loc = ", ".join(
                        loc.get("name", "") for loc in job.get("offices", []) if loc.get("name")
                    ) or (job.get("location", {}) or {}).get("name")
                    text = f"{title} {job.get('content', '')}".lower()
                    if q and q not in text and not any(tok in text for tok in q.split()):
                        continue
                    offer = make_offer(
                        source=JobSource.GREENHOUSE,
                        external_id=f"{board}:{job.get('id')}",
                        title=title,
                        company=board.title(),
                        url=job.get("absolute_url") or "",
                        location=loc,
                        description=job.get("content") or "",
                        contract_type="full_time",
                        raw=job,
                    )
                    offers.append(offer)
                    if len(offers) >= limit:
                        return offers
        finally:
            if owns:
                await client.aclose()
        logger.info("greenhouse_search_done", count=len(offers), query=query)
        return offers
