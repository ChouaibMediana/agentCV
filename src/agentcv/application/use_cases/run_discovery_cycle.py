"""Full discovery cycle for n8n: rotate queries, scrape more offers, discover & persist emails."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agentcv.adapters.discovery.company import (
    BANK_SEED_COMPANIES,
    SEED_COMPANIES,
    CompanyDiscoveryAgent,
    bank_companies,
)
from agentcv.adapters.discovery.email import EmailDiscoveryAgent
from agentcv.adapters.discovery.hr_seed import append_hr_emails, load_hr_emails
from agentcv.adapters.persistence.database import get_session_factory, init_db
from agentcv.adapters.persistence.repositories import CompanyRepository, EmailRepository, JobRepository
from agentcv.adapters.scrapers import ScraperRegistry, build_default_scrapers, build_fast_scrapers
from agentcv.application.rotation import next_search_batch
from agentcv.application.use_cases.search_jobs import SearchJobsUseCase
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings

logger = get_logger(__name__)
SEEN_OFFERS_FILE = Path("data/output/seen_offer_hashes.txt")


def _load_seen_hashes() -> set[str]:
    if not SEEN_OFFERS_FILE.exists():
        return set()
    return {
        line.strip()
        for line in SEEN_OFFERS_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def _save_seen_hashes(hashes: set[str], *, keep_last: int = 5000) -> None:
    SEEN_OFFERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ordered = list(hashes)[-keep_last:]
    SEEN_OFFERS_FILE.write_text("\n".join(ordered) + "\n", encoding="utf-8")


class RunDiscoveryCycleUseCase:
    """Each n8n execution searches *other* offers and emails (rotation + persistence)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def execute(
        self,
        *,
        queries_per_run: int = 4,
        limit_per_source: int = 20,
        companies_limit: int = 12,
        discover_emails: bool = True,
        run_pipeline: bool = True,
        prefer_new_offers: bool = True,
    ) -> dict[str, Any]:
        batch = next_search_batch(queries_per_run=queries_per_run)
        queries: list[str] = batch["queries"]
        locations: list[str] = batch["locations"]
        sectors: list[str] = batch["sectors"]
        company_offset: int = batch["company_offset"]

        scrapers = build_fast_scrapers() if self.settings.fast_mode else build_default_scrapers()
        registry = ScraperRegistry(scrapers)
        search = SearchJobsUseCase(registry)

        all_offers = []
        seen_run: set[str] = set()
        for query in queries:
            offers = await search.execute(query, locations, limit_per_source)
            for offer in offers:
                h = offer.content_hash or offer.compute_hash()
                if h in seen_run or offer.raw.get("stub"):
                    continue
                seen_run.add(h)
                all_offers.append(offer)

        previously_seen = _load_seen_hashes()
        new_offers = [o for o in all_offers if (o.content_hash or o.compute_hash()) not in previously_seen]
        pool = new_offers if (prefer_new_offers and new_offers) else all_offers

        for offer in all_offers:
            previously_seen.add(offer.content_hash or offer.compute_hash())
        _save_seen_hashes(previously_seen)

        # Persist offers if DB up
        saved_offers = 0
        try:
            await init_db(self.settings)
            factory = get_session_factory(self.settings)
            async with factory() as session:
                repo = JobRepository(session)
                for offer in all_offers:
                    await repo.upsert_offer(offer)
                    saved_offers += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning("cycle_persist_offers_failed", error=str(exc))

        # Banques d'abord (profil Karim), puis rotation du reste
        bank_offset = int(batch.get("bank_offset", 0))
        banks = BANK_SEED_COMPANIES or bank_companies()
        rotated_banks = banks[bank_offset % len(banks) :] + banks[: bank_offset % len(banks)]
        bank_slice = rotated_banks[: max(6, companies_limit // 2)]
        other_seeds = [c for c in SEED_COMPANIES if c not in bank_slice]
        rotated_other = (
            other_seeds[company_offset % max(len(other_seeds), 1) :]
            + other_seeds[: company_offset % max(len(other_seeds), 1)]
        )
        mixed_seeds = bank_slice + rotated_other
        company_agent = CompanyDiscoveryAgent(seeds=mixed_seeds)
        # Force Banking/FinTech sectors so bank pages are crawled every run
        bank_sectors = list({*sectors, "Banking", "FinTech"})
        companies = await company_agent.discover(bank_sectors, ["France"], limit=companies_limit)

        discovered_emails: list[dict] = []
        bank_emails = 0
        if discover_emails:
            email_agent = EmailDiscoveryAgent(max_pages=12)
            for company in companies:
                found = await email_agent.discover(company)
                is_bank = (company.sector or "").lower() in {"banking", "fintech"} or bool(
                    (company.raw or {}).get("banking")
                )
                for e in found:
                    discovered_emails.append(
                        {
                            "email": e.email,
                            "company": company.name,
                            "sector": company.sector or ("Banking" if is_bank else "IT"),
                            "country": "France",
                            "source_url": e.source_url,
                        }
                    )
                    if is_bank:
                        bank_emails += 1

        merge_result = append_hr_emails(discovered_emails)
        hr_total = len(load_hr_emails())

        try:
            await init_db(self.settings)
            factory = get_session_factory(self.settings)
            async with factory() as session:
                crepo = CompanyRepository(session)
                erepo = EmailRepository(session)
                for c in companies:
                    await crepo.upsert(c)
                for item in merge_result.get("new_emails") or []:
                    from agentcv.domain.entities.models import PublicEmail
                    from agentcv.domain.value_objects.enums import EmailType

                    await erepo.save(
                        PublicEmail(
                            email=item["email"],
                            source_url=item.get("source_url") or "discovery",
                            email_type=EmailType.RECRUITMENT,
                        )
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("cycle_persist_companies_failed", error=str(exc))

        pipeline_result = None
        if run_pipeline and pool:
            from agentcv.application.use_cases.process_offer import ProcessOfferUseCase

            uc = ProcessOfferUseCase(self.settings)
            results = []
            max_n = self.settings.max_offers_to_process
            for offer in pool[:max_n]:
                result = await uc.execute(offer)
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
            pipeline_result = {
                "processed": len(results),
                "results": results,
                "note": "adapted CV/letter from Karim profile for matched offers",
            }

        logger.info(
            "discovery_cycle_done",
            queries=queries,
            locations=locations,
            offers=len(all_offers),
            new_offers=len(new_offers),
            emails_added=merge_result.get("added"),
            hr_total=hr_total,
        )

        return {
            "rotation": {
                "queries": queries,
                "locations": locations,
                "sectors": sectors,
                "company_offset": company_offset,
                "next": batch["rotation"],
            },
            "offers": {
                "total_found": len(all_offers),
                "new_this_run": len(new_offers),
                "saved": saved_offers,
                "sample": [
                    {
                        "title": o.title,
                        "company": o.company,
                        "location": o.location,
                        "url": o.url,
                    }
                    for o in pool[:15]
                ],
            },
            "emails": {
                "discovered_this_run": len(discovered_emails),
                "bank_fintech_emails": bank_emails,
                "newly_persisted": merge_result.get("added", 0),
                "hr_list_total": hr_total,
                "new_emails": merge_result.get("new_emails") or [],
            },
            "companies": {
                "count": len(companies),
                "names": [c.name for c in companies],
                "banking_focus": [c.name for c in companies if (c.sector or "").lower() in {"banking", "fintech"}],
            },
            "pipeline": pipeline_result,
        }
