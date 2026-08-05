from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.adapters.scrapers.base import make_offer
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource

logger = get_logger(__name__)


class SmartRecruitersScraper:
    """Public SmartRecruiters postings API."""

    source = JobSource.SMARTRECRUITERS.value

    def __init__(self, companies: list[str] | None = None, client=None) -> None:
        self.companies = companies or ["Visa", "Siemens", "Wipro", "SchneiderElectric"]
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
                url = f"https://api.smartrecruiters.com/v1/companies/{company}/postings"
                try:
                    response = await client.get(url, params={"limit": min(limit, 100), "q": query})
                    if response.status_code != 200:
                        continue
                    content = response.json().get("content", [])
                except Exception as exc:  # noqa: BLE001
                    logger.warning("smartrecruiters_failed", company=company, error=str(exc))
                    continue
                for job in content:
                    title = job.get("name") or ""
                    loc_obj = job.get("location") or {}
                    loc = ", ".join(
                        filter(
                            None,
                            [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")],
                        )
                    )
                    text = title.lower()
                    if q and not any(tok in text for tok in q.split()):
                        continue
                    ref = job.get("ref") or job.get("id") or title
                    apply_url = (
                        (job.get("ref") or {}).get("jobAdUrl")
                        if isinstance(job.get("ref"), dict)
                        else None
                    )
                    offer = make_offer(
                        source=JobSource.SMARTRECRUITERS,
                        external_id=f"{company}:{job.get('id') or ref}",
                        title=title,
                        company=company,
                        url=apply_url
                        or f"https://jobs.smartrecruiters.com/{company}/{job.get('id', '')}",
                        location=loc or None,
                        description=job.get("jobAd", {}).get("sections", {}).get("jobDescription", {}).get(
                            "text", ""
                        )
                        if isinstance(job.get("jobAd"), dict)
                        else "",
                        contract_type=(job.get("typeOfEmployment") or {}).get("label"),
                        raw=job,
                    )
                    offers.append(offer)
                    if len(offers) >= limit:
                        return offers
        finally:
            if owns:
                await client.aclose()
        logger.info("smartrecruiters_search_done", count=len(offers), query=query)
        return offers
