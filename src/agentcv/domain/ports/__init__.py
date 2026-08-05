from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol
from uuid import UUID

from agentcv.domain.entities.models import (
    Application,
    Company,
    EmailLog,
    JobAnalysis,
    JobOffer,
    MatchScore,
    OptimizedDocuments,
    PublicEmail,
    ResponseRecord,
    UserProfile,
)
from agentcv.domain.value_objects.enums import ResponseClassification


class JobScraperPort(Protocol):
    source: str

    async def search(self, query: str, locations: list[str], limit: int = 50) -> list[JobOffer]:
        ...


class JobRepositoryPort(ABC):
    @abstractmethod
    async def upsert_offer(self, offer: JobOffer) -> JobOffer:
        ...

    @abstractmethod
    async def get_offer(self, offer_id: UUID) -> JobOffer | None:
        ...

    @abstractmethod
    async def list_offers(self, limit: int = 100, offset: int = 0) -> list[JobOffer]:
        ...

    @abstractmethod
    async def exists_hash(self, content_hash: str) -> bool:
        ...

    @abstractmethod
    async def count_offers(self) -> int:
        ...


class CompanyRepositoryPort(ABC):
    @abstractmethod
    async def upsert(self, company: Company) -> Company:
        ...

    @abstractmethod
    async def list_companies(self, limit: int = 100) -> list[Company]:
        ...

    @abstractmethod
    async def count(self) -> int:
        ...


class EmailRepositoryPort(ABC):
    @abstractmethod
    async def save(self, email: PublicEmail) -> PublicEmail:
        ...

    @abstractmethod
    async def list_emails(self, limit: int = 100) -> list[PublicEmail]:
        ...

    @abstractmethod
    async def find_by_company(self, company_id: UUID) -> list[PublicEmail]:
        ...

    @abstractmethod
    async def count(self) -> int:
        ...


class ApplicationRepositoryPort(ABC):
    @abstractmethod
    async def save(self, application: Application) -> Application:
        ...

    @abstractmethod
    async def list_applications(self, limit: int = 100) -> list[Application]:
        ...

    @abstractmethod
    async def list_pending(self, limit: int = 50) -> list[Application]:
        ...

    @abstractmethod
    async def count_by_status(self) -> dict[str, int]:
        ...

    @abstractmethod
    async def get(self, application_id: UUID) -> Application | None:
        ...


class EmailLogRepositoryPort(ABC):
    @abstractmethod
    async def save(self, log: EmailLog) -> EmailLog:
        ...

    @abstractmethod
    async def list_logs(self, limit: int = 100) -> list[EmailLog]:
        ...


class ResponseRepositoryPort(ABC):
    @abstractmethod
    async def save(self, response: ResponseRecord) -> ResponseRecord:
        ...

    @abstractmethod
    async def list_responses(self, limit: int = 100) -> list[ResponseRecord]:
        ...

    @abstractmethod
    async def count_by_classification(self) -> dict[str, int]:
        ...


class DedupPort(ABC):
    @abstractmethod
    async def is_duplicate(self, content_hash: str) -> bool:
        ...

    @abstractmethod
    async def remember(self, content_hash: str) -> None:
        ...


class QuotaPort(ABC):
    @abstractmethod
    async def can_apply(self, daily_limit: int) -> bool:
        ...

    @abstractmethod
    async def increment_apply(self) -> int:
        ...


class LLMPort(ABC):
    @abstractmethod
    async def analyze_job(self, offer: JobOffer) -> JobAnalysis:
        ...

    @abstractmethod
    async def optimize_cv(
        self, cv_text: str, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis
    ) -> str:
        ...

    @abstractmethod
    async def generate_cover_letter(
        self, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis
    ) -> str:
        ...

    @abstractmethod
    async def classify_response(self, subject: str, body: str) -> ResponseClassification:
        ...

    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        ...


class MatchingPort(ABC):
    @abstractmethod
    def score(self, profile: UserProfile, analysis: JobAnalysis) -> MatchScore:
        ...


class PDFPort(ABC):
    @abstractmethod
    def render_cv(self, markdown: str, output_path: str) -> str:
        ...

    @abstractmethod
    def render_cover_letter(self, markdown: str, output_path: str) -> str:
        ...


class EmailSenderPort(ABC):
    @abstractmethod
    async def send(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        attachments: list[str],
    ) -> dict[str, Any]:
        ...


class FormFillerPort(ABC):
    @abstractmethod
    async def submit(
        self,
        *,
        url: str,
        profile: UserProfile,
        cv_path: str,
        letter_path: str,
        dry_run: bool,
    ) -> dict[str, Any]:
        ...


class InboxMonitorPort(ABC):
    @abstractmethod
    async def fetch_unread(self, limit: int = 20) -> list[dict[str, Any]]:
        ...


class CompanyDiscoveryPort(ABC):
    @abstractmethod
    async def discover(
        self, sectors: list[str], countries: list[str], limit: int = 50
    ) -> list[Company]:
        ...


class EmailDiscoveryPort(ABC):
    @abstractmethod
    async def discover(self, company: Company) -> list[PublicEmail]:
        ...
