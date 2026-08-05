from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

from agentcv.config.logging import get_logger
from agentcv.domain.entities.models import Company, PublicEmail
from agentcv.domain.value_objects.enums import EmailType

logger = get_logger(__name__)

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

ALLOWED_PATH_KEYWORDS = (
    "contact",
    "careers",
    "jobs",
    "recruitment",
    "about",
    "team",
    "press",
    "carriere",
    "carrieres",
    "emploi",
    "recrutement",
    "equipe",
    "a-propos",
    "talent",
    "nous-rejoindre",
    "join",
    "banque",
    "banking",
)

PRIORITY_PREFIXES = (
    ("careers@", EmailType.CAREERS),
    ("jobs@", EmailType.JOBS),
    ("recruitment@", EmailType.RECRUITMENT),
    ("hr@", EmailType.HR),
    ("talent@", EmailType.TALENT),
    ("contact@", EmailType.CONTACT),
)

SKIP_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".css", ".js", ".webp")


def classify_email(address: str) -> EmailType:
    local = address.lower().split("@", 1)[0] + "@"
    for prefix, etype in PRIORITY_PREFIXES:
        if local.startswith(prefix):
            return etype
    return EmailType.OTHER


def is_allowed_page(url: str, company: Company) -> bool:
    path = urlparse(url).path.lower()
    if any(path.endswith(ext) for ext in SKIP_EXTENSIONS):
        return False
    if company.careers_url and url.rstrip("/") == company.careers_url.rstrip("/"):
        return True
    if company.contact_url and url.rstrip("/") == company.contact_url.rstrip("/"):
        return True
    return any(kw in path for kw in ALLOWED_PATH_KEYWORDS)


class EmailDiscoveryAgent:
    """Extract ONLY publicly listed emails from Contact/Careers/Jobs/... pages.

    Never invents or guesses email addresses.
    """

    def __init__(self, client=None, max_pages: int = 8) -> None:
        self._client = client
        self.max_pages = max_pages

    async def _get_client(self):
        if self._client is not None:
            return self._client
        import httpx

        return httpx.AsyncClient(
            timeout=20.0,
            headers={"User-Agent": "Mozilla/5.0 (compatible; agentcv-email-discovery/2.0)"},
            follow_redirects=True,
        )

    def _seed_urls(self, company: Company) -> list[str]:
        urls: list[str] = []
        for u in (company.careers_url, company.contact_url, company.website):
            if u:
                urls.append(u)
        if company.website:
            base = company.website.rstrip("/")
            for path in (
                "/contact",
                "/careers",
                "/jobs",
                "/about",
                "/team",
                "/press",
                "/recruitment",
                "/about-us",
                "/fr/contact",
                "/fr/carrieres",
                "/nous-rejoindre",
                "/career",
                "/talents",
                "/recrutement",
                "/fr/recrutement",
                "/fr/nous-contacter",
                "/particuliers/recrutement",
                "/particuliers/contact",
                "/fr/banques/particuliers/recrutement.html",
                "/le-groupe/carrieres",
                "/le-groupe/contacts",
                "/en/careers",
                "/en/contact",
                "/fr/careers",
                "/fr/jobs",
            ):
                urls.append(base + path)
        # dedupe preserve order
        seen: set[str] = set()
        ordered: list[str] = []
        for u in urls:
            if u not in seen:
                seen.add(u)
                ordered.append(u)
        return ordered

    @retry(wait=wait_exponential(multiplier=1, min=1, max=6), stop=stop_after_attempt(2))
    async def _fetch(self, client, url: str) -> str | None:
        try:
            response = await client.get(url)
            if response.status_code != 200:
                return None
            ctype = response.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype:
                return None
            return response.text
        except Exception as exc:  # noqa: BLE001
            logger.debug("email_discovery_fetch_failed", url=url, error=str(exc))
            return None

    def _extract_emails(self, html: str, source_url: str, company: Company) -> list[PublicEmail]:
        found: list[PublicEmail] = []
        seen: set[str] = set()
        # mailto links first
        soup = BeautifulSoup(html, "lxml")
        for a in soup.select('a[href^="mailto:"]'):
            href = a.get("href", "")
            addr = href.replace("mailto:", "").split("?")[0].strip().lower()
            if addr and addr not in seen and EMAIL_RE.fullmatch(addr):
                seen.add(addr)
                found.append(
                    PublicEmail(
                        email=addr,
                        source_url=source_url,
                        email_type=classify_email(addr),
                        company_id=company.id,
                        discovered_at=datetime.utcnow(),
                    )
                )
        for match in EMAIL_RE.findall(html):
            addr = match.lower()
            if addr in seen:
                continue
            if any(addr.endswith(ext) for ext in SKIP_EXTENSIONS):
                continue
            # skip common false positives
            if any(x in addr for x in ("example.com", "sentry.", "webpack", "wixpress")):
                continue
            seen.add(addr)
            found.append(
                PublicEmail(
                    email=addr,
                    source_url=source_url,
                    email_type=classify_email(addr),
                    company_id=company.id,
                    discovered_at=datetime.utcnow(),
                )
            )
        return found

    def _discover_links(self, html: str, base_url: str, company: Company) -> list[str]:
        soup = BeautifulSoup(html, "lxml")
        links: list[str] = []
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            full = urljoin(base_url, href)
            if urlparse(full).scheme not in ("http", "https"):
                continue
            if company.website:
                base_host = urlparse(company.website).netloc
                if base_host and urlparse(full).netloc and urlparse(full).netloc != base_host:
                    continue
            if is_allowed_page(full, company):
                links.append(full)
        return links

    async def discover(self, company: Company) -> list[PublicEmail]:
        client = await self._get_client()
        owns = self._client is None
        collected: list[PublicEmail] = []
        seen_emails: set[str] = set()
        visited: set[str] = set()
        try:
            queue = self._seed_urls(company)
            while queue and len(visited) < self.max_pages:
                url = queue.pop(0)
                if url in visited:
                    continue
                if not is_allowed_page(url, company) and url not in (
                    company.website,
                    company.careers_url,
                    company.contact_url,
                ):
                    continue
                visited.add(url)
                html = await self._fetch(client, url)
                if not html:
                    continue
                for email in self._extract_emails(html, url, company):
                    if email.email not in seen_emails:
                        seen_emails.add(email.email)
                        collected.append(email)
                for link in self._discover_links(html, url, company):
                    if link not in visited and link not in queue:
                        queue.append(link)
        finally:
            if owns:
                await client.aclose()

        # Sort by priority
        priority = {t: i for i, (_, t) in enumerate(PRIORITY_PREFIXES)}
        collected.sort(key=lambda e: priority.get(e.email_type, 99))
        logger.info(
            "email_discovery_done",
            company=company.name,
            emails=len(collected),
            pages=len(visited),
        )
        return collected
