# AgentCV — AI Autonomous Job Application Agent (v2)

Agent Python 3.12 (Docker) / 3.11+ (local) pour rechercher des offres, analyser avec un LLM, adapter le CV, générer une lettre, produire des PDF et envoyer des candidatures (dry-run par défaut), avec orchestration **LangGraph**, workers **APScheduler** et workflows **n8n**.

## Stack

FastAPI · Playwright · BeautifulSoup · PostgreSQL/pgvector · Redis · LangGraph · OpenAI · Docker Compose · APScheduler · SMTP/IMAP · Jinja2 · WeasyPrint · PyMuPDF · n8n

## Démarrage rapide

```bash
cp .env.example .env
# renseigner OPENAI_API_KEY (optionnel en mode heuristique)

docker compose up --build
```

Services :

| Service   | URL                    |
|-----------|------------------------|
| API       | http://localhost:8000  |
| Dashboard | http://localhost:8000/ |
| Docs OpenAPI | http://localhost:8000/docs |
| MailHog   | http://localhost:8025  |
| n8n       | http://localhost:5678  |

### Local sans Docker

```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -e ".[dev]"
uvicorn agentcv.api.main:app --reload
pytest
```

## Sécurité d'envoi

- `DRY_RUN=true` par défaut
- Envoi réel uniquement si `AUTO_APPLY_ENABLED=true` **et** `DRY_RUN=false`
- Seuil de matching : `MATCH_THRESHOLD=0.80`
- Quota journalier : `DAILY_APPLY_QUOTA`

## Profil

Éditer :

- `data/profile/profile.yaml`
- `data/profile/cv.md`
- `data/profile/CV_Abdelkarim_Mediana.pdf`

Branche **karim** : scraping et emails ciblés **France** (freelance / sur site), profil Abdelkarim Mediana (iOS).

Chaque exécution n8n appelle `POST /webhooks/run-cycle` : rotation des recherches, nouvelles offres, nouveaux emails (append `data/hr_emails.yaml`), adaptation CV.

## Endpoints utiles

- `POST /api/jobs/search`
- `POST /api/pipeline/run`
- `POST /api/companies/discover`
- `GET /api/dashboard/metrics`
- Webhooks n8n sous `/webhooks/*` (header `X-N8N-Secret`)

## Documentation

- [Architecture](docs/architecture.md)
- [Connecteurs](docs/connectors.md)
- [n8n](docs/n8n.md)

## Licence

Usage personnel / expérimental. Respectez les CGU des sites scrapés et n'envoyez jamais de candidatures non sollicitées massives.
