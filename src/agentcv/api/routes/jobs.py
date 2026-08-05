from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from agentcv.adapters.persistence.database import get_session_factory, init_db
from agentcv.adapters.persistence.repositories import (
    ApplicationRepository,
    CompanyRepository,
    EmailRepository,
    JobRepository,
    ResponseRepository,
)
from agentcv.application.graphs import ApplicationPipeline
from agentcv.application.use_cases import DiscoverCompaniesUseCase, SearchJobsUseCase
from agentcv.config.settings import Settings, get_settings

router = APIRouter(prefix="/api", tags=["api"])


class SearchRequest(BaseModel):
    query: str | None = None
    locations: list[str] | None = None
    limit_per_source: int = Field(default=15, ge=1, le=100)


@router.get("/health")
async def health():
    return {"status": "ok", "service": "agentcv"}


@router.post("/jobs/search")
async def search_jobs(payload: SearchRequest, settings: Settings = Depends(get_settings)):
    offers = await SearchJobsUseCase().execute(
        payload.query or settings.default_query,
        payload.locations or settings.location_list,
        payload.limit_per_source,
    )
    # Persist if DB available
    try:
        await init_db(settings)
        factory = get_session_factory(settings)
        async with factory() as session:
            repo = JobRepository(session)
            saved = 0
            for offer in offers:
                if offer.raw.get("stub"):
                    continue
                await repo.upsert_offer(offer)
                saved += 1
    except Exception:  # noqa: BLE001
        saved = 0
    return {
        "count": len(offers),
        "saved": saved,
        "offers": [o.model_dump(mode="json") for o in offers[:100]],
    }


@router.post("/pipeline/run")
async def run_pipeline(payload: SearchRequest, settings: Settings = Depends(get_settings)):
    result = await ApplicationPipeline(settings).run(
        query=payload.query,
        locations=payload.locations,
        limit_per_source=payload.limit_per_source,
    )
    return result


@router.post("/companies/discover")
async def discover_companies(settings: Settings = Depends(get_settings)):
    companies, emails = await DiscoverCompaniesUseCase().execute(discover_emails=False)
    try:
        await init_db(settings)
        factory = get_session_factory(settings)
        async with factory() as session:
            crepo = CompanyRepository(session)
            erepo = EmailRepository(session)
            for c in companies:
                await crepo.upsert(c)
            # second pass with emails for a subset
            companies2, emails2 = await DiscoverCompaniesUseCase().execute(
                limit=5, discover_emails=True
            )
            for e in emails2:
                await erepo.save(e)
            emails = emails2
            companies = companies2 or companies
    except Exception:  # noqa: BLE001
        pass
    return {
        "companies": [c.model_dump(mode="json") for c in companies],
        "emails": [e.model_dump(mode="json") for e in emails],
    }


@router.get("/stats")
async def stats(settings: Settings = Depends(get_settings)):
    try:
        await init_db(settings)
        factory = get_session_factory(settings)
        async with factory() as session:
            return {
                "offers": await JobRepository(session).count_offers(),
                "companies": await CompanyRepository(session).count(),
                "emails": await EmailRepository(session).count(),
                "applications_by_status": await ApplicationRepository(session).count_by_status(),
                "responses_by_class": await ResponseRepository(session).count_by_classification(),
            }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc), "offers": 0, "companies": 0, "emails": 0}
