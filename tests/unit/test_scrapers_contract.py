from agentcv.adapters.scrapers.base import make_offer, normalize_contract
from agentcv.domain.value_objects.enums import ContractType, JobSource


def test_normalize_contract():
    assert normalize_contract("CDI") == ContractType.FULL_TIME
    assert normalize_contract("Stage") == ContractType.INTERNSHIP
    assert normalize_contract(None) == ContractType.UNKNOWN


def test_make_offer_standard_json_shape():
    offer = make_offer(
        source=JobSource.GREENHOUSE,
        external_id="42",
        title="Backend Engineer",
        company="Stripe",
        url="https://example.com/job/42",
        location="Remote",
        description="Python FastAPI",
        contract_type="full-time",
    )
    payload = offer.model_dump(mode="json")
    for key in (
        "id",
        "source",
        "external_id",
        "title",
        "company",
        "url",
        "location",
        "description",
        "contract_type",
        "content_hash",
    ):
        assert key in payload
    assert payload["content_hash"]
    assert payload["source"] == "greenhouse"
