from __future__ import annotations

import json
import re
from typing import Any

from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings
from agentcv.domain.entities.models import JobAnalysis, JobOffer, UserProfile
from agentcv.domain.value_objects.enums import ResponseClassification

logger = get_logger(__name__)

ANALYSIS_SCHEMA_HINT = """
Return ONLY valid JSON with keys:
skills (string[]), technologies (string[]), years_experience (number|null),
degree (string|null), languages (string[]), ats_keywords (string[]),
level (string|null), location (string|null), contract_type (string|null), summary (string|null)
"""

NO_FABRICATION = (
    "CRITICAL RULES: Never invent experience, employers, degrees, dates, or skills "
    "not present in the provided profile/CV. Only reorganize and emphasize true information. "
    "If something is missing, omit it."
)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def _heuristic_analysis(offer: JobOffer) -> JobAnalysis:
    text = f"{offer.title}\n{offer.description}".lower()
    tech_vocab = [
        "swift",
        "swiftui",
        "objective-c",
        "xcode",
        "combine",
        "alamofire",
        "cocoapods",
        "firebase",
        "uikit",
        "core data",
        "mvvm",
        "viper",
        "clean swift",
        "rest",
        "soap",
        "kotlin",
        "java",
        "android",
        "react native",
        "flutter",
        "python",
        "javascript",
        "typescript",
        "node",
        "aws",
        "azure",
        "docker",
        "kubernetes",
        "sql",
        "postgresql",
        "mongodb",
        "git",
        "jira",
        "bitbucket",
    ]
    skill_vocab = [
        "ios",
        "mobile",
        "lead mobile",
        "fintech",
        "banking",
        "wallet",
        "app store",
        "freelance",
        "scrum",
        "agile",
        "architecture mobile",
        "tests unitaires",
        "clean code",
        "backend",
        "frontend",
        "full stack",
        "devops",
        "cloud",
    ]
    technologies = [t for t in tech_vocab if t in text]
    skills = [s for s in skill_vocab if s in text]
    years = None
    m = re.search(r"(\d+)\+?\s*(?:years|ans|années)", text)
    if m:
        years = float(m.group(1))
    contract = offer.contract_type.value
    if any(k in text for k in ("freelance", "mission", "tjm", "portage")):
        contract = "contract"
    elif any(k in text for k in ("cdi", "full-time", "full time", "permanent")):
        contract = "full_time"
    return JobAnalysis(
        skills=skills or [offer.title],
        technologies=technologies,
        years_experience=years,
        degree=None,
        languages=["French", "English"] if "english" in text or "anglais" in text or "français" in text else ["French"],
        ats_keywords=list({*skills, *technologies, *offer.title.lower().split()[:5]}),
        level=(
            "senior"
            if any(k in text for k in ("senior", "lead", "confirmé", "confirme"))
            else ("junior" if "junior" in text else "mid")
        ),
        location=offer.location,
        contract_type=contract,
        summary=offer.title,
    )


