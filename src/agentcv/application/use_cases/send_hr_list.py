from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agentcv.adapters.discovery.hr_seed import load_hr_emails
from agentcv.adapters.email import SMTPEmailAgent
from agentcv.adapters.llm import OpenAILLMAdapter
from agentcv.adapters.pdf import WeasyPrintPDFGenerator
from agentcv.adapters.persistence.database import get_session_factory, init_db
from agentcv.adapters.persistence.redis_store import RedisQuotaStore
from agentcv.adapters.persistence.repositories import ApplicationRepository
from agentcv.adapters.persistence.sent_tracker import (
    filter_unsent,
    get_already_sent_set,
    is_already_sent,
    mark_email_sent,
    normalize_email,
)
from agentcv.application.profile_loader import load_cv_text, load_profile
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import Application, JobAnalysis, JobOffer, UserProfile
from agentcv.domain.value_objects.enums import (
    ApplicationChannel,
    ApplicationStatus,
    ContractType,
    JobSource,
)

logger = get_logger(__name__)
OFFSET_FILE = Path("data/output/hr_blast_offset.txt")

BANKING_HINTS = (
    "bank",
    "banque",
    "fintech",
    "finance",
    "paiement",
    "payment",
    "wallet",
    "assurance",
    "insurance",
    "sg",
    "société générale",
    "bnp",
    "hps",
    "axa",
    "lcl",
    "caisse",
    "credit",
    "crédit",
)


def _is_banking(company: str, sector: str) -> bool:
    blob = f"{company} {sector}".lower()
    return any(h in blob for h in BANKING_HINTS)


def _build_offer_for_company(company: str, sector: str, linkedin: str) -> JobOffer:
    banking = _is_banking(company, sector)
    title = (
        "Lead Mobile iOS — Banking / Fintech"
        if banking
        else "Développeur / Lead Mobile iOS"
    )
    description = (
        f"Opportunité {title} chez {company} (France — freelance, mission ou CDI sur site). "
        f"Secteur: {sector}. "
        "Stack recherchée: Swift, SwiftUI, Objective-C, MVVM, Clean Swift, App Store, "
        "REST, Firebase, Scrum. "
        + (
            "Contexte banque/fintech: apps mobile banking, wallet, paiement, conformité. "
            "Expérience Société Générale, HPS, wallets ZPay/PayVago, Attijari Entreprise valorisée."
            if banking
            else "Contexte mobile iOS senior, publication store, architectures clean."
        )
    )
    return JobOffer(
        source=JobSource.GREENHOUSE,
        external_id=f"hr-{company.lower().replace(' ', '-')[:40]}",
        title=title,
        company=company,
        url=linkedin,
        location="France (freelance / sur site)",
        description=description,
        contract_type=ContractType.FREELANCE if "freelance" in sector.lower() else ContractType.FULL_TIME,
    )


