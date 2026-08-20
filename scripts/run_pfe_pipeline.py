"""PFE-focused run: DS/ML/Data Engineering internship queries, process matches, dry-run apply."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from agentcv.adapters.scrapers import ScraperRegistry
from agentcv.adapters.scrapers.greenhouse import GreenhouseScraper
from agentcv.adapters.scrapers.lever import LeverScraper
from agentcv.adapters.scrapers.rekrute import ReKruteScraper
from agentcv.adapters.scrapers.remoteok import RemoteOKScraper
from agentcv.adapters.scrapers.wttj import WelcomeToTheJungleScraper
from agentcv.application.use_cases.discover_companies import DiscoverCompaniesUseCase
from agentcv.application.use_cases.process_offer import ProcessOfferUseCase
from agentcv.config.settings import get_settings


INTERNSHIP_KEYS = ("intern", "stage", "pfe", "fellowship", "apprent", "alternance", "student")
TOPIC_KEYS = (
    "data",
    "machine learning",
    "ml ",
    " ai",
    "ai ",
    "pfe",
    "intern",
    "stage",
    "scientist",
    "deep learning",
    "data engineer",
    "data engineering",
    "data analyst",
    "analyste",
    "etl",
    "spark",
    "hadoop",
    "airflow",
    "big data",
    "pipeline",
)


async def main() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    queries = [
        "data science intern",
        "machine learning intern",
        "stage data scientist",
        "PFE machine learning",
        "ML internship",
        "data scientist internship",
        "data engineering intern",
        "stage data engineer",
        "PFE data engineering",
        "data engineer internship",
        "stage big data",
        "ETL intern spark",
    ]
    registry = ScraperRegistry(
        [
            RemoteOKScraper(),
            GreenhouseScraper(),
            LeverScraper(),
            ReKruteScraper(),
            WelcomeToTheJungleScraper(),
        ]
    )
    all_offers = []
    seen: set[str] = set()
    for q in queries:
        batch = await registry.search_all(q, ["Maroc", "France", "Canada", "Remote"], limit_per_source=12)
        for o in batch:
            h = o.content_hash or o.compute_hash()
            if h in seen or o.raw.get("stub"):
                continue
            blob = f"{o.title} {o.description}".lower()
            if not any(k in blob for k in TOPIC_KEYS):
                continue
            seen.add(h)
            all_offers.append(o)
        print(f"query={q!r} unique={len(all_offers)}")

    print("TOTAL", len(all_offers))
    companies, emails = await DiscoverCompaniesUseCase().execute(
        sectors=[
            "Data Science",
            "Machine Learning",
            "Data Engineering",
            "Big Data",
            "Intelligence Artificielle",
            "LLM",
            "Startups Tech",
        ],
        countries=["Maroc", "France", "Canada", "Suisse", "Belgique"],
        limit=15,
        discover_emails=True,
    )
    emails = [
        e
        for e in emails
        if "@" in e.email
        and not e.email.startswith("u003")
        and not any(x in e.email for x in ("legal", "press@", "noreply"))
    ]
    print("COMPANIES", len(companies), "EMAILS", len(emails))
    for e in emails:
        print("EMAIL", e.email, e.source_url)

    uc = ProcessOfferUseCase(settings)
    ranked = sorted(
        all_offers,
        key=lambda o: (
            0 if any(k in (o.title + " " + (o.description or "")).lower() for k in INTERNSHIP_KEYS) else 1,
            0
            if any(
                k in o.title.lower()
                for k in ("data", "ml", "machine", "ai", "scientist", "engineer", "etl", "spark")
            )
            else 1,
            -len(o.description or ""),
        ),
    )

    results = []
    for offer in ranked[:12]:
        recipient = None
        company_l = (offer.company or "").lower()
        for e in emails:
            root = e.email.split("@")[-1].split(".")[0].lower()
            if root and root in company_l:
                recipient = e.email
                break
        if not recipient and emails:
            recipient = emails[0].email
        try:
            out = await uc.execute(offer, recipient_email=recipient)
            app = out["application"]
            results.append(
                {
                    "title": offer.title,
                    "company": offer.company,
                    "url": offer.url,
                    "source": offer.source.value,
                    "score": app.global_score,
                    "status": app.status.value,
                    "recipient": app.recipient_email,
                    "cv": app.cv_path,
                    "letter": app.letter_path,
                }
            )
            print(
                "PROCESSED",
                round(app.global_score, 3),
                app.status.value,
                "|",
                offer.company,
                "|",
                offer.title[:55],
            )
        except Exception as exc:  # noqa: BLE001
            print("FAILED", offer.title[:40], exc)

    matched = [r for r in results if r["status"] != "skipped_low_score"]
    out = {
        "focus": "PFE Data Scientist / ML / Data Engineering — 6 mois — 2027",
        "offers_found": len(all_offers),
        "processed": results,
        "matched_or_prepared": matched,
        "emails": [e.model_dump(mode="json") for e in emails],
        "companies": [c.model_dump(mode="json") for c in companies],
        "dry_run": settings.dry_run,
        "threshold": settings.match_threshold,
    }
    path = Path("data/output/pfe_run_summary.json")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("MATCHED", len(matched), "/", len(results))
    print("SUMMARY", path)


if __name__ == "__main__":
    asyncio.run(main())
