import json

from agentcv.adapters.llm.openai_adapter import _extract_json, _heuristic_analysis
from agentcv.domain.entities.models import JobOffer
from agentcv.domain.value_objects.enums import JobSource


def test_extract_json_raw():
    data = _extract_json('{"skills": ["python"], "technologies": []}')
    assert data["skills"] == ["python"]


def test_extract_json_fenced():
    raw = """```json
{"skills": ["nlp"], "technologies": ["pytorch"]}
```"""
    data = _extract_json(raw)
    assert "nlp" in data["skills"]


def test_heuristic_analysis_finds_tech():
    offer = JobOffer(
        source=JobSource.REMOTEOK,
        external_id="x",
        title="Senior ML Engineer",
        company="Acme",
        url="https://example.com",
        description="Looking for 5 years experience with Python, PyTorch, Docker and NLP.",
    )
    analysis = _heuristic_analysis(offer)
    assert "python" in analysis.technologies
    assert analysis.years_experience == 5.0
    assert json.dumps(analysis.model_dump())
