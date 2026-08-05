"""Pipeline France iOS — freelance / sur site, adaptation CV Karim."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from agentcv.adapters.scrapers import ScraperRegistry, build_fast_scrapers, is_france_offer, is_ios_mobile_offer
from agentcv.application.use_cases.discover_companies import DiscoverCompaniesUseCase
from agentcv.application.use_cases.process_offer import ProcessOfferUseCase
from agentcv.config.settings import get_settings


async def main() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    queries = [
        "développeur iOS Swift",
        "Lead Mobile iOS",
        "freelance iOS Swift Paris",
        "ingénieur mobile iOS",
        "mission iOS SwiftUI",
        "Senior iOS developer France",
    ]
    locations = ["France", "Paris", "Lyon", "Nantes", "Bordeaux", "Toulouse", "Lille"]
    registry = ScraperRegistry(build_fast_scrapers())
    all_offers = []
    seen: set[str] = set()
    for q in queries:
        batch = await registry.search_all(q, locations, limit_per_source=12)
        for o in batch:
            if not is_france_offer(o):
                continue
            h = o.content_hash or o.compute_hash()
            if h in seen or o.raw.get("stub"):
                continue
            seen.add(h)
            all_offers.append(o)
        print(f"query={q!r} unique={len(all_offers)}")

    ios_first = [o for o in all_offers if is_ios_mobile_offer(o)]
    ranked_pool = ios_first or all_offers
    print("TOTAL_FRANCE", len(all_offers), "IOS_MOBILE", len(ios_first))

    companies, emails = await DiscoverCompaniesUseCase().execute(
        sectors=["FinTech", "Software Engineering", "SaaS", "Startups Tech", "HealthTech", "Cloud"],
        countries=["France"],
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
        ranked_pool,
        key=lambda o: (
            0 if is_ios_mobile_offer(o) else 1,
            -(len(o.description or "")),
        ),
    )
    results = []
    for offer in ranked[: settings.max_offers_to_process]:
        recipient = emails[0].email if emails else None
        result = await uc.execute(offer, recipient_email=recipient)
        app = result["application"]
        score = result.get("score")
        results.append(
            {
                "title": offer.title,
                "company": offer.company,
                "location": offer.location,
                "status": app.status.value,
                "score": score.global_score if score else None,
                "cv": app.cv_path,
                "letter": app.letter_path,
            }
        )
        print("PROCESSED", offer.title, offer.company, app.status.value)

    summary = {
        "focus": "France — Développeur / Lead Mobile iOS (freelance ou sur site)",
        "profile": "Abdelkarim Mediana",
        "offers_france": len(all_offers),
        "offers_ios": len(ios_first),
        "companies": len(companies),
        "emails": len(emails),
        "processed": results,
    }
    out = Path("data/output/france_ios_run_summary.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", out)


if __name__ == "__main__":
    asyncio.run(main())
