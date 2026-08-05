from __future__ import annotations

from pathlib import Path

import yaml

from agentcv.domain.entities.models import PublicEmail
from agentcv.domain.value_objects.enums import EmailType

HR_EMAILS_PATH = Path("data/hr_emails.yaml")


def load_hr_emails(path: str | Path | None = None) -> list[dict]:
    path = Path(path or HR_EMAILS_PATH)
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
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
                "country": item.get("country") or "France",
                "source_url": item.get("source_url") or str(path),
            }
        )
    return cleaned


def append_hr_emails(
    new_items: list[dict],
    path: str | Path | None = None,
) -> dict:
    """Merge newly discovered emails into hr_emails.yaml (no duplicates)."""
    path = Path(path or HR_EMAILS_PATH)
    existing = load_hr_emails(path)
    seen = {e["email"] for e in existing}
    added: list[dict] = []
    for item in new_items:
        email = str(item.get("email", "")).strip().lower()
        if not email or "@" not in email or email in seen:
            continue
        if any(x in email for x in ("example.com", "sentry.", "noreply", "no-reply", "donotreply")):
            continue
        seen.add(email)
        row = {
            "email": email,
            "company": item.get("company") or "Entreprise",
            "sector": item.get("sector") or "IT",
            "country": item.get("country") or "France",
        }
        if item.get("source_url"):
            row["source_url"] = item["source_url"]
        existing.append(row)
        added.append(row)

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "emails": [
            {
                "email": e["email"],
                "company": e["company"],
                "sector": e.get("sector") or "IT",
                "country": e.get("country") or "France",
                **({"source_url": e["source_url"]} if e.get("source_url") else {}),
            }
            for e in existing
        ]
    }
    header = (
        "# Emails RH / recrutement France — iOS / mobile (freelance ou sur site)\n"
        "# Enrichi automatiquement à chaque run n8n (pas d'adresses inventées).\n"
    )
    path.write_text(
        header + yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return {"total": len(existing), "added": len(added), "new_emails": added}


def hr_emails_as_public(path: str | Path | None = None) -> list[PublicEmail]:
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
                source_url=item.get("source_url") or str(HR_EMAILS_PATH),
                email_type=etype,
            )
        )
    return out
