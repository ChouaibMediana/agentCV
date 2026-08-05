from __future__ import annotations

from pathlib import Path

import yaml

from agentcv.domain.entities.models import PublicEmail
from agentcv.domain.value_objects.enums import EmailType


def load_hr_emails(path: str | Path = "data/hr_emails.yaml") -> list[dict]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    items = data.get("emails") or []
    cleaned: list[dict] = []
    seen: set[str] = set()
    for item in items:
        email = str(item.get("email", "")).strip().lower()
        if not email or "@" not in email or email in seen:
            continue
        seen.add(email)
        cleaned.append(
            {
                "email": email,
                "company": item.get("company") or "Entreprise",
                "sector": item.get("sector") or "IT",
                "source_url": "data/hr_emails.yaml",
            }
        )
    return cleaned


def hr_emails_as_public(path: str | Path = "data/hr_emails.yaml") -> list[PublicEmail]:
    out: list[PublicEmail] = []
    for item in load_hr_emails(path):
        local = item["email"].split("@", 1)[0]
        etype = EmailType.OTHER
        if local.startswith("hr") or "humanresources" in local:
            etype = EmailType.HR
        elif "recrut" in local or local.startswith("jobs") or local.startswith("careers"):
            etype = EmailType.RECRUITMENT
        elif local.startswith("contact"):
            etype = EmailType.CONTACT
        out.append(
            PublicEmail(
                email=item["email"],
                source_url=item["source_url"],
                email_type=etype,
            )
        )
    return out
