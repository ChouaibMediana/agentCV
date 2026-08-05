from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agentcv.adapters.browser import PlaywrightFormFiller
from agentcv.adapters.email import SMTPEmailAgent
from agentcv.adapters.llm import OpenAILLMAdapter
from agentcv.adapters.pdf import WeasyPrintPDFGenerator
from agentcv.adapters.persistence.sent_tracker import is_already_sent, mark_email_sent, normalize_email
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

        # Ne jamais renvoyer à un email déjà contacté
        if recipient_email and is_already_sent(recipient_email):
            application = Application(
                id=uuid4(),
                offer_id=offer.id,
                company_name=offer.company,
                job_title=offer.title,
                recipient_email=normalize_email(recipient_email),
                status=ApplicationStatus.SKIPPED_LOW_SCORE,
            )
            logger.info("offer_skipped_already_sent", email=recipient_email, title=offer.title)
            return {
                "application": application,
                "analysis": None,
                "score": None,
                "documents": None,
                "send_result": {"status": "skipped_already_sent", "recipient": recipient_email},
            }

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
            recipient_email=normalize_email(recipient_email) if recipient_email else None,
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
        # CV original inchangé — seule la lettre est adaptée à l'offre
        letter_md = await self.llm.generate_cover_letter(profile, offer, analysis)

        out_dir = Path(self.settings.output_dir) / str(application.id)
        out_dir.mkdir(parents=True, exist_ok=True)

        base_cv_rel = (profile.preferences or {}).get(
            "base_cv_pdf", "data/profile/CV_Abdelkarim_Mediana.pdf"
        )
        base_cv = Path(base_cv_rel)
        cv_pdf = str(out_dir / "CV.pdf")
        if base_cv.exists():
            Path(cv_pdf).write_bytes(base_cv.read_bytes())
        else:
            # Pas d'adaptation : rendre le cv.md tel quel
            self.pdf.render_cv(cv_text, cv_pdf)

        letter_pdf = self.pdf.render_cover_letter(letter_md, str(out_dir / "CoverLetter.pdf"))
        (out_dir / "CoverLetter.md").write_text(letter_md, encoding="utf-8")
        documents = OptimizedDocuments(
            cv_markdown=cv_text,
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
            subject = (
                f"Candidature {offer.title} — {profile.full_name} "
                f"(iOS / Mobile — France freelance ou sur site)"
            )
            linkedin = (profile.preferences or {}).get("links", {}).get("linkedin", "")
            body = (
                f"Bonjour,\n\n"
                f"Veuillez trouver ci-joint mon CV et ma lettre de motivation "
                f"pour le poste de {offer.title} au sein de {offer.company} "
                f"({offer.location or 'France'}).\n\n"
                f"Disponible en freelance / mission ou sur site.\n\n"
                f"Cordialement,\n{profile.full_name}\n{profile.email}\n{linkedin}"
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
            if recipient_email:
                mark_email_sent(recipient_email, company=offer.company, note="dry_run")
        elif status_val in {"sent", "submitted"}:
            application.status = ApplicationStatus.SENT
            application.sent_at = datetime.utcnow()
            if recipient_email:
                mark_email_sent(recipient_email, company=offer.company, note="sent")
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
