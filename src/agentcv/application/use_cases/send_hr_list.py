from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agentcv.adapters.discovery.hr_seed import load_hr_emails
from agentcv.adapters.email import SMTPEmailAgent
from agentcv.adapters.pdf import WeasyPrintPDFGenerator
from agentcv.adapters.persistence.database import get_session_factory, init_db
from agentcv.adapters.persistence.redis_store import RedisQuotaStore
from agentcv.adapters.persistence.repositories import ApplicationRepository
from agentcv.adapters.persistence.sent_tracker import get_already_sent_set, mark_email_sent
from agentcv.application.profile_loader import load_cv_text, load_profile
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import Application, JobOffer
from agentcv.domain.value_objects.enums import (
    ApplicationChannel,
    ApplicationStatus,
    ContractType,
    JobSource,
)

logger = get_logger(__name__)
OFFSET_FILE = Path("data/output/hr_blast_offset.txt")


def _resolve_base_cv(profile) -> Path:
    """Prefer profile preferences, then official name, then CV_Chouaib (7).pdf."""
    prefs = profile.preferences or {}
    candidates = [
        Path(str(prefs.get("base_cv_pdf") or "")),
        Path("data/profile/CV_Chouaib_Mediana.pdf"),
        Path("data/profile/CV_Chouaib (7).pdf"),
        Path("data/profile/cv_chouaib.pdf"),
    ]
    for path in candidates:
        if path.as_posix() and path.exists():
            return path
    return candidates[1]


def _letter_for(company: str, profile) -> str:
    return (
        f"# Lettre de motivation — PFE Data Science / Data Engineering / Data Analyst\n\n"
        f"**Destinataire :** {company}\n\n"
        f"Madame, Monsieur,\n\n"
        f"Actuellement en Master Data Science & Intelligence Artificielle, je souhaite "
        f"réaliser mon **PFE de 6 mois (2027)** au sein de **{company}**, sur des sujets "
        f"Data Science, Data Engineering, Big Data ou Data Analyst.\n\n"
        f"Mon parcours combine analyse de données, ML, computer vision, Big Data "
        f"(Hadoop, Spark, Airflow) et orchestration de pipelines "
        f"(Python, scikit-learn, FastAPI, n8n).\n\n"
        f"Je serais ravi(e) d’échanger sur une opportunité de stage/PFE.\n\n"
        f"Cordialement,\n\n"
        f"**{profile.full_name}**\n"
        f"{profile.email} | {profile.phone or ''}\n"
        f"GitHub: https://github.com/ChouaibMediana\n"
        f"LinkedIn: https://www.linkedin.com/in/chouaib-mediana-863139311/\n"
    )


def _read_offset() -> int:
    try:
        if OFFSET_FILE.exists():
            return max(0, int(OFFSET_FILE.read_text(encoding="utf-8").strip() or "0"))
    except Exception:  # noqa: BLE001
        pass
    return 0


def _write_offset(value: int) -> None:
    OFFSET_FILE.parent.mkdir(parents=True, exist_ok=True)
    OFFSET_FILE.write_text(str(value), encoding="utf-8")


