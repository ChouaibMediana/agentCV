from __future__ import annotations

import email
from email.header import decode_header
from typing import Any

from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings

logger = get_logger(__name__)


def _decode(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out: list[str] = []
    for part, enc in parts:
        if isinstance(part, bytes):
            out.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(part)
    return "".join(out)


class IMAPResponseMonitor:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def fetch_unread(self, limit: int = 20) -> list[dict[str, Any]]:
        if not self.settings.imap_user:
            logger.info("imap_skipped_no_credentials")
            return []
        try:
            import aioimaplib
        except ImportError:
            logger.warning("aioimaplib_missing")
            return []

        if self.settings.imap_ssl:
            client = aioimaplib.IMAP4_SSL(host=self.settings.imap_host, port=self.settings.imap_port)
        else:
            client = aioimaplib.IMAP4(host=self.settings.imap_host, port=self.settings.imap_port)

        messages: list[dict[str, Any]] = []
        try:
            await client.wait_hello_from_server()
            await client.login(self.settings.imap_user, self.settings.imap_password)
            await client.select("INBOX")
            _, data = await client.search("UNSEEN")
            ids = data[0].decode().split() if data and data[0] else []
            for msg_id in ids[-limit:]:
                _, fetch_data = await client.fetch(msg_id, "(RFC822)")
                if not fetch_data or len(fetch_data) < 2:
                    continue
                raw = fetch_data[1]
                if isinstance(raw, tuple):
                    raw = raw[1]
                msg = email.message_from_bytes(raw)
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            payload = part.get_payload(decode=True) or b""
                            body = payload.decode(errors="replace")
                            break
                else:
                    payload = msg.get_payload(decode=True) or b""
                    body = payload.decode(errors="replace") if isinstance(payload, bytes) else str(payload)
                messages.append(
                    {
                        "id": msg_id,
                        "from": _decode(msg.get("From")),
                        "subject": _decode(msg.get("Subject")),
                        "body": body[:5000],
                    }
                )
            await client.logout()
        except Exception as exc:  # noqa: BLE001
            logger.error("imap_fetch_failed", error=str(exc))
            return []
        logger.info("imap_fetched", count=len(messages))
        return messages
