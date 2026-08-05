from agentcv.adapters.discovery.email import classify_email, is_allowed_page
from agentcv.domain.entities.models import Company
from agentcv.domain.value_objects.enums import EmailType


def test_classify_email_priority():
    assert classify_email("careers@acme.com") == EmailType.CAREERS
    assert classify_email("jobs@acme.com") == EmailType.JOBS
    assert classify_email("hr@acme.com") == EmailType.HR
    assert classify_email("hello@acme.com") == EmailType.OTHER


def test_allowed_pages_only():
    company = Company(
        name="Acme",
        website="https://acme.com",
        careers_url="https://acme.com/careers",
        contact_url="https://acme.com/contact",
    )
    assert is_allowed_page("https://acme.com/careers", company)
    assert is_allowed_page("https://acme.com/about/team", company)
    assert is_allowed_page("https://acme.com/press", company)
    assert not is_allowed_page("https://acme.com/products/pricing.png", company)
