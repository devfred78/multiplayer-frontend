[English](README.md) | [Español](README.es.md) | [Français](README.fr.md) | [Italiano](README.it.md) | **Deutsch**

# Multiplayer Frontend (Deutsch)

Webinterface für den Zugriff auf einen Server, der mit der Bibliothek `multiplayer` erstellt wurde.

## Installation

### Mit uv (empfohlen)

#### Entwicklungsmodus (Lokal)
Um das Projekt und die `multiplayer`-Bibliothek im editierbaren Modus aus dem übergeordneten Verzeichnis zu installieren:
```bash
uv sync
```

#### Produktionsmodus (GitHub)
Um die Installation der Produktionsversion von GitHub zu erzwingen (lokale Quelle ignorieren):
```bash
uv sync --no-dev --no-sources
```

### Ohne uv (pip)
```bash
pip install -e .
pip install -e ../multiplayer # oder via git für die Produktion
```

## Anwendung starten
```bash
streamlit run src/multiplayer_frontend/app.py
```

## Server und Frontend gleichzeitig starten
So starten Sie sowohl den Multiplayer-Server als auch das Webinterface gleichzeitig:
```bash
uv run python scripts/run-all.py
```
Sie können auch den Server-Host, den Port und das Passwort angeben:
```bash
uv run python scripts/run-all.py --host 0.0.0.0 --port 12345 --password meingeheimnis
```

## Tests ausführen
```bash
uv run pytest
```

## Projektvalidierung
So führen Sie sowohl Linting (Ruff) als auch Tests aus:
```bash
uv run python scripts/check-project.py
```

Die Frontend-Anwendung integriert nun die Bibliothek `multiplayer`, um mit einem laufenden Server zu kommunizieren. Sie unterstützt:
- Automatische Serververbindung mit `GameClient` (mit optionalem Passwort).
- Anmeldung mit dauerhaftem Konto (Benutzername/Passwort).
- Administratorzugriff mit `ServerAdmin` zur Anzeige der Serverkonfiguration.
- Echtzeit-Auflistung aktiver Spiele.
- Erstellung dauerhafter Spielerkonten.
- MIT-Lizenz.
