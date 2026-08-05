from __future__ import annotations

from agentcv.domain.entities.models import JobAnalysis, JobOffer, UserProfile
from agentcv.domain.services.matching import MatchingService
from agentcv.domain.value_objects.enums import JobSource


def test_job_offer_sha256_stable():
    offer = JobOffer(
        source=JobSource.REMOTEOK,
        external_id="1",
        title="ML Engineer",
        company="Acme",
        url="https://example.com/1",
        description="Python PyTorch NLP",
    )
    h1 = offer.compute_hash()
    h2 = offer.compute_hash()
    assert h1 == h2
    assert len(h1) == 64


def test_matching_high_score():
    profile = UserProfile(
        full_name="Ada",
        email="ada@example.com",
        skills=["Machine Learning", "NLP", "MLOps"],
        technologies=["Python", "PyTorch", "Docker", "FastAPI"],
        years_experience=5,
    )
    analysis = JobAnalysis(
        skills=["machine learning", "nlp"],
        technologies=["python", "pytorch", "docker"],
        years_experience=3,
        ats_keywords=["mlops", "fastapi"],
    )
    score = MatchingService().score(profile, analysis)
    assert score.global_score >= 0.8
    assert score.skills_score > 0.5
    assert score.technologies_score > 0.5


def test_matching_low_score():
    profile = UserProfile(
        full_name="Ada",
        email="ada@example.com",
        skills=["Excel"],
        technologies=["Word"],
        years_experience=1,
    )
    analysis = JobAnalysis(
        skills=["kubernetes", "golang", "distributed systems"],
        technologies=["go", "kubernetes", "kafka"],
        years_experience=8,
        ats_keywords=["sre"],
    )
    score = MatchingService().score(profile, analysis)
    assert score.global_score < 0.5
