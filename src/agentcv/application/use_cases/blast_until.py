"""Loop: discover emails/offers + send until N candidatures are delivered."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from agentcv.adapters.discovery.hr_seed import load_hr_emails
from agentcv.adapters.email import SMTPEmailAgent
from agentcv.adapters.persistence.sent_tracker import filter_unsent, get_already_sent_set, load_sent_emails
from agentcv.application.profile_loader import load_profile
from agentcv.application.use_cases.run_discovery_cycle import RunDiscoveryCycleUseCase
from agentcv.application.use_cases.send_hr_list import SendToHRListUseCase
from agentcv.config.logging import get_logger
from agentcv.config.settings import Settings, get_settings

logger = get_logger(__name__)
NOTIFY_LOG = Path("data/output/notifications.log")


def _append_notification(message: str) -> None:
    NOTIFY_LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    with NOTIFY_LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {message}\n")


class BlastUntilUseCase:
    """Keep discovering + sending until target_sent emails are delivered."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.email_agent = SMTPEmailAgent(self.settings)

    async def _notify(self, subject: str, body: str) -> None:
        profile = load_profile(self.settings)
        to = profile.email
        _append_notification(f"{subject} | {body.replace(chr(10), ' ')[:500]}")
        # Always try to notify Karim (bypass dry-run for owner alerts)
        try:
            import aiosmtplib
            from email.message import EmailMessage

            msg = EmailMessage()
            msg["From"] = self.settings.smtp_from
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body)
            if not self.settings.smtp_password:
                logger.warning("notify_skipped_no_smtp_password")
                return
            await aiosmtplib.send(
                msg,
                hostname=self.settings.smtp_host,
                port=self.settings.smtp_port,
                username=self.settings.smtp_user or None,
                password=self.settings.smtp_password or None,
                start_tls=self.settings.smtp_tls,
            )
            logger.info("owner_notified", to=to, subject=subject)
        except Exception as exc:  # noqa: BLE001
            logger.warning("owner_notify_failed", error=str(exc))

    async def execute(
        self,
        *,
        target_sent: int = 20,
        max_rounds: int = 12,
        notify: bool = True,
    ) -> dict[str, Any]:
        total_sent = 0
        rounds: list[dict[str, Any]] = []
        all_results: list[dict[str, Any]] = []

        if notify:
            await self._notify(
                subject=f"AgentCV — démarrage boucle {target_sent} emails",
                body=(
                    f"Boucle démarrée pour envoyer {target_sent} candidatures iOS/banque France.\n"
                    f"Profil: Abdelkarim Mediana\n"
                    f"Je te préviens à chaque envoi et à la fin.\n"
                ),
            )

        for round_idx in range(1, max_rounds + 1):
            if total_sent >= target_sent:
                break
            remaining = target_sent - total_sent

            # Stop early if no unsent emails left
            unsent = filter_unsent(load_hr_emails(), load_sent_emails())
            if not unsent and round_idx > 1:
                # Discover more first, then re-check
                pass

            logger.info("blast_until_round", round=round_idx, remaining=remaining, total=total_sent)

            # Discover new bank emails + offers first
            cycle = await RunDiscoveryCycleUseCase(self.settings).execute(
                queries_per_run=3,
                limit_per_source=15,
                companies_limit=10,
                discover_emails=True,
                run_pipeline=True,
                prefer_new_offers=True,
            )

            blast = await SendToHRListUseCase(self.settings).execute(
                target_sent=remaining,
                notify_owner=notify,
                notify_callback=self._notify if notify else None,
            )
            sent_this = int(blast.get("sent") or 0)
            # Only count real "sent" toward hard stop if not dry_run;
            # in dry_run the use case also increments sent — keep same semantics.
            total_sent += sent_this
            round_info = {
                "round": round_idx,
                "remaining_before": remaining,
                "sent_this_round": sent_this,
                "total_sent": total_sent,
                "emails_discovered": (cycle.get("emails") or {}).get("newly_persisted", 0),
                "offers_new": (cycle.get("offers") or {}).get("new_this_run", 0),
                "loop_completed": blast.get("loop_completed"),
            }
            rounds.append(round_info)
            all_results.extend(blast.get("results") or [])

            if notify and sent_this > 0:
                await self._notify(
                    subject=f"AgentCV — round {round_idx}: +{sent_this} (total {total_sent}/{target_sent})",
                    body=(
                        f"Round {round_idx} terminé.\n"
                        f"Envoyés ce round: {sent_this}\n"
                        f"Progression: {total_sent}/{target_sent}\n"
                        f"Nouveaux emails RH découverts: {round_info['emails_discovered']}\n"
                        f"Nouvelles offres: {round_info['offers_new']}\n"
                    ),
                )

            # Stop if no progress (avoid infinite loop)
            if sent_this == 0:
                logger.warning("blast_until_no_progress", round=round_idx)
                if notify:
                    await self._notify(
                        subject="AgentCV — pause (plus d'emails disponibles ce round)",
                        body=(
                            f"Round {round_idx}: 0 envoi.\n"
                            f"Progression actuelle: {total_sent}/{target_sent}\n"
                            f"La liste RH est peut-être épuisée ou déjà contactée.\n"
                            f"Je relance encore si des rounds restent.\n"
                        ),
                    )
                # still continue a couple rounds to discover more
                if round_idx >= 3 and total_sent == 0:
                    break
                if round_idx >= 5 and sent_this == 0:
                    break

        done = total_sent >= target_sent
        if notify:
            await self._notify(
                subject=(
                    f"AgentCV — TERMINÉ {total_sent}/{target_sent}"
                    if done
                    else f"AgentCV — STOP {total_sent}/{target_sent} (incomplet)"
                ),
                body=(
                    f"Boucle terminée.\n"
                    f"Emails envoyés: {total_sent}/{target_sent}\n"
                    f"Rounds: {len(rounds)}\n"
                    f"Objectif atteint: {'OUI' if done else 'NON'}\n"
                    f"Log: data/output/notifications.log\n"
                ),
            )

        return {
            "target_sent": target_sent,
            "total_sent": total_sent,
            "done": done,
            "rounds": rounds,
            "results": all_results[-50:],
            "notifications_log": str(NOTIFY_LOG),
            "message": (
                f"✅ {total_sent}/{target_sent} emails envoyés."
                if done
                else f"⚠️ Stoppé à {total_sent}/{target_sent} — relancer ou enrichir hr_emails."
            ),
        }
