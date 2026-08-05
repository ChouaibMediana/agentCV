# Intégration n8n — branche Karim (France iOS / banques)

## Accès

http://localhost:5679

## Workflow (tout branché)

Fichier : `n8n/workflows/agentcv-all-in-one.json`

### Execute manually
1. **Objectif = 20 emails**
2. **`POST /webhooks/blast-until`** — boucle qui **ne s'arrête pas** tant que 20 emails ne sont pas envoyés :
   - scrape offres France iOS/banque
   - découvre emails RH (banques prioritaires)
   - envoie candidatures
   - **te notifie à chaque envoi** sur `abdomediana@gmail.com`
   - recommence (nouveaux emails/offres) jusqu'à 20
3. Branche **SUCCÈS** ou **PARTIEL** (message)
4. Inbox Monitor
5. Message final

### Cron 08:00
- Même boucle 20 emails + notifications

## Notifications

- Email à Karim (`abdomediana@gmail.com`) à chaque envoi + démarrage + fin
- Log fichier : `data/output/notifications.log`

## Import

1. http://localhost:5679  
2. Import `agentcv-all-in-one.json` (écraser l’ancien)  
3. **Execute**  

Secret : `X-N8N-Secret: change-me-n8n-secret`

Timeout workflow : jusqu'à 1h (boucle longue).