class OpenAILLMAdapter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = None

    def _ensure_client(self):
        if self._client is not None:
            return self._client
        api_key = self.settings.resolved_llm_api_key
        if not api_key or api_key.startswith("sk-your"):
            return None
        from openai import AsyncOpenAI

        kwargs: dict[str, Any] = {"api_key": api_key}
        base_url = self.settings.resolved_llm_base_url
        if base_url:
            kwargs["base_url"] = base_url
        self._client = AsyncOpenAI(**kwargs)
        logger.info(
            "llm_client_ready",
            provider=self.settings.llm_provider,
            model=self.settings.resolved_llm_model,
            base_url=base_url or "openai_default",
        )
        return self._client

    async def _chat(self, system: str, user: str) -> str | None:
        client = self._ensure_client()
        if client is None:
            return None
        kwargs: dict[str, Any] = {
            "model": self.settings.resolved_llm_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        # json_object well supported on OpenAI/Groq; skip for xAI Grok
        if "JSON" in system and self.settings.llm_provider.lower() in {"openai", "groq", ""}:
            kwargs["response_format"] = {"type": "json_object"}
        response = await client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""

    async def analyze_job(self, offer: JobOffer) -> JobAnalysis:
        if self.settings.skip_llm or self.settings.fast_mode:
            logger.info("llm_skipped_fast_mode", offer=offer.title)
            return _heuristic_analysis(offer)
        try:
            system = f"You are a job posting analyst. {ANALYSIS_SCHEMA_HINT}"
            user = f"Title: {offer.title}\nCompany: {offer.company}\nLocation: {offer.location}\n\n{offer.description[:4000]}"
            raw = await self._chat(system, user)
            if not raw:
                return _heuristic_analysis(offer)
            data = _extract_json(raw)
            return JobAnalysis.model_validate(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("llm_analyze_failed_fallback", error=str(exc))
            return _heuristic_analysis(offer)

    async def optimize_cv(
        self, cv_text: str, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis
    ) -> str:
        if self.settings.skip_llm or self.settings.fast_mode:
            return self._fallback_cv(profile, offer, analysis, cv_text)
        try:
            system = (
                "You are an expert ATS CV writer for a Senior iOS / Lead Mobile developer "
                "targeting France roles (CDI, freelance, on-site or hybrid). "
                "Output Markdown CV only. Adapt emphasis to the offer (Swift, SwiftUI, "
                "fintech, banking, architecture) without inventing facts. " + NO_FABRICATION
            )
            user = (
                f"Job: {offer.title} at {offer.company}\n"
                f"Keywords: {analysis.ats_keywords}\n"
                f"Technologies: {analysis.technologies}\n"
                f"Profile JSON: {profile.model_dump_json()}\n"
                f"Original CV:\n{cv_text[:8000]}"
            )
            raw = await self._chat(system, user)
            if raw:
                if raw.strip().startswith("{"):
                    try:
                        data = _extract_json(raw)
                        return data.get("cv_markdown") or data.get("markdown") or raw
                    except Exception:  # noqa: BLE001
                        pass
                return raw
        except Exception as exc:  # noqa: BLE001
            logger.warning("llm_cv_failed_fallback", error=str(exc))
        return self._fallback_cv(profile, offer, analysis, cv_text)

    async def generate_cover_letter(
        self, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis
    ) -> str:
        if self.settings.skip_llm or self.settings.fast_mode:
            return self._fallback_letter(profile, offer, analysis)
        try:
            system = (
                "You write unique, specific cover letters in French Markdown for France "
                "iOS/mobile roles (freelance mission or on-site/CDI). "
                "Mention company, role, relevant true skills and motivation. "
                "Never write a generic letter. " + NO_FABRICATION
            )
            user = (
                f"Candidate: {profile.full_name}, {profile.title}\n"
                f"Skills: {profile.skills}\nTech: {profile.technologies}\n"
                f"Job: {offer.title} at {offer.company}\n"
                f"Location: {offer.location}\n"
                f"Key requirements: {analysis.skills + analysis.technologies}\n"
                f"Summary: {analysis.summary}"
            )
            raw = await self._chat(system, user)
            if raw:
                if raw.strip().startswith("{"):
                    try:
                        data = _extract_json(raw)
                        return data.get("cover_letter") or data.get("markdown") or raw
                    except Exception:  # noqa: BLE001
                        pass
                return raw
        except Exception as exc:  # noqa: BLE001
            logger.warning("llm_letter_failed_fallback", error=str(exc))
        return self._fallback_letter(profile, offer, analysis)

    async def classify_response(self, subject: str, body: str) -> ResponseClassification:
        system = (
            "Classify recruiting email. Return JSON "
            '{"classification":"Interview|Coding Test|Assessment|Offer|Rejection|Information Request|Unknown"}'
        )
        user = f"Subject: {subject}\n\n{body[:4000]}"
        raw = await self._chat(system, user)
        if raw:
            try:
                data = _extract_json(raw)
                return ResponseClassification(data.get("classification", "Unknown"))
            except Exception:  # noqa: BLE001
                pass
        text = f"{subject} {body}".lower()
        rules = [
            (("interview", "entretien"), ResponseClassification.INTERVIEW),
            (("coding", "hackerrank", "codility"), ResponseClassification.CODING_TEST),
            (("assessment", "test technique", "take-home"), ResponseClassification.ASSESSMENT),
            (("offer", "proposition", "congratulations"), ResponseClassification.OFFER),
            (("regret", "unfortunately", "not move forward", "rejection"), ResponseClassification.REJECTION),
            (("confirm", "information", "availability"), ResponseClassification.INFORMATION_REQUEST),
        ]
        for keys, label in rules:
            if any(k in text for k in keys):
                return label
        return ResponseClassification.UNKNOWN

    async def embed(self, text: str) -> list[float]:
        # Groq / xAI: no OpenAI embedding models — local fallback
        if self.settings.llm_provider.lower() in {"grok", "xai", "groq"}:
            vals = [((ord(c) % 97) / 97.0) for c in text[:1536]]
            return (vals + [0.0] * 1536)[:1536]
        client = self._ensure_client()
        if client is None:
            vals = [((ord(c) % 97) / 97.0) for c in text[:1536]]
            return (vals + [0.0] * 1536)[:1536]
        response = await client.embeddings.create(
            model=self.settings.openai_embedding_model,
            input=text[:8000],
        )
        return list(response.data[0].embedding)

    def _fallback_cv(
        self, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis, cv_text: str
    ) -> str:
        relevant_projects = profile.projects[:]
        keywords = {k.lower() for k in analysis.ats_keywords + analysis.technologies}

        def score_project(p: dict) -> int:
            blob = json.dumps(p).lower()
            return sum(1 for k in keywords if k in blob)

        relevant_projects.sort(key=score_project, reverse=True)
        lines = [
            f"# {profile.full_name}",
            f"**{profile.title or ''}** | {profile.email} | {profile.location or ''}",
            "",
            "## Summary",
            profile.summary or cv_text[:500],
            "",
            f"## Target role: {offer.title} @ {offer.company}",
            "",
            "## Skills",
            ", ".join(profile.skills),
            "",
            "## Technologies",
            ", ".join(profile.technologies),
            "",
            "## Experience",
        ]
        for exp in profile.experience:
            lines.append(
                f"### {exp.get('title', '')} — {exp.get('company', '')} ({exp.get('dates', '')})"
            )
            lines.append(exp.get("description", ""))
            lines.append("")
        lines.append("## Projects")
        for proj in relevant_projects:
            lines.append(f"### {proj.get('name', 'Project')}")
            lines.append(proj.get("description", ""))
            lines.append("")
        lines.append("## Education")
        for edu in profile.education:
            lines.append(
                f"- {edu.get('degree', '')} — {edu.get('school', '')} ({edu.get('year', '')})"
            )
        return "\n".join(lines)

    def _fallback_letter(
        self, profile: UserProfile, offer: JobOffer, analysis: JobAnalysis
    ) -> str:
        skills = ", ".join((analysis.skills or profile.skills)[:6])
        linkedin = (profile.preferences or {}).get("links", {}).get("linkedin", "")
        blob = f"{offer.company} {offer.title} {offer.description}".lower()
        banking = any(
            k in blob for k in ("bank", "banque", "fintech", "wallet", "paiement", "payment")
        )
        banking_para = (
            " Fort d'expériences mobile banking / wallet (Société Générale, HPS, "
            "Attijari Entreprise, apps de paiement), "
            if banking
            else " "
        )
        return (
            f"# Lettre de motivation — {offer.title}\n\n"
            f"**Destinataire :** {offer.company}\n\n"
            f"Madame, Monsieur,\n\n"
            f"Je souhaite postuler au poste de **{offer.title}** au sein de **{offer.company}** "
            f"({offer.location or 'France'})."
            f"{banking_para}"
            f"Développeur Senior Lead Mobile iOS avec {profile.years_experience} années d'expérience "
            f"(Swift, SwiftUI, fintech/banque), je peux intervenir en freelance ou sur site.\n\n"
            f"Compétences en lien avec votre besoin : {skills}. "
            f"Technologies : {', '.join(analysis.technologies[:5]) or 'iOS / Swift'}.\n\n"
            f"Vous trouverez ci-joint mon CV et ma lettre de motivation adaptés.\n\n"
            f"Je reste disponible pour un échange.\n\n"
            f"Cordialement,\n{profile.full_name}\n{profile.email}\n"
            f"{linkedin}"
        )
