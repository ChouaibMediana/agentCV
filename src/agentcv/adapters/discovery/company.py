from __future__ import annotations

from agentcv.domain.entities.models import Company
from agentcv.domain.value_objects.enums import CompanySector

SECTORS = [s.value for s in CompanySector]

COUNTRIES = [
    "Maroc",
    "France",
    "Belgique",
    "Suisse",
    "Canada",
    "Allemagne",
    "Espagne",
    "Royaume-Uni",
    "États-Unis",
]

# Seed directory of real tech companies by sector/country for discovery bootstrap.
# Enrichment then crawls public pages for careers/contact URLs.
SEED_COMPANIES: list[dict] = [
    {
        "name": "Hugging Face",
        "website": "https://huggingface.co",
        "careers_url": "https://huggingface.co/jobs",
        "contact_url": "https://huggingface.co/support",
        "country": "États-Unis",
        "location": "New York / Paris",
        "sector": CompanySector.AI.value,
        "size": "501-1000",
        "tech_stack": ["Python", "PyTorch", "Transformers", "Rust"],
    },
    {
        "name": "Mistral AI",
        "website": "https://mistral.ai",
        "careers_url": "https://mistral.ai/careers",
        "contact_url": "https://mistral.ai/contact",
        "country": "France",
        "location": "Paris",
        "sector": CompanySector.LLM.value,
        "size": "51-200",
        "tech_stack": ["Python", "CUDA", "LLM"],
    },
    {
        "name": "Dataiku",
        "website": "https://www.dataiku.com",
        "careers_url": "https://www.dataiku.com/careers/",
        "contact_url": "https://www.dataiku.com/contact/",
        "country": "France",
        "location": "Paris",
        "sector": CompanySector.DATA_SCIENCE.value,
        "size": "1001-5000",
        "tech_stack": ["Python", "Spark", "SQL"],
    },
    {
        "name": "Inwi",
        "website": "https://www.inwi.ma",
        "careers_url": "https://careers.inwi.ma",
        "contact_url": "https://www.inwi.ma/particuliers/contact",
        "country": "Maroc",
        "location": "Casablanca",
        "sector": CompanySector.CLOUD.value,
        "size": "1001-5000",
        "tech_stack": ["Java", "Cloud", "Telecom"],
    },
    {
        "name": "OCP Group",
        "website": "https://www.ocpgroup.ma",
        "careers_url": "https://www.ocpgroup.ma/fr/carriere",
        "contact_url": "https://www.ocpgroup.ma/fr/contact",
        "country": "Maroc",
        "location": "Casablanca",
        "sector": CompanySector.SOFTWARE.value,
        "size": "10000+",
        "tech_stack": ["Data", "IoT", "Cloud"],
    },
    {
        "name": "DeepMind",
        "website": "https://deepmind.google",
        "careers_url": "https://deepmind.google/careers/",
        "contact_url": "https://deepmind.google/contact/",
        "country": "Royaume-Uni",
        "location": "London",
        "sector": CompanySector.DEEP_LEARNING.value,
        "size": "1001-5000",
        "tech_stack": ["Python", "JAX", "TensorFlow"],
    },
    {
        "name": "Element AI / ServiceNow",
        "website": "https://www.servicenow.com",
        "careers_url": "https://www.servicenow.com/careers.html",
        "contact_url": "https://www.servicenow.com/contact-us.html",
        "country": "Canada",
        "location": "Montreal",
        "sector": CompanySector.AI.value,
        "size": "10000+",
        "tech_stack": ["AI", "SaaS", "Cloud"],
    },
    {
        "name": "EPFL Innovation Park startups hub",
        "website": "https://epfl-innovationpark.ch",
        "careers_url": "https://epfl-innovationpark.ch",
        "contact_url": "https://epfl-innovationpark.ch/contact/",
        "country": "Suisse",
        "location": "Lausanne",
        "sector": CompanySector.STARTUP.value,
        "size": "11-50",
        "tech_stack": ["Deep Tech"],
    },
    {
        "name": "SAP",
        "website": "https://www.sap.com",
        "careers_url": "https://jobs.sap.com",
        "contact_url": "https://www.sap.com/about/contact.html",
        "country": "Allemagne",
        "location": "Walldorf",
        "sector": CompanySector.SAAS.value,
        "size": "10000+",
        "tech_stack": ["ABAP", "Cloud", "Java"],
    },
    {
        "name": "BBVA AI Factory",
        "website": "https://www.bbva.com",
        "careers_url": "https://www.bbva.com/en/employment/",
        "contact_url": "https://www.bbva.com/en/contact/",
        "country": "Espagne",
        "location": "Madrid",
        "sector": CompanySector.FINTECH.value,
        "size": "10000+",
        "tech_stack": ["Python", "ML", "Banking"],
    },
    {
        "name": "Darktrace",
        "website": "https://darktrace.com",
        "careers_url": "https://darktrace.com/careers",
        "contact_url": "https://darktrace.com/contact-us",
        "country": "Royaume-Uni",
        "location": "Cambridge",
        "sector": CompanySector.CYBERSECURITY.value,
        "size": "1001-5000",
        "tech_stack": ["Cybersecurity", "AI", "Python"],
    },
    {
        "name": "Doctolib",
        "website": "https://www.doctolib.fr",
        "careers_url": "https://careers.doctolib.com",
        "contact_url": "https://www.doctolib.fr/contact",
        "country": "France",
        "location": "Paris",
        "sector": CompanySector.HEALTHTECH.value,
        "size": "1001-5000",
        "tech_stack": ["Ruby", "React", "Kotlin"],
    },
    {
        "name": "OpenClassrooms",
        "website": "https://openclassrooms.com",
        "careers_url": "https://openclassrooms.com/fr/jobs",
        "contact_url": "https://openclassrooms.com/fr/contact",
        "country": "France",
        "location": "Paris",
        "sector": CompanySector.EDTECH.value,
        "size": "201-500",
        "tech_stack": ["Rails", "React", "EdTech"],
    },
    {
        "name": "n8n",
        "website": "https://n8n.io",
        "careers_url": "https://n8n.io/careers/",
        "contact_url": "https://n8n.io/contact/",
        "country": "Allemagne",
        "location": "Berlin",
        "sector": CompanySector.DEVOPS.value,
        "size": "51-200",
        "tech_stack": ["TypeScript", "Node.js", "Automation"],
    },
    {
        "name": "RoboSense Europe",
        "website": "https://www.robosense.ai",
        "careers_url": "https://www.robosense.ai/career",
        "contact_url": "https://www.robosense.ai/contact",
        "country": "Belgique",
        "location": "Brussels",
        "sector": CompanySector.ROBOTICS.value,
        "size": "501-1000",
        "tech_stack": ["C++", "ROS", "Computer Vision"],
    },
]


