from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from agentcv.adapters.persistence.models import ApplicationModel
from agentcv.config.logging import get_logger

logger = get_logger(__name__)
SENT_FILE = Path("data/output/sent_emails.txt")
SENT_LOG = Path("data/output/sent_emails_log.txt")


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def load_sent_emails() -> set[str]:
    """Emails déjà envoyés — ne jamais renvoyer."""
    sent: set[str] = set()
    if SENT_FILE.exists():
        for line in SENT_FILE.read_text(encoding="utf-8").splitlines():
            email = normalize_email(line)
            if email and "@" in email:
                sent.add(email)
    return sent


def is_already_sent(email: str) -> bool:
    """Vérifie en live (relecture fichier) si l'email a déjà été contacté."""
    return normalize_email(email) in load_sent_emails()


def mark_email_sent(email: str, *, company: str = "", note: str = "sent") -> None:
    """Enregistre définitivement un email comme envoyé (idempotent)."""
    email = normalize_email(email)
    if not email or "@" not in email:
        return
    SENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    existing = load_sent_emails()
    if email not in existing:
        with SENT_FILE.open("a", encoding="utf-8") as f:
            f.write(email + "\n")
            f.flush()
    stamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    with SENT_LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {email} | {company} | {note}\n")
        f.flush()
    logger.info("email_marked_sent", email=email, company=company, note=note)


async def load_sent_emails_from_db(session) -> set[str]:
    """Inclut les candidatures réellement envoyées (et dry-run déjà loggés = déjà contactés)."""
    result = await session.execute(
        select(ApplicationModel.recipient_email, ApplicationModel.status).where(
            ApplicationModel.recipient_email.is_not(None),
            ApplicationModel.status.in_(("sent", "dry_run_logged")),
        )
    )
    return {
        normalize_email(str(row[0]))
        for row in result.all()
        if row[0] and "@" in str(row[0])
    }


async def get_already_sent_set(session=None) -> set[str]:
    """Union fichier + DB — source de vérité anti-renvoi."""
    sent = load_sent_emails()
    if session is not None:
        try:
            sent |= await load_sent_emails_from_db(session)
        except Exception as exc:  # noqa: BLE001
            logger.warning("sent_emails_db_load_failed", error=str(exc))
    return sent


def filter_unsent(hr_list: list[dict], already_sent: set[str] | None = None) -> list[dict]:
    """Retourne uniquement les contacts pas encore contactés."""
    sent = already_sent if already_sent is not None else load_sent_emails()
    out: list[dict] = []
    seen: set[str] = set()
    for item in hr_list:
        email = normalize_email(item.get("email"))
        if not email or "@" not in email:
            continue
        if email in sent or email in seen:
            continue
        seen.add(email)
        out.append(item)
    return out
