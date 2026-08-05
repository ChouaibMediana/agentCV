from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from agentcv.adapters.persistence.models import ApplicationModel
from agentcv.config.logging import get_logger

logger = get_logger(__name__)
SENT_FILE = Path("data/output/sent_emails.txt")


def load_sent_emails() -> set[str]:
    sent: set[str] = set()
    if SENT_FILE.exists():
        for line in SENT_FILE.read_text(encoding="utf-8").splitlines():
            email = line.strip().lower()
            if email and "@" in email:
                sent.add(email)
    return sent


def mark_email_sent(email: str) -> None:
    email = email.strip().lower()
    if not email or "@" not in email:
        return
    SENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = load_sent_emails()
    if email in existing:
        return
    with SENT_FILE.open("a", encoding="utf-8") as f:
        f.write(email + "\n")


async def load_sent_emails_from_db(session) -> set[str]:
    result = await session.execute(
        select(ApplicationModel.recipient_email).where(
            ApplicationModel.status == "sent",
            ApplicationModel.recipient_email.is_not(None),
        )
    )
    return {
        str(row[0]).strip().lower()
        for row in result.all()
        if row[0] and "@" in str(row[0])
    }


async def get_already_sent_set(session=None) -> set[str]:
    sent = load_sent_emails()
    if session is not None:
        try:
            sent |= await load_sent_emails_from_db(session)
        except Exception as exc:  # noqa: BLE001
            logger.warning("sent_emails_db_load_failed", error=str(exc))
    return sent
