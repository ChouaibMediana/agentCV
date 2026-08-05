from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from agentcv.domain.value_objects.enums import (
    ApplicationChannel,
    ApplicationStatus,
    ContractType,
    EmailType,
    JobSource,
    ResponseClassification,
)


class JobOffer(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    source: JobSource
    external_id: str
    title: str
    company: str
    url: str
    location: str | None = None
    description: str = ""
    contract_type: ContractType = ContractType.UNKNOWN
    salary: str | None = None
    posted_at: datetime | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
    content_hash: str = ""

    def compute_hash(self) -> str:
        payload = f"{self.title}|{self.company}|{self.url}|{self.description[:2000]}"
        self.content_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.content_hash


class JobAnalysis(BaseModel):
    skills: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    years_experience: float | None = None
    degree: str | None = None
    languages: list[str] = Field(default_factory=list)
    ats_keywords: list[str] = Field(default_factory=list)
    level: str | None = None
    location: str | None = None
    contract_type: str | None = None
    summary: str | None = None

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):  # type: ignore[override]
        if isinstance(obj, dict):
            obj = dict(obj)
            loc = obj.get("location")
            if isinstance(loc, list):
                obj["location"] = ", ".join(str(x) for x in loc if x)
            years = obj.get("years_experience")
            if isinstance(years, str):
                import re

                m = re.search(r"[\d.]+", years)
                obj["years_experience"] = float(m.group(0)) if m else None
            for key in ("skills", "technologies", "languages", "ats_keywords"):
                val = obj.get(key)
                if isinstance(val, str):
                    obj[key] = [v.strip() for v in val.split(",") if v.strip()]
        return super().model_validate(obj, *args, **kwargs)


class MatchScore(BaseModel):
    global_score: float
    skills_score: float
    experience_score: float
    technologies_score: float
    details: dict[str, Any] = Field(default_factory=dict)

    @property
    def passes(self) -> bool:
        return self.global_score >= 0.80


class Company(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    website: str | None = None
    careers_url: str | None = None
    contact_url: str | None = None
    location: str | None = None
    country: str | None = None
    sector: str | None = None
    size: str | None = None
    tech_stack: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class PublicEmail(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    email: str
    source_url: str
    email_type: EmailType = EmailType.OTHER
    company_id: UUID | None = None
    discovered_at: datetime = Field(default_factory=datetime.utcnow)


class UserProfile(BaseModel):
    full_name: str
    email: str
    phone: str | None = None
    location: str | None = None
    title: str | None = None
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    years_experience: float = 0.0
    languages: list[str] = Field(default_factory=list)
    education: list[dict[str, Any]] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    preferences: dict[str, Any] = Field(default_factory=dict)


class Application(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    offer_id: UUID
    company_name: str
    job_title: str
    status: ApplicationStatus = ApplicationStatus.PENDING
    channel: ApplicationChannel = ApplicationChannel.DRY_RUN
    global_score: float = 0.0
    skills_score: float = 0.0
    experience_score: float = 0.0
    technologies_score: float = 0.0
    cv_path: str | None = None
    letter_path: str | None = None
    recipient_email: str | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    sent_at: datetime | None = None


class EmailLog(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    application_id: UUID | None = None
    recipient: str
    subject: str
    status: str
    error_message: str | None = None
    sent_at: datetime = Field(default_factory=datetime.utcnow)
    response_snippet: str | None = None


class ResponseRecord(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    application_id: UUID | None = None
    from_address: str
    subject: str
    body_preview: str
    classification: ResponseClassification = ResponseClassification.UNKNOWN
    received_at: datetime = Field(default_factory=datetime.utcnow)
    notified: bool = False


class OptimizedDocuments(BaseModel):
    cv_markdown: str
    cover_letter_markdown: str
    cv_pdf_path: str | None = None
    letter_pdf_path: str | None = None
