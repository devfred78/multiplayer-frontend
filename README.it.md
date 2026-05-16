**English** | [Español](README.es.md) | [Français](README.fr.md) | **Italiano** | [Deutsch](README.de.md)

# Multiplayer Frontend (Italiano)

Interfaccia web per accedere a un server creato dalla libreria `multiplayer`.

## Installazione

### Utilizzando uv (raccomandato)

#### Modalità Sviluppo (Locale)
Per installare il progetto e la libreria `multiplayer` in modalità editabile dalla cartella superiore:
```bash
uv sync
```

#### Modalità Produzione (GitHub)
Per forzare l'installazione della versione di produzione da GitHub (ignorando la sorgente locale):
```bash
uv sync --no-dev --no-sources
```

### Senza uv (pip)
```bash
pip install -e .
pip install -e ../multiplayer # o tramite git per la produzione
```

## Avvio dell'applicazione
```bash
streamlit run src/multiplayer_frontend/app.py
```

## Avvio simultaneo di server e frontend
Per lanciare contemporaneamente il server multiplayer e l'interfaccia web:
```bash
uv run python scripts/run-all.py
```
È inoltre possibile specificare l'host, la porta e la password del server:
```bash
uv run python scripts/run-all.py --host 0.0.0.0 --port 12345 --password segreto
```

## Esecuzione dei test
```bash
uv run pytest
```

## Validazione del progetto
Per eseguire sia il linting (ruff) che i test:
```bash
uv run python scripts/check-project.py
```

L'applicazione frontend ora integra la libreria `multiplayer` per comunicare con un server attivo. Supporta:
- Connessione automatica al server tramite `GameClient` (con password opzionale).
- Accesso all'account persistente (Nome utente/Password).
- Accesso amministratore tramite `ServerAdmin` per visualizzare la configurazione del server.
- Elenco in tempo reale delle partite attive.
- Creazione di account giocatore persistenti.
- Licenza MIT.
