from __future__ import annotations

from agentcv.domain.entities.models import JobOffer

# Rôles du CV — match principalement sur le titre pour éviter le bruit SWE/iOS
TITLE_ROLE_KEYS = (
    "data scientist",
    "data science",
    "scientifique de données",
    "scientifique de donnees",
    "data engineer",
    "data engineering",
    "ingénieur data",
    "ingenieur data",
    "ingénieur données",
    "ingenieur donnees",
    "data analyst",
    "analyste de données",
    "analyste de donnees",
    "analyste data",
    "analytics engineer",
    "analyste bi",
    "business intelligence",
    "big data",
    "machine learning",
    "ml engineer",
    "mlops",
    "deep learning",
    "bi & data",
    "bi et data",
)

CV_SEARCH_QUERIES = (
    "data scientist",
    "data science",
    "data engineer",
    "data engineering",
    "data analyst",
    "analyste de données",
    "ingénieur data",
    "big data",
    "machine learning",
    "stage data",
    "PFE data",
    "spark hadoop etl",
)


def is_data_cv_offer(offer: JobOffer) -> bool:
    """Keep only offers that match the CV data track (DS / DE / DA / Big Data / ML)."""
    if offer.raw.get("stub"):
        return False
    title = offer.title.lower()
    return any(key in title for key in TITLE_ROLE_KEYS)
