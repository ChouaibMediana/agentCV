from __future__ import annotations

from agentcv.adapters.discovery import COUNTRIES, SECTORS, CompanyDiscoveryAgent, EmailDiscoveryAgent
from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import Company, PublicEmail

logger = get_logger(__name__)


class DiscoverCompaniesUseCase:
    def __init__(
        self,
        company_agent: CompanyDiscoveryAgent | None = None,
        email_agent: EmailDiscoveryAgent | None = None,
    ) -> None:
        self.company_agent = company_agent or CompanyDiscoveryAgent()
        self.email_agent = email_agent or EmailDiscoveryAgent()

    async def execute(
        self,
        sectors: list[str] | None = None,
        countries: list[str] | None = None,
        limit: int = 50,
        discover_emails: bool = True,
    ) -> tuple[list[Company], list[PublicEmail]]:
        companies = await self.company_agent.discover(
            sectors or SECTORS, countries or COUNTRIES, limit=limit
        )
        emails: list[PublicEmail] = []
        if discover_emails:
            for company in companies:
                found = await self.email_agent.discover(company)
                emails.extend(found)
        logger.info(
            "discover_companies_done",
            companies=len(companies),
            emails=len(emails),
        )
        return companies, emails
