from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from agentcv.application.graphs import ApplicationPipeline
from agentcv.application.use_cases import (
    DiscoverCompaniesUseCase,
    MonitorResponsesUseCase,
    SearchJobsUseCase,
)
from agentcv.application.use_cases.send_hr_list import SendToHRListUseCase
from agentcv.adapters.discovery.hr_seed import load_hr_emails
from agentcv.config.settings import Settings, get_settings

router = APIRouter(prefix="/webhooks", tags=["n8n-webhooks"])


def verify_n8n_secret(
    x_n8n_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if x_n8n_secret != settings.n8n_webhook_secret:
        raise HTTPException(status_code=401, detail="Invalid n8n webhook secret")


class SearchPayload(BaseModel):
    query: str | None = None
    locations: list[str] | None = None
    limit_per_source: int = Field(default=10, ge=1, le=100)
    run_pipeline: bool = True
    recipient_email: str | None = None


class DiscoveryPayload(BaseModel):
    sectors: list[str] | None = None
    countries: list[str] | None = None
    limit: int = 30
    discover_emails: bool = True


class HRBlastPayload(BaseModel):
    target_sent: int = Field(default=20, ge=1, le=50)
    limit: int | None = Field(default=None, ge=1, le=50)
    start: int | None = Field(default=None, ge=0)


@router.post("/jobs/search")
async def webhook_jobs_search(
    payload: SearchPayload,
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    if payload.run_pipeline:
        pipeline = ApplicationPipeline(settings)
        return await pipeline.run(
            query=payload.query,
            locations=payload.locations,
            limit_per_source=payload.limit_per_source,
            recipient_email=payload.recipient_email,
        )
    offers = await SearchJobsUseCase().execute(
        payload.query or settings.default_query,
        payload.locations or settings.location_list,
        payload.limit_per_source,
    )
    return {"count": len(offers), "offers": [o.model_dump(mode="json") for o in offers[:50]]}


@router.post("/companies/discover")
async def webhook_company_discovery(
    payload: DiscoveryPayload,
    _: None = Depends(verify_n8n_secret),
):
    companies, emails = await DiscoverCompaniesUseCase().execute(
        sectors=payload.sectors,
        countries=payload.countries,
        limit=payload.limit,
        discover_emails=payload.discover_emails,
    )
    seeded = load_hr_emails()
    return {
        "companies": [c.model_dump(mode="json") for c in companies],
        "emails": [e.model_dump(mode="json") for e in emails],
        "hr_seed_count": len(seeded),
    }


@router.post("/applications/apply-queue")
async def webhook_apply_queue(
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    pipeline = ApplicationPipeline(settings)
    result = await pipeline.run(limit_per_source=5)
    return {"status": "processed", **result}


@router.post("/applications/hr-blast")
async def webhook_hr_blast(
    payload: HRBlastPayload,
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    return await SendToHRListUseCase(settings).execute(
        target_sent=payload.target_sent,
        limit=payload.limit,
        start=payload.start,
    )


@router.get("/hr-emails")
async def list_hr_emails(_: None = Depends(verify_n8n_secret)):
    items = load_hr_emails()
    return {"count": len(items), "emails": items}


@router.post("/mail/monitor")
async def webhook_mail_monitor(
    _: None = Depends(verify_n8n_secret),
):
    records = await MonitorResponsesUseCase().execute()
    return {
        "count": len(records),
        "responses": [r.model_dump(mode="json") for r in records],
    }