class SendToHRListUseCase:
    """Loop HR emails until target_sent successful NEW sends (never resend)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.pdf = WeasyPrintPDFGenerator()
        self.email_agent = SMTPEmailAgent(self.settings)

    async def execute(
        self,
        *,
        target_sent: int = 20,
        start: int | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        if limit is not None and target_sent == 20:
            target_sent = limit

        profile = load_profile(self.settings)
        load_cv_text(self.settings)
        hr_list = load_hr_emails()
        idx = _read_offset() if start is None else max(0, start)
        if idx >= len(hr_list):
            idx = 0

        # Load already-sent addresses (file + DB)
        already_sent: set[str] = set()
        try:
            await init_db(self.settings)
            factory = get_session_factory(self.settings)
            async with factory() as session:
                already_sent = await get_already_sent_set(session)
        except Exception:  # noqa: BLE001
            already_sent = await get_already_sent_set(None)

        offer = JobOffer(
            source=JobSource.GREENHOUSE,
            external_id="pfe-ds-ml-de-2027",
            title="PFE Data Scientist / ML / Data Engineering (6 mois — 2027)",
            company="Entreprise IT/Tech/AI",
            url="https://github.com/ChouaibMediana",
            location="Maroc / France / Remote",
            description=(
                "Stage PFE 6 mois Data Science, Machine Learning ou Data Engineering "
                "(ETL, Spark, Hadoop, Airflow, pipelines)"
            ),
            contract_type=ContractType.INTERNSHIP,
        )

        out_dir = Path(self.settings.output_dir) / f"hr-blast-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
        out_dir.mkdir(parents=True, exist_ok=True)

        base_cv = _resolve_base_cv(profile)
        if base_cv.exists():
            cv_pdf = str(out_dir / "CV.pdf")
            Path(cv_pdf).write_bytes(base_cv.read_bytes())
            logger.info("hr_blast_using_base_cv", path=str(base_cv))
        else:
            cv_pdf = self.pdf.render_cv(load_cv_text(self.settings), str(out_dir / "CV.pdf"))
            logger.warning("hr_blast_base_cv_missing_fallback_render")

        try:
            quota = await RedisQuotaStore.create(self.settings)
        except Exception:  # noqa: BLE001
            quota = None

        results: list[dict[str, Any]] = []
        sent_count = 0
        skipped_already = 0
        attempts = 0
        cursor = idx
        scanned = 0

        logger.info(
            "hr_blast_loop_start",
            target_sent=target_sent,
            start=cursor,
            already_sent=len(already_sent),
            total_list=len(hr_list),
        )

        # Scan at most one full pass over the list
        while sent_count < target_sent and scanned < len(hr_list):
            if quota is not None and not await quota.can_apply(self.settings.daily_apply_quota):
                results.append({"status": "quota_exceeded", "sent_so_far": sent_count})
                break

            if cursor >= len(hr_list):
                cursor = 0

            item = hr_list[cursor]
            cursor += 1
            scanned += 1
            email = item["email"].strip().lower()

            if email in already_sent:
                skipped_already += 1
                _write_offset(cursor)
                results.append({"email": email, "status": "skipped_already_sent"})
                continue

            attempts += 1
            company = item.get("company") or "votre entreprise"
            letter_md = _letter_for(company, profile)
            safe = email.replace("@", "_at_").replace(".", "_")
            letter_pdf = self.pdf.render_cover_letter(
                letter_md, str(out_dir / f"CoverLetter_{safe}.pdf")
            )

            subject = (
                f"Candidature PFE Data Science / Data Engineering / Data Analyst "
                f"(6 mois — 2027) — {profile.full_name}"
            )
            body = (
                f"Bonjour,\n\n"
                f"Je me permets de vous contacter concernant une opportunité de PFE "
                f"(6 mois, 2027) en Data Science, Data Engineering, Big Data ou Data Analyst "
                f"au sein de {company}.\n\n"
                f"Étudiant en Master Data Science & IA, je joins mon CV et ma lettre de motivation.\n\n"
                f"Cordialement,\n{profile.full_name}\n{profile.email}\n{profile.phone or ''}\n"
                f"GitHub: https://github.com/ChouaibMediana\n"
                f"LinkedIn: https://www.linkedin.com/in/chouaib-mediana-863139311/\n"
            )
            try:
                send_result = await self.email_agent.send(
                    to=email,
                    subject=subject,
                    body=body,
                    attachments=[cv_pdf, letter_pdf],
                )
                status = send_result.get("status")
                if status == "sent":
                    sent_count += 1
                    already_sent.add(email)
                    mark_email_sent(email)
                    if quota is not None:
                        await quota.increment_apply()
                elif status == "dry_run":
                    # Count toward run target but do NOT mark as permanently sent
                    sent_count += 1
                    if quota is not None:
                        await quota.increment_apply()

                app = Application(
                    id=uuid4(),
                    offer_id=offer.id,
                    company_name=company,
                    job_title=offer.title,
                    status=(
                        ApplicationStatus.SENT
                        if status == "sent"
                        else ApplicationStatus.DRY_RUN_LOGGED
                        if status == "dry_run"
                        else ApplicationStatus.FAILED
                    ),
                    channel=(
                        ApplicationChannel.EMAIL
                        if status == "sent"
                        else ApplicationChannel.DRY_RUN
                    ),
                    global_score=1.0,
                    skills_score=1.0,
                    experience_score=1.0,
                    technologies_score=1.0,
                    cv_path=cv_pdf,
                    letter_path=letter_pdf,
                    recipient_email=email,
                    sent_at=datetime.utcnow() if status == "sent" else None,
                )
                try:
                    await init_db(self.settings)
                    factory = get_session_factory(self.settings)
                    async with factory() as session:
                        await ApplicationRepository(session).save(app)
                except Exception as db_exc:  # noqa: BLE001
                    logger.warning("hr_app_persist_failed", error=str(db_exc))

                results.append(
                    {
                        "email": email,
                        "company": company,
                        "status": status,
                        "application_id": str(app.id),
                        "progress": f"{sent_count}/{target_sent}",
                    }
                )
                logger.info(
                    "hr_email_processed",
                    email=email,
                    status=status,
                    progress=f"{sent_count}/{target_sent}",
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("hr_email_failed", email=email, error=str(exc))
                results.append({"email": email, "status": "failed", "error": str(exc)})

            _write_offset(cursor)

        return {
            "total_hr_emails": len(hr_list),
            "already_sent_known": len(already_sent),
            "skipped_already_sent": skipped_already,
            "start_index": idx,
            "next_index": cursor,
            "attempts": attempts,
            "target_sent": target_sent,
            "sent": sent_count,
            "loop_completed": sent_count >= target_sent,
            "results": results,
            "cv_pdf": cv_pdf,
            "dry_run": self.settings.dry_run,
            "auto_apply": self.settings.auto_apply_enabled,
            "note": "Never resends to emails already marked as sent",
        }
