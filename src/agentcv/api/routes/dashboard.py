from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from agentcv.adapters.discovery.hr_seed import load_hr_emails
from agentcv.adapters.persistence.database import get_session_factory, init_db
from agentcv.adapters.persistence.repositories import (
    ApplicationRepository,
    CompanyRepository,
    EmailRepository,
    JobRepository,
    ResponseRepository,
)
from agentcv.config.settings import Settings, get_settings

router = APIRouter(tags=["dashboard"])
templates = Jinja2Templates(directory="templates")


@router.get("/", response_class=HTMLResponse)
async def dashboard_home(request: Request, settings: Settings = Depends(get_settings)):
    metrics = await _collect_metrics(settings)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "metrics": metrics,
            "generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
    )


@router.get("/api/dashboard/metrics")
async def dashboard_metrics(settings: Settings = Depends(get_settings)):
    return await _collect_metrics(settings)


def _load_local_summary() -> dict:
    path = Path("data/output/pfe_run_summary.json")
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


async def _collect_metrics(settings: Settings) -> dict:
    hr_seed = load_hr_emails()
    summary = _load_local_summary()

    base = {
        "offers_scraped": int(summary.get("offers_found") or 0),
        "emails_scraped": 0,
        "hr_emails_curated": len(hr_seed),
        "emails_total": len(hr_seed),
        "emails_sent": 0,
        "offers_with_email_sent": 0,
        "companies_discovered": 0,
        "applications_prepared": 0,
        "dry_run": settings.dry_run,
        "auto_apply_enabled": settings.auto_apply_enabled,
        "match_threshold": settings.match_threshold,
        "applications_by_status": {},
        "recent_sent": [],
        "source": "mixed",
    }

    # From last local pipeline summary
    processed = summary.get("processed") or summary.get("matched_or_prepared") or []
    if isinstance(processed, list):
        sent_like = [
            p
            for p in processed
            if str(p.get("status", "")).lower() in {"sent", "dry_run_logged"}
        ]
        base["applications_prepared"] = len(processed)
        if not base["emails_sent"]:
            base["emails_sent"] = len(sent_like)
            base["offers_with_email_sent"] = len(
                {p.get("company") or p.get("url") or p.get("title") for p in sent_like}
            )
        emails_in_summary = summary.get("emails") or []
        if isinstance(emails_in_summary, list):
            base["emails_scraped"] = len(emails_in_summary)

    try:
        await init_db(settings)
        factory = get_session_factory(settings)
        async with factory() as session:
            apps_repo = ApplicationRepository(session)
            by_status = await apps_repo.count_by_status()
            sent = by_status.get("sent", 0)
            dry = by_status.get("dry_run_logged", 0)
            offers_db = await JobRepository(session).count_offers()
            emails_db = await EmailRepository(session).count()
            companies = await CompanyRepository(session).count()
            apps = await apps_repo.list_applications(limit=50)

            if offers_db:
                base["offers_scraped"] = offers_db
            base["emails_scraped"] = max(base["emails_scraped"], emails_db)
            base["emails_total"] = base["emails_scraped"] + base["hr_emails_curated"]
            base["companies_discovered"] = companies
            base["emails_sent"] = max(base["emails_sent"], sent + dry)
            base["offers_with_email_sent"] = max(
                base["offers_with_email_sent"],
                sent + dry,
            )
            base["applications_by_status"] = by_status
            base["recent_sent"] = [
                {
                    "company": a.company_name,
                    "title": a.job_title,
                    "email": a.recipient_email,
                    "status": a.status.value,
                    "score": a.global_score,
                }
                for a in apps
                if a.status.value in {"sent", "dry_run_logged"}
            ][:20]
            base["source"] = "database+files"
            try:
                by_class = await ResponseRepository(session).count_by_classification()
                base["responses_by_class"] = by_class
            except Exception:  # noqa: BLE001
                base["responses_by_class"] = {}
    except Exception as exc:  # noqa: BLE001
        base["db_error"] = str(exc)
        base["emails_total"] = base["emails_scraped"] + base["hr_emails_curated"]
        base["source"] = "files_only"

    return base
