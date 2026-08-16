from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agentcv.adapters.browser import PlaywrightFormFiller
from agentcv.adapters.email import SMTPEmailAgent
from agentcv.adapters.llm import OpenAILLMAdapter
from agentcv.adapters.pdf import WeasyPrintPDFGenerator
from agentcv.application.profile_loader import load_cv_text, load_profile
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import Application, JobOffer, OptimizedDocuments
from agentcv.domain.services.matching import MatchingService
from agentcv.domain.value_objects.enums import ApplicationChannel, ApplicationStatus

logger = get_logger(__name__)


class ProcessOfferUseCase:
    def __init__(
        self,
        settings: Settings | None = None,
        llm: OpenAILLMAdapter | None = None,
        matcher: MatchingService | None = None,
        pdf: WeasyPrintPDFGenerator | None = None,
        email_agent: SMTPEmailAgent | None = None,
        form_filler: PlaywrightFormFiller | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm = llm or OpenAILLMAdapter(self.settings)
        self.matcher = matcher or MatchingService()
        self.pdf = pdf or WeasyPrintPDFGenerator()
        self.email_agent = email_agent or SMTPEmailAgent(self.settings)
        self.form_filler = form_filler or PlaywrightFormFiller()

    async def execute(
        self,
        offer: JobOffer,
        *,
        recipient_email: str | None = None,
        prefer_form: bool = False,
    ) -> dict[str, Any]:
        profile = load_profile(self.settings)
        cv_text = load_cv_text(self.settings)
        analysis = await self.llm.analyze_job(offer)
        score = self.matcher.score(profile, analysis)

        application = Application(
            id=uuid4(),
            offer_id=offer.id,
            company_name=offer.company,
            job_title=offer.title,
            global_score=score.global_score,
            skills_score=score.skills_score,
            experience_score=score.experience_score,
            technologies_score=score.technologies_score,
            recipient_email=recipient_email,
        )

        if score.global_score < self.settings.match_threshold:
            application.status = ApplicationStatus.SKIPPED_LOW_SCORE
            logger.info(
                "offer_skipped_low_score",
                title=offer.title,
                score=score.global_score,
                threshold=self.settings.match_threshold,
            )
            return {
                "application": application,
                "analysis": analysis,
                "score": score,
                "documents": None,
                "send_result": None,
            }

        application.status = ApplicationStatus.MATCHED
        cv_md = await self.llm.optimize_cv(cv_text, profile, offer, analysis)
        letter_md = await self.llm.generate_cover_letter(profile, offer, analysis)

        out_dir = Path(self.settings.output_dir) / str(application.id)
        out_dir.mkdir(parents=True, exist_ok=True)

        # Prefer official PDF from profile (CV_Chouaib) when available
        base_cv_raw = (profile.preferences or {}).get("base_cv_pdf")
        base_cv = Path(str(base_cv_raw)) if base_cv_raw else None
        if base_cv and base_cv.exists():
            cv_pdf = str(out_dir / "CV.pdf")
            Path(cv_pdf).write_bytes(base_cv.read_bytes())
            logger.info("process_offer_using_base_cv", path=str(base_cv))
        else:
            cv_pdf = self.pdf.render_cv(cv_md, str(out_dir / "CV.pdf"))

        letter_pdf = self.pdf.render_cover_letter(letter_md, str(out_dir / "CoverLetter.pdf"))
        documents = OptimizedDocuments(
            cv_markdown=cv_md,
            cover_letter_markdown=letter_md,
            cv_pdf_path=cv_pdf,
            letter_pdf_path=letter_pdf,
        )
        application.cv_path = cv_pdf
        application.letter_path = letter_pdf
        application.status = ApplicationStatus.DOCUMENTS_READY

        send_result = None
        dry = self.settings.dry_run or not self.settings.auto_apply_enabled

        if prefer_form or not recipient_email:
            application.channel = ApplicationChannel.DRY_RUN if dry else ApplicationChannel.FORM
            send_result = await self.form_filler.submit(
                url=offer.url,
                profile=profile,
                cv_path=cv_pdf,
                letter_path=letter_pdf,
                dry_run=dry,
            )
        else:
            application.channel = ApplicationChannel.DRY_RUN if dry else ApplicationChannel.EMAIL
            subject = f"Candidature — {offer.title} — {profile.full_name}"
            body = (
                f"Bonjour,\n\nVeuillez trouver ci-joint mon CV et ma lettre de motivation "
                f"pour le poste de {offer.title} au sein de {offer.company}.\n\n"
                f"Cordialement,\n{profile.full_name}\n{profile.email}"
            )
            send_result = await self.email_agent.send(
                to=recipient_email,
                subject=subject,
                body=body,
                attachments=[cv_pdf, letter_pdf],
            )

        status_val = send_result.get("status") if isinstance(send_result, dict) else None
        if status_val == "dry_run":
            application.status = ApplicationStatus.DRY_RUN_LOGGED
        elif status_val in {"sent", "submitted"}:
            application.status = ApplicationStatus.SENT
            application.sent_at = datetime.utcnow()
        elif status_val in {"failed"}:
            application.status = ApplicationStatus.FAILED
            application.error_message = str(send_result)

        return {
            "application": application,
            "analysis": analysis,
            "score": score,
            "documents": documents,
            "send_result": send_result,
        }
