# Architecture

## Hexagonale

```
src/agentcv/
  domain/          # entités, value objects, ports, matching
  application/     # use cases + LangGraph
  adapters/        # scrapers, LLM, PDF, email, browser, persistence, discovery
  api/             # FastAPI + webhooks n8n + dashboard
  workers/         # APScheduler
  config/          # settings + JSON logs
```

Les use cases dépendent uniquement des ports. Les adapters implémentent l'I/O.

## Flux principal

1. Scrapers → `JobOffer` normalisé
2. Déduplication SHA-256 (`title|company|url|description`)
3. Analyse LLM → JSON (`JobAnalysis`)
4. Matching pondéré compétences / expérience / technologies
5. Gate `MATCH_THRESHOLD` (défaut 80 %)
6. CV optimizer + cover letter (no fabrication)
7. PDF WeasyPrint (+ validation PyMuPDF)
8. Canal email SMTP ou formulaire Playwright
9. Monitor IMAP + classification
10. Dashboard métriques

## Persistence

PostgreSQL + extension `vector` :

- `job_offers`, `companies`, `public_emails`
- `applications`, `email_logs`, `responses`
- `dedup_hashes`, `embeddings`

Redis :

- cache dédup
- quota journalier d'envoi

## Orchestration

- **LangGraph** : graphe `fetch_jobs → dedupe → process_offers`
- **APScheduler** : cron quotidien recherche / discovery / inbox
- **n8n** : workflows JSON versionnés appelant les webhooks FastAPI

## Logs

`structlog` en JSON (`level`, `timestamp`, event name).
