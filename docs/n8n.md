# Intégration n8n

## Accès

http://localhost:5679

## Workflow unique (rapide)

Fichier : `n8n/workflows/agentcv-all-in-one.json`

### Execute manually (rapide)
1. **HR Loop 20 emails** (pas de LLM)
2. Inbox Monitor

### Cron 07:00 (léger)
3. Job search **sans LLM** (`run_pipeline: false`, 3 offres/source)
4. Company discovery légère (sans crawl emails)

## Mode rapide API

Dans `.env` :
```
FAST_MODE=true
SKIP_LLM=true
MAX_OFFERS_TO_PROCESS=3
```

## Import

1. http://localhost:5679  
2. Import `agentcv-all-in-one.json` (écraser l’ancien)  
3. Execute  

Secret : `X-N8N-Secret: change-me-n8n-secret`
