from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from agentcv.application.graphs import ApplicationPipeline
from agentcv.application.use_cases import (
    DiscoverCompaniesUseCase,
    MonitorResponsesUseCase,
    SearchJobsUseCase,
)
from agentcv.application.use_cases.blast_until import BlastUntilUseCase
from agentcv.application.use_cases.run_discovery_cycle import RunDiscoveryCycleUseCase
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
    limit_per_source: int = Field(default=20, ge=1, le=100)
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


class CyclePayload(BaseModel):
    queries_per_run: int = Field(default=4, ge=1, le=10)
    limit_per_source: int = Field(default=20, ge=5, le=50)
    companies_limit: int = Field(default=12, ge=3, le=40)
    discover_emails: bool = True
    run_pipeline: bool = True
    prefer_new_offers: bool = True
    hr_blast_after: bool = False
    target_sent: int = Field(default=20, ge=1, le=50)


class BlastUntilPayload(BaseModel):
    target_sent: int = Field(default=20, ge=1, le=50)
    max_rounds: int = Field(default=12, ge=1, le=30)
    notify: bool = True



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
    return {"count": len(offers), "offers": [o.model_dump(mode="json") for o in offers[:100]]}


@router.post("/companies/discover")
async def webhook_company_discovery(
    payload: DiscoveryPayload,
    _: None = Depends(verify_n8n_secret),
):
    companies, emails = await DiscoverCompaniesUseCase().execute(
        sectors=payload.sectors,
        countries=payload.countries or ["France"],
        limit=payload.limit,
        discover_emails=payload.discover_emails,
    )
    # Persist newly found public emails into hr list
    from agentcv.adapters.discovery.hr_seed import append_hr_emails

    merge = append_hr_emails(
        [
            {
                "email": e.email,
                "company": next((c.name for c in companies if c.id == e.company_id), "Entreprise"),
                "sector": "IT",
                "country": "France",
                "source_url": e.source_url,
            }
            for e in emails
        ]
    )
    seeded = load_hr_emails()
    return {
        "companies": [c.model_dump(mode="json") for c in companies],
        "emails": [e.model_dump(mode="json") for e in emails],
        "emails_persisted": merge,
        "hr_seed_count": len(seeded),
    }


@router.post("/run-cycle")
async def webhook_run_cycle(
    payload: CyclePayload,
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    """Each n8n Execute: rotate queries/cities, scrape new offers, discover & save emails."""
    cycle = await RunDiscoveryCycleUseCase(settings).execute(
        queries_per_run=payload.queries_per_run,
        limit_per_source=payload.limit_per_source,
        companies_limit=payload.companies_limit,
        discover_emails=payload.discover_emails,
        run_pipeline=payload.run_pipeline,
        prefer_new_offers=payload.prefer_new_offers,
    )
    hr_result = None
    if payload.hr_blast_after:
        hr_result = await SendToHRListUseCase(settings).execute(
            target_sent=payload.target_sent,
        )
    return {"cycle": cycle, "hr_blast": hr_result}


@router.post("/blast-until")
async def webhook_blast_until(
    payload: BlastUntilPayload,
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    """Loop discover+send until target_sent emails. Notifies Karim on each send."""
    return await BlastUntilUseCase(settings).execute(
        target_sent=payload.target_sent,
        max_rounds=payload.max_rounds,
        notify=payload.notify,
    )


@router.post("/applications/apply-queue")
async def webhook_apply_queue(
    _: None = Depends(verify_n8n_secret),
    settings: Settings = Depends(get_settings),
):
    pipeline = ApplicationPipeline(settings)
    result = await pipeline.run(limit_per_source=15)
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
