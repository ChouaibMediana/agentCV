from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from agentcv.adapters.persistence.models import (
    ApplicationModel,
    CompanyModel,
    DedupHashModel,
    EmailLogModel,
    JobOfferModel,
    PublicEmailModel,
    ResponseModel,
)
from agentcv.domain.entities.models import (
    Application,
    Company,
    EmailLog,
    JobOffer,
    PublicEmail,
    ResponseRecord,
)
from agentcv.domain.value_objects.enums import (
    ApplicationChannel,
    ApplicationStatus,
    ContractType,
    EmailType,
    JobSource,
    ResponseClassification,
)


def _offer_to_entity(row: JobOfferModel) -> JobOffer:
    return JobOffer(
        id=row.id,
        source=JobSource(row.source),
        external_id=row.external_id,
        title=row.title,
        company=row.company,
        url=row.url,
        location=row.location,
        description=row.description,
        contract_type=ContractType(row.contract_type),
        salary=row.salary,
        posted_at=row.posted_at,
        raw=row.raw or {},
        content_hash=row.content_hash,
    )


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_offer(self, offer: JobOffer) -> JobOffer:
        if not offer.content_hash:
            offer.compute_hash()
        stmt = (
            insert(JobOfferModel)
            .values(
                id=offer.id,
                source=offer.source.value,
                external_id=offer.external_id,
                title=offer.title,
                company=offer.company,
                url=offer.url,
                location=offer.location,
                description=offer.description,
                contract_type=offer.contract_type.value,
                salary=offer.salary,
                posted_at=offer.posted_at,
                raw=offer.raw,
                content_hash=offer.content_hash,
            )
            .on_conflict_do_update(
                constraint="uq_source_external",
                set_={
                    "title": offer.title,
                    "company": offer.company,
                    "url": offer.url,
                    "location": offer.location,
                    "description": offer.description,
                    "contract_type": offer.contract_type.value,
                    "salary": offer.salary,
                    "posted_at": offer.posted_at,
                    "raw": offer.raw,
                    "content_hash": offer.content_hash,
                },
            )
            .returning(JobOfferModel)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        row = result.scalar_one()
        return _offer_to_entity(row)

    async def get_offer(self, offer_id: UUID) -> JobOffer | None:
        row = await self.session.get(JobOfferModel, offer_id)
        return _offer_to_entity(row) if row else None

    async def list_offers(self, limit: int = 100, offset: int = 0) -> list[JobOffer]:
        result = await self.session.execute(
            select(JobOfferModel).order_by(JobOfferModel.created_at.desc()).limit(limit).offset(offset)
        )
        return [_offer_to_entity(r) for r in result.scalars().all()]

    async def exists_hash(self, content_hash: str) -> bool:
        result = await self.session.execute(
            select(DedupHashModel).where(DedupHashModel.content_hash == content_hash)
        )
        return result.scalar_one_or_none() is not None

    async def count_offers(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(JobOfferModel))
        return int(result.scalar_one())


class CompanyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(self, company: Company) -> Company:
        stmt = (
            insert(CompanyModel)
            .values(
                id=company.id,
                name=company.name,
                website=company.website,
                careers_url=company.careers_url,
                contact_url=company.contact_url,
                location=company.location,
                country=company.country,
                sector=company.sector,
                size=company.size,
                tech_stack=company.tech_stack,
                raw=company.raw,
            )
            .on_conflict_do_update(
                index_elements=[CompanyModel.name],
                set_={
                    "website": company.website,
                    "careers_url": company.careers_url,
                    "contact_url": company.contact_url,
                    "location": company.location,
                    "country": company.country,
                    "sector": company.sector,
                    "size": company.size,
                    "tech_stack": company.tech_stack,
                    "raw": company.raw,
                },
            )
            .returning(CompanyModel)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        row = result.scalar_one()
        return Company(
            id=row.id,
            name=row.name,
            website=row.website,
            careers_url=row.careers_url,
            contact_url=row.contact_url,
            location=row.location,
            country=row.country,
            sector=row.sector,
            size=row.size,
            tech_stack=row.tech_stack or [],
            raw=row.raw or {},
        )

    async def list_companies(self, limit: int = 100) -> list[Company]:
        result = await self.session.execute(select(CompanyModel).limit(limit))
        rows = result.scalars().all()
        return [
            Company(
                id=r.id,
                name=r.name,
                website=r.website,
                careers_url=r.careers_url,
                contact_url=r.contact_url,
                location=r.location,
                country=r.country,
                sector=r.sector,
                size=r.size,
                tech_stack=r.tech_stack or [],
                raw=r.raw or {},
            )
            for r in rows
        ]

    async def count(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(CompanyModel))
        return int(result.scalar_one())


class EmailRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, email: PublicEmail) -> PublicEmail:
        stmt = (
            insert(PublicEmailModel)
            .values(
                id=email.id,
                email=email.email,
                source_url=email.source_url,
                email_type=email.email_type.value,
                company_id=email.company_id,
                discovered_at=email.discovered_at,
            )
            .on_conflict_do_nothing(constraint="uq_email_source")
            .returning(PublicEmailModel)
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        row = result.scalar_one_or_none()
        if row is None:
            return email
        return PublicEmail(
            id=row.id,
            email=row.email,
            source_url=row.source_url,
            email_type=EmailType(row.email_type),
            company_id=row.company_id,
            discovered_at=row.discovered_at,
        )

    async def list_emails(self, limit: int = 100) -> list[PublicEmail]:
        result = await self.session.execute(select(PublicEmailModel).limit(limit))
        return [
            PublicEmail(
                id=r.id,
                email=r.email,
                source_url=r.source_url,
                email_type=EmailType(r.email_type),
                company_id=r.company_id,
                discovered_at=r.discovered_at,
            )
            for r in result.scalars().all()
        ]

    async def find_by_company(self, company_id: UUID) -> list[PublicEmail]:
        result = await self.session.execute(
            select(PublicEmailModel).where(PublicEmailModel.company_id == company_id)
        )
        return [
            PublicEmail(
                id=r.id,
                email=r.email,
                source_url=r.source_url,
                email_type=EmailType(r.email_type),
                company_id=r.company_id,
                discovered_at=r.discovered_at,
            )
            for r in result.scalars().all()
        ]

    async def count(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(PublicEmailModel))
        return int(result.scalar_one())


class ApplicationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, application: Application) -> Application:
        existing = await self.session.get(ApplicationModel, application.id)
        if existing is None:
            row = ApplicationModel(
                id=application.id,
                offer_id=application.offer_id,
                company_name=application.company_name,
                job_title=application.job_title,
                status=application.status.value,
                channel=application.channel.value,
                global_score=application.global_score,
                skills_score=application.skills_score,
                experience_score=application.experience_score,
                technologies_score=application.technologies_score,
                cv_path=application.cv_path,
                letter_path=application.letter_path,
                recipient_email=application.recipient_email,
                error_message=application.error_message,
                sent_at=application.sent_at,
            )
            self.session.add(row)
        else:
            existing.status = application.status.value
            existing.channel = application.channel.value
            existing.global_score = application.global_score
            existing.skills_score = application.skills_score
            existing.experience_score = application.experience_score
            existing.technologies_score = application.technologies_score
            existing.cv_path = application.cv_path
            existing.letter_path = application.letter_path
            existing.recipient_email = application.recipient_email
            existing.error_message = application.error_message
            existing.sent_at = application.sent_at
        await self.session.commit()
        return application

    async def get(self, application_id: UUID) -> Application | None:
        row = await self.session.get(ApplicationModel, application_id)
        if not row:
            return None
        return self._to_entity(row)

    async def list_applications(self, limit: int = 100) -> list[Application]:
        result = await self.session.execute(
            select(ApplicationModel).order_by(ApplicationModel.created_at.desc()).limit(limit)
        )
        return [self._to_entity(r) for r in result.scalars().all()]

    async def list_pending(self, limit: int = 50) -> list[Application]:
        result = await self.session.execute(
            select(ApplicationModel)
            .where(
                ApplicationModel.status.in_(
                    [
                        ApplicationStatus.PENDING.value,
                        ApplicationStatus.DOCUMENTS_READY.value,
                        ApplicationStatus.MATCHED.value,
                    ]
                )
            )
            .limit(limit)
        )
        return [self._to_entity(r) for r in result.scalars().all()]

    async def count_by_status(self) -> dict[str, int]:
        result = await self.session.execute(
            select(ApplicationModel.status, func.count()).group_by(ApplicationModel.status)
        )
        return {status: count for status, count in result.all()}

    @staticmethod
    def _to_entity(row: ApplicationModel) -> Application:
        return Application(
            id=row.id,
            offer_id=row.offer_id,
            company_name=row.company_name,
            job_title=row.job_title,
            status=ApplicationStatus(row.status),
            channel=ApplicationChannel(row.channel),
            global_score=row.global_score,
            skills_score=row.skills_score,
            experience_score=row.experience_score,
            technologies_score=row.technologies_score,
            cv_path=row.cv_path,
            letter_path=row.letter_path,
            recipient_email=row.recipient_email,
            error_message=row.error_message,
            created_at=row.created_at,
            sent_at=row.sent_at,
        )


class EmailLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, log: EmailLog) -> EmailLog:
        row = EmailLogModel(
            id=log.id,
            application_id=log.application_id,
            recipient=log.recipient,
            subject=log.subject,
            status=log.status,
            error_message=log.error_message,
            sent_at=log.sent_at,
            response_snippet=log.response_snippet,
        )
        self.session.add(row)
        await self.session.commit()
        return log

    async def list_logs(self, limit: int = 100) -> list[EmailLog]:
        result = await self.session.execute(
            select(EmailLogModel).order_by(EmailLogModel.sent_at.desc()).limit(limit)
        )
        return [
            EmailLog(
                id=r.id,
                application_id=r.application_id,
                recipient=r.recipient,
                subject=r.subject,
                status=r.status,
                error_message=r.error_message,
                sent_at=r.sent_at,
                response_snippet=r.response_snippet,
            )
            for r in result.scalars().all()
        ]


class ResponseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, response: ResponseRecord) -> ResponseRecord:
        row = ResponseModel(
            id=response.id,
            application_id=response.application_id,
            from_address=response.from_address,
            subject=response.subject,
            body_preview=response.body_preview,
            classification=response.classification.value,
            received_at=response.received_at,
            notified=response.notified,
        )
        self.session.add(row)
        await self.session.commit()
        return response

    async def list_responses(self, limit: int = 100) -> list[ResponseRecord]:
        result = await self.session.execute(
            select(ResponseModel).order_by(ResponseModel.received_at.desc()).limit(limit)
        )
        return [
            ResponseRecord(
                id=r.id,
                application_id=r.application_id,
                from_address=r.from_address,
                subject=r.subject,
                body_preview=r.body_preview,
                classification=ResponseClassification(r.classification),
                received_at=r.received_at,
                notified=r.notified,
            )
            for r in result.scalars().all()
        ]

    async def count_by_classification(self) -> dict[str, int]:
        result = await self.session.execute(
            select(ResponseModel.classification, func.count()).group_by(ResponseModel.classification)
        )
        return {cls: count for cls, count in result.all()}


class DedupRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def is_duplicate(self, content_hash: str) -> bool:
        result = await self.session.execute(
            select(DedupHashModel).where(DedupHashModel.content_hash == content_hash)
        )
        return result.scalar_one_or_none() is not None

    async def remember(self, content_hash: str) -> None:
        stmt = insert(DedupHashModel).values(content_hash=content_hash).on_conflict_do_nothing()
        await self.session.execute(stmt)
        await self.session.commit()
