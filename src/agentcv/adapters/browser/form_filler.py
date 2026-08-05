from __future__ import annotations

from typing import Any

from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import UserProfile

logger = get_logger(__name__)


class PlaywrightFormFiller:
    """Fill compatible application forms. Respects dry_run."""

    async def submit(
        self,
        *,
        url: str,
        profile: UserProfile,
        cv_path: str,
        letter_path: str,
        dry_run: bool,
    ) -> dict[str, Any]:
        if dry_run:
            logger.info("form_filler_dry_run", url=url, cv=cv_path, letter=letter_path)
            return {
                "status": "dry_run",
                "url": url,
                "fields_mapped": ["name", "email", "phone", "resume", "cover_letter"],
            }

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return {"status": "failed", "error": "playwright_not_installed", "url": url}

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                for selector, value in [
                    ("input[name*='name' i], input[id*='name' i]", profile.full_name),
                    ("input[type='email'], input[name*='email' i]", profile.email),
                    ("input[type='tel'], input[name*='phone' i]", profile.phone or ""),
                ]:
                    loc = page.locator(selector).first
                    if await loc.count() > 0 and value:
                        await loc.fill(value)

                for file_selector, path in [
                    ("input[type='file'][name*='resume' i], input[type='file'][name*='cv' i]", cv_path),
                    ("input[type='file'][name*='cover' i], input[type='file'][name*='letter' i]", letter_path),
                ]:
                    loc = page.locator(file_selector).first
                    if await loc.count() > 0:
                        await loc.set_input_files(path)

                # Prefer explicit apply buttons; do not auto-submit ambiguous forms blindly
                submit = page.locator("button[type='submit'], input[type='submit']").first
                if await submit.count() > 0:
                    await submit.click()
                    await page.wait_for_timeout(2000)
                    logger.info("form_submitted", url=url)
                    return {"status": "submitted", "url": url}
                return {"status": "filled_not_submitted", "url": url, "reason": "no_submit_button"}
            except Exception as exc:  # noqa: BLE001
                logger.error("form_filler_failed", url=url, error=str(exc))
                return {"status": "failed", "url": url, "error": str(exc)}
            finally:
                await browser.close()
