from __future__ import annotations

from agentcv.domain.entities.models import JobAnalysis, MatchScore, UserProfile


def _normalize(items: list[str]) -> set[str]:
    return {item.strip().lower() for item in items if item and item.strip()}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _coverage(required: set[str], available: set[str]) -> float:
    if not required:
        return 1.0
    return len(required & available) / len(required)


def _token_overlap(required: set[str], available: set[str]) -> float:
    """Softer match: token-level overlap for multi-word skills."""
    if not required:
        return 1.0
    avail_tokens = set()
    for item in available:
        avail_tokens.update(item.replace("-", " ").split())
    hits = 0
    for req in required:
        tokens = req.replace("-", " ").split()
        if req in available or any(t in avail_tokens for t in tokens if len(t) > 2):
            hits += 1
    return hits / len(required)


class MatchingService:
    """Compare a user profile against a job analysis and produce scored results."""

    def __init__(
        self,
        *,
        skills_weight: float = 0.40,
        experience_weight: float = 0.25,
        technologies_weight: float = 0.35,
    ) -> None:
        total = skills_weight + experience_weight + technologies_weight
        self.skills_weight = skills_weight / total
        self.experience_weight = experience_weight / total
        self.technologies_weight = technologies_weight / total

    def score(self, profile: UserProfile, analysis: JobAnalysis) -> MatchScore:
        profile_skills = _normalize(profile.skills + profile.technologies)
        required_skills = _normalize(analysis.skills + analysis.ats_keywords)
        required_tech = _normalize(analysis.technologies)
        profile_tech = _normalize(profile.technologies + profile.skills)

        skills_score = max(
            _coverage(required_skills, profile_skills),
            _token_overlap(required_skills, profile_skills),
        )
        if not required_skills:
            skills_score = 0.7

        technologies_score = max(
            _coverage(required_tech, profile_tech),
            _token_overlap(required_tech, profile_tech),
        )
        if not required_tech:
            technologies_score = 0.7

        required_years = analysis.years_experience or 0.0
        level = (analysis.level or "").lower()
        contract = (analysis.contract_type or "").lower()
        seeking = str((profile.preferences or {}).get("seeking", "")).lower()
        prefs = profile.preferences or {}
        contract_prefs = {str(c).lower() for c in (prefs.get("contract_types") or [])}

        mobile_track = any(
            k in level or k in seeking or k in " ".join(required_tech | required_skills)
            for k in ("ios", "swift", "mobile", "swiftui", "xcode")
        )
        freelance_track = any(
            k in contract or k in seeking or k in level
            for k in ("freelance", "contract", "mission", "portage", "indépendant", "independant")
        ) or ("freelance" in contract_prefs) or ("contract" in contract_prefs)

        if required_years <= 0:
            experience_score = 0.85
        elif profile.years_experience >= required_years:
            experience_score = 1.0
        elif profile.years_experience >= required_years * 0.7:
            experience_score = 0.8
        else:
            experience_score = max(0.0, profile.years_experience / required_years)

        # Senior mobile profile: soft-penalize junior/intern postings
        if any(k in level for k in ("intern", "stage", "pfe", "junior", "alternance", "student")):
            experience_score *= 0.55

        global_score = (
            skills_score * self.skills_weight
            + experience_score * self.experience_weight
            + technologies_score * self.technologies_weight
        )

        if mobile_track and technologies_score >= 0.35:
            global_score = min(1.0, global_score + 0.10)
        if freelance_track and mobile_track:
            global_score = min(1.0, global_score + 0.05)

        # Boost banques / fintech (expérience Karim: SG, HPS, wallets, Attijari…)
        blob = " ".join(required_tech | required_skills | {level, contract, seeking}).lower()
        banking_track = any(
            k in blob
            for k in ("bank", "banque", "fintech", "wallet", "paiement", "payment", "cmi")
        )
        if banking_track and mobile_track:
            global_score = min(1.0, global_score + 0.08)

        return MatchScore(
            global_score=round(global_score, 4),
            skills_score=round(skills_score, 4),
            experience_score=round(experience_score, 4),
            technologies_score=round(technologies_score, 4),
            details={
                "matched_skills": sorted(required_skills & profile_skills),
                "missing_skills": sorted(required_skills - profile_skills),
                "matched_technologies": sorted(required_tech & profile_tech),
                "missing_technologies": sorted(required_tech - profile_tech),
                "required_years": required_years,
                "profile_years": profile.years_experience,
                "mobile_track": mobile_track,
                "freelance_track": freelance_track,
                "banking_track": banking_track,
            },
        )