def _adapted_letter_markdown(
    profile: UserProfile,
    company: str,
    sector: str,
    offer: JobOffer,
    analysis: JobAnalysis | None = None,
) -> str:
    """Lettre adaptée à l'entreprise / secteur (sans inventer d'expérience)."""
    linkedin = (profile.preferences or {}).get("links", {}).get(
        "linkedin", "https://ma.linkedin.com/in/abdelkarim-mediana-4707a8120"
    )
    banking = _is_banking(company, sector)
    skills = ", ".join((analysis.skills[:6] if analysis and analysis.skills else profile.skills[:6]))
    tech = ", ".join(
        (analysis.technologies[:6] if analysis and analysis.technologies else profile.technologies[:8])
    )

    if banking:
        body = (
            f"Madame, Monsieur,\n\n"
            f"Développeur Senior Lead Mobile iOS avec plus de {profile.years_experience} ans "
            f"d'expérience en **banque et fintech**, je candidate pour renforcer les équipes "
            f"mobiles de **{company}**.\n\n"
            f"J'ai livré et maintenu des applications **mobile banking / wallet** "
            f"(Société Générale — SGMA & MySoge, HPS — ZPay / PayVago / GamSwitch, "
            f"Attijari Entreprise, Bank Assafa, Smart Flouss, NAPS), avec publication App Store, "
            f"architectures MVVM / Clean Swift, REST/SOAP, Firebase et méthodes Agile/Scrum.\n\n"
            f"Je peux intervenir en **freelance / mission ou sur site en France**, "
            f"avec une montée en compétence rapide sur vos parcours métier {sector}.\n\n"
            f"Compétences en lien avec votre besoin : {skills}.\n"
            f"Technologies : {tech or 'Swift, SwiftUI, Xcode, MVVM'}.\n\n"
            f"Vous trouverez ci-joint mon CV et cette lettre de motivation adaptés à {company}.\n\n"
            f"Je reste disponible pour un échange.\n\n"
            f"Cordialement,\n\n"
            f"**{profile.full_name}**\n"
            f"{profile.title or 'Développeur Senior Lead Mobile iOS'}\n"
            f"{profile.email} | {profile.phone or ''}\n"
            f"LinkedIn: {linkedin}\n"
        )
    else:
        body = (
            f"Madame, Monsieur,\n\n"
            f"Développeur Senior Lead Mobile iOS ({profile.years_experience} ans d'expérience), "
            f"je souhaite rejoindre **{company}** pour le poste de **{offer.title}** "
            f"({offer.location or 'France'}).\n\n"
            f"Mon parcours combine Swift / SwiftUI / Objective-C, architectures MVVM & Clean Swift, "
            f"publication App Store et livraison d'apps critiques (banque, wallet, paiement).\n\n"
            f"Disponible en **freelance, mission ou CDI sur site** en France.\n\n"
            f"Compétences : {skills}.\n"
            f"Technologies : {tech or 'Swift, Xcode, iOS'}.\n\n"
            f"CV et lettre adaptés à votre contexte {sector} en pièces jointes.\n\n"
            f"Cordialement,\n\n"
            f"**{profile.full_name}**\n"
            f"{profile.email} | {profile.phone or ''}\n"
            f"LinkedIn: {linkedin}\n"
        )

    return (
        f"# Lettre de motivation — {offer.title}\n\n"
        f"**Destinataire :** {company} ({sector})\n\n"
        f"{body}"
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
        self.llm = OpenAILLMAdapter(self.settings)

    async def _make_adapted_letter(
        self,
        *,
        profile: UserProfile,
        company: str,
        sector: str,
        linkedin: str,
        base_cv_pdf: str,
        out_dir: Path,
        safe: str,
    ) -> tuple[str, str, str, JobOffer]:
        """CV original inchangé + lettre de motivation adaptée à l'entreprise."""
        offer = _build_offer_for_company(company, sector, linkedin)
        analysis = await self.llm.analyze_job(offer)

        try:
            letter_md = await self.llm.generate_cover_letter(profile, offer, analysis)
            if company.lower() not in letter_md.lower():
                letter_md = _adapted_letter_markdown(profile, company, sector, offer, analysis)
        except Exception:  # noqa: BLE001
            letter_md = _adapted_letter_markdown(profile, company, sector, offer, analysis)

        # CV = fichier original (jamais modifié / régénéré)
        cv_pdf = str(out_dir / f"CV_{safe}.pdf")
        Path(cv_pdf).write_bytes(Path(base_cv_pdf).read_bytes())

        letter_pdf = self.pdf.render_cover_letter(
            letter_md, str(out_dir / f"CoverLetter_{safe}.pdf")
        )
        (out_dir / f"CoverLetter_{safe}.md").write_text(letter_md, encoding="utf-8")
        return cv_pdf, letter_pdf, letter_md, offer

    async def execute(
        self,
        *,
        target_sent: int = 20,
        start: int | None = None,
        limit: int | None = None,
        notify_owner: bool = False,
        notify_callback=None,
    ) -> dict[str, Any]:
        if limit is not None and target_sent == 20:
            target_sent = limit

        profile = load_profile(self.settings)
        hr_list_all = load_hr_emails()
        idx = _read_offset() if start is None else max(0, start)

        already_sent: set[str] = set()
        try:
            await init_db(self.settings)
            factory = get_session_factory(self.settings)
            async with factory() as session:
                already_sent = await get_already_sent_set(session)
        except Exception:  # noqa: BLE001
            already_sent = await get_already_sent_set(None)

        # Ne garder que les emails JAMAIS envoyés
        hr_list = filter_unsent(hr_list_all, already_sent)
        if not hr_list:
            logger.info("hr_blast_no_unsent_emails", already_sent=len(already_sent))
            return {
                "total_hr_emails": len(hr_list_all),
                "already_sent_known": len(already_sent),
                "skipped_already_sent": len(hr_list_all),
                "unsent_available": 0,
                "sent": 0,
                "target_sent": target_sent,
                "loop_completed": False,
                "results": [],
                "note": "Tous les emails de la liste ont déjà été envoyés — aucun renvoi",
            }

        if idx >= len(hr_list):
            idx = 0

        links = (profile.preferences or {}).get("links", {})
        linkedin = links.get(
            "linkedin", "https://ma.linkedin.com/in/abdelkarim-mediana-4707a8120"
        )

        out_dir = Path(self.settings.output_dir) / f"hr-blast-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
        out_dir.mkdir(parents=True, exist_ok=True)

        base_cv_rel = (profile.preferences or {}).get(
            "base_cv_pdf", "data/profile/CV_Abdelkarim_Mediana.pdf"
        )
        base_cv = Path(base_cv_rel)
        if not base_cv.exists():
            # Fallback unique: rendre cv.md une seule fois (pas d'adaptation par offre)
            base_cv = out_dir / "CV_original.pdf"
            self.pdf.render_cv(load_cv_text(self.settings), str(base_cv))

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
        last_cv_pdf = ""
        last_letter_pdf = ""

        logger.info(
            "hr_blast_loop_start",
            target_sent=target_sent,
            start=cursor,
            already_sent=len(already_sent),
            total_list=len(hr_list),
            adapted_letters=True,
            cv_unchanged=True,
        )

        while sent_count < target_sent and scanned < len(hr_list):
            if quota is not None and not await quota.can_apply(self.settings.daily_apply_quota):
                results.append({"status": "quota_exceeded", "sent_so_far": sent_count})
                break

            if cursor >= len(hr_list):
                cursor = 0

            item = hr_list[cursor]
            cursor += 1
            scanned += 1
            email = normalize_email(item.get("email"))

            # Double check live (fichier) — jamais renvoyer
            if not email or email in already_sent or is_already_sent(email):
                skipped_already += 1
                already_sent.add(email)
                _write_offset(cursor)
                results.append({"email": email, "status": "skipped_already_sent"})
                continue

            attempts += 1
            company = item.get("company") or "votre entreprise"
            sector = item.get("sector") or "IT"
            safe = email.replace("@", "_at_").replace(".", "_")

            # Re-check juste avant génération (évite race entre rounds)
            if is_already_sent(email):
                skipped_already += 1
                already_sent.add(email)
                results.append({"email": email, "status": "skipped_already_sent"})
                _write_offset(cursor)
                continue

            try:
                cv_pdf, letter_pdf, letter_md, offer = await self._make_adapted_letter(
                    profile=profile,
                    company=company,
                    sector=sector,
                    linkedin=linkedin,
                    base_cv_pdf=str(base_cv),
                    out_dir=out_dir,
                    safe=safe,
                )
                last_cv_pdf, last_letter_pdf = cv_pdf, letter_pdf
            except Exception as doc_exc:  # noqa: BLE001
                logger.error("adapted_letter_failed", company=company, error=str(doc_exc))
                results.append(
                    {"email": email, "company": company, "status": "failed", "error": str(doc_exc)}
                )
                _write_offset(cursor)
                continue

            subject = f"Candidature {offer.title} — {profile.full_name}"
            body = (
                f"Bonjour,\n\n"
                f"Je me permets de vous contacter concernant une opportunité "
                f"{offer.title} au sein de {company} "
                f"(France — freelance ou sur site).\n\n"
                f"Vous trouverez ci-joint mon **CV** et ma **lettre de motivation adaptée** "
                f"à votre entreprise.\n\n"
                f"Cordialement,\n{profile.full_name}\n{profile.email}\n{profile.phone or ''}\n"
                f"LinkedIn: {linkedin}\n"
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
                    mark_email_sent(email, company=company, note="sent")
                    if quota is not None:
                        await quota.increment_apply()
                    if notify_owner and notify_callback:
                        try:
                            await notify_callback(
                                f"AgentCV — email envoyé ({sent_count}/{target_sent})",
                                (
                                    f"✅ Candidature envoyée\n"
                                    f"À: {email}\n"
                                    f"Entreprise: {company} ({sector})\n"
                                    f"Poste: {offer.title}\n"
                                    f"PJ: CV original + Lettre de motivation adaptée\n"
                                    f"Progression: {sent_count}/{target_sent}\n"
                                    f"(Cet email ne sera plus jamais renvoyé)\n"
                                ),
                            )
                        except Exception as nexc:  # noqa: BLE001
                            logger.warning("per_email_notify_failed", error=str(nexc))
                elif status == "dry_run":
                    # Compte pour le run mais marque aussi pour ne pas re-spammer en dry-run
                    sent_count += 1
                    already_sent.add(email)
                    mark_email_sent(email, company=company, note="dry_run")
                    if quota is not None:
                        await quota.increment_apply()
                    if notify_owner and notify_callback:
                        try:
                            await notify_callback(
                                f"AgentCV — dry-run ({sent_count}/{target_sent})",
                                (
                                    f"🧪 DRY-RUN — CV original + lettre adaptée\n"
                                    f"À: {email}\n"
                                    f"Entreprise: {company}\n"
                                    f"Lettre: {letter_pdf}\n"
                                    f"Progression: {sent_count}/{target_sent}\n"
                                    f"(Marqué pour ne pas renvoyer)\n"
                                ),
                            )
                        except Exception as nexc:  # noqa: BLE001
                            logger.warning("per_email_notify_failed", error=str(nexc))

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
                        "sector": sector,
                        "status": status,
                        "application_id": str(app.id),
                        "progress": f"{sent_count}/{target_sent}",
                        "cv_pdf": cv_pdf,
                        "letter_pdf": letter_pdf,
                        "letter_adapted": True,
                    }
                )
                logger.info(
                    "hr_email_processed",
                    email=email,
                    status=status,
                    progress=f"{sent_count}/{target_sent}",
                    letter_adapted=True,
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("hr_email_failed", email=email, error=str(exc))
                results.append({"email": email, "status": "failed", "error": str(exc)})

            _write_offset(cursor)

        return {
            "total_hr_emails": len(hr_list),
            "already_sent_known": len(already_sent),
            "skipped_already_sent": skipped_already,
            "unsent_available": len(hr_list),
            "start_index": idx,
            "next_index": cursor,
            "attempts": attempts,
            "target_sent": target_sent,
            "sent": sent_count,
            "loop_completed": sent_count >= target_sent,
            "results": results,
            "cv_pdf": last_cv_pdf,
            "letter_pdf": last_letter_pdf,
            "adapted_letters": True,
            "cv_unchanged": True,
            "never_resend": True,
            "dry_run": self.settings.dry_run,
            "auto_apply": self.settings.auto_apply_enabled,
            "note": "CV original ; lettre adaptée ; emails déjà envoyés jamais renvoyés",
        }
