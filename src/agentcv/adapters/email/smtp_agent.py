from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings

logger = get_logger(__name__)


class SMTPEmailAgent:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def build_message(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        attachments: list[str],
    ) -> EmailMessage:
        msg = EmailMessage()
        msg["From"] = self.settings.smtp_from
        msg["To"] = to
        msg["Subject"] = subject
        if self.settings.smtp_reply_to:
            msg["Reply-To"] = self.settings.smtp_reply_to
        if self.settings.smtp_bcc:
            msg["Bcc"] = self.settings.smtp_bcc
        msg.set_content(body)
        for path in attachments:
            p = Path(path)
            if not p.exists():
                continue
            data = p.read_bytes()
            maintype, subtype = ("application", "pdf") if p.suffix.lower() == ".pdf" else ("application", "octet-stream")
            msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=p.name)
        return msg

    @retry(wait=wait_exponential(multiplier=1, min=2, max=30), stop=stop_after_attempt(4))
    async def send(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        attachments: list[str],
    ) -> dict[str, Any]:
        if self.settings.dry_run or not self.settings.auto_apply_enabled:
            logger.info("email_dry_run", to=to, subject=subject, attachments=attachments)
            return {
                "status": "dry_run",
                "recipient": to,
                "subject": subject,
                "attachments": attachments,
            }

        import aiosmtplib

        msg = self.build_message(to=to, subject=subject, body=body, attachments=attachments)
        recipients = [to]
        if self.settings.smtp_bcc and self.settings.smtp_bcc.lower() not in {to.lower()}:
            recipients.append(self.settings.smtp_bcc)
        try:
            await aiosmtplib.send(
                msg,
                hostname=self.settings.smtp_host,
                port=self.settings.smtp_port,
                username=self.settings.smtp_user or None,
                password=self.settings.smtp_password or None,
                start_tls=self.settings.smtp_tls,
                recipients=recipients,
            )
            logger.info("email_sent", to=to, subject=subject)
            return {"status": "sent", "recipient": to, "subject": subject}
        except Exception as exc:  # noqa: BLE001
            logger.error("email_send_failed", to=to, error=str(exc))
            raise
