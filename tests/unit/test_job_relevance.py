from __future__ import annotations

from agentcv.domain.entities.models import JobOffer
from agentcv.domain.services.job_relevance import is_data_cv_offer
from agentcv.domain.value_objects.enums import JobSource


def _offer(title: str, description: str = "") -> JobOffer:
    return JobOffer(
        source=JobSource.REMOTEOK,
        external_id=title,
        title=title,
        company="Acme",
        url="https://example.com/job",
        description=description,
    )


def test_keeps_data_scientist():
    assert is_data_cv_offer(_offer("Stage Data Scientist", "Python pandas"))


def test_keeps_data_engineer_and_big_data():
    assert is_data_cv_offer(_offer("Data Engineer", "Spark Hadoop Airflow"))
    assert is_data_cv_offer(_offer("Ingénieur Big Data", "ETL pipelines"))


def test_keeps_data_analyst():
    assert is_data_cv_offer(_offer("Data Analyst intern", "Power BI SQL"))
    assert is_data_cv_offer(_offer("Analyste de données", "dashboards"))


def test_rejects_unrelated_and_stubs():
    assert not is_data_cv_offer(_offer("iOS Swift Lead Developer", "UIKit SwiftUI"))
    stub = _offer("Data Scientist")
    stub.raw = {"stub": True}
    assert not is_data_cv_offer(stub)
