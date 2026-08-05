# Connecteurs d'offres

Tous les scrapers exposent :

```python
async def search(query: str, locations: list[str], limit: int = 50) -> list[JobOffer]
```

`JobOffer` standardisé : `source`, `external_id`, `title`, `company`, `url`, `location`, `description`, `contract_type`, `content_hash`, `raw`.

## Sources actives (HTTP / HTML)

| Source | Module | Notes |
|--------|--------|-------|
| RemoteOK | `remoteok.py` | API publique JSON |
| Greenhouse | `greenhouse.py` | Board API publique |
| Lever | `lever.py` | Postings API publique |
| SmartRecruiters | `smartrecruiters.py` | API postings |
| Emploi.ma | `emploi_ma.py` | HTML + BeautifulSoup |
| ReKrute | `rekrute.py` | HTML + BeautifulSoup |
| Welcome to the Jungle | `wttj.py` | HTML ; stub si bloqué |

## Sources credential / stub (ToS / anti-bot)

| Source | Variable `.env` | Comportement |
|--------|-----------------|--------------|
| LinkedIn | `LINKEDIN_EMAIL` | Stub documenté sans credentials |
| Indeed | `INDEED_API_KEY` | Stub / Publisher API |
| Glassdoor | `GLASSDOOR_API_KEY` | Stub |
| Wellfound | `WELLFOUND_API_KEY` | Stub |

Aucune stratégie de contournement anti-bot n'est implémentée volontairement.

## Extensibilité

1. Créer un module dans `adapters/scrapers/`
2. Implémenter `search(...)` + `make_offer(...)`
3. L'enregistrer dans `build_default_scrapers()`