class CompanyDiscoveryAgent:
    """Discover companies in AI/tech sectors across target countries."""

    def __init__(self, seeds: list[dict] | None = None) -> None:
        self.seeds = seeds or SEED_COMPANIES

    async def discover(
        self, sectors: list[str], countries: list[str], limit: int = 50
    ) -> list[Company]:
        sector_set = {s.lower() for s in sectors} if sectors else set()
        country_set = {c.lower() for c in countries} if countries else set()
        results: list[Company] = []
        for seed in self.seeds:
            if sector_set and seed["sector"].lower() not in sector_set:
                # fuzzy: allow substring match
                if not any(s in seed["sector"].lower() for s in sector_set):
                    continue
            if country_set and seed["country"].lower() not in country_set:
                continue
            results.append(
                Company(
                    name=seed["name"],
                    website=seed.get("website"),
                    careers_url=seed.get("careers_url"),
                    contact_url=seed.get("contact_url"),
                    location=seed.get("location"),
                    country=seed.get("country"),
                    sector=seed.get("sector"),
                    size=seed.get("size"),
                    tech_stack=seed.get("tech_stack") or [],
                    raw={"seed": True},
                )
            )
            if len(results) >= limit:
                break
        # If filters too strict, return unfiltered seeds up to limit
        if not results:
            for seed in self.seeds[:limit]:
                results.append(
                    Company(
                        name=seed["name"],
                        website=seed.get("website"),
                        careers_url=seed.get("careers_url"),
                        contact_url=seed.get("contact_url"),
                        location=seed.get("location"),
                        country=seed.get("country"),
                        sector=seed.get("sector"),
                        size=seed.get("size"),
                        tech_stack=seed.get("tech_stack") or [],
                        raw={"seed": True},
                    )
                )
        return results
