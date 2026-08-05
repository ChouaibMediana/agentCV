from __future__ import annotations

from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import ContractType, JobSource


def normalize_contract(value: str | None) -> ContractType:
    if not value:
        return ContractType.UNKNOWN
    v = value.lower()
    mapping = {
        "full": ContractType.FULL_TIME,
        "full-time": ContractType.FULL_TIME,
        "full_time": ContractType.FULL_TIME,
        "cdi": ContractType.FULL_TIME,
        "part": ContractType.PART_TIME,
        "part-time": ContractType.PART_TIME,
        "contract": ContractType.CONTRACT,
        "cdd": ContractType.CONTRACT,
        "intern": ContractType.INTERNSHIP,
        "internship": ContractType.INTERNSHIP,
        "stage": ContractType.INTERNSHIP,
        "freelance": ContractType.FREELANCE,
        "contractor": ContractType.FREELANCE,
    }
    for key, ctype in mapping.items():
        if key in v:
            return ctype
    return ContractType.UNKNOWN


def make_offer(
    *,
    source: JobSource,
    external_id: str,
    title: str,
    company: str,
    url: str,
    location: str | None = None,
    description: str = "",
    contract_type: str | None = None,
    salary: str | None = None,
    raw: dict | None = None,
) -> JobOffer:
    offer = JobOffer(
        source=source,
        external_id=str(external_id),
        title=title.strip(),
        company=company.strip(),
        url=url,
        location=location,
        description=description or "",
        contract_type=normalize_contract(contract_type),
        salary=salary,
        raw=raw or {},
    )
    offer.compute_hash()
    return offer
