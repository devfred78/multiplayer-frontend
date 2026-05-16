# Frontend Multiplayer

Interface web pour accéder à un serveur créé par la bibliothèque `multiplayer`.

## Installation

### Utilisation de uv (recommandé)

#### Mode Développement (Local)
Pour installer le projet et la bibliothèque `multiplayer` en mode éditable depuis le répertoire parent :
```bash
uv sync
```

#### Mode Production (GitHub)
Pour forcer l'installation de la version de production depuis GitHub (en ignorant la source locale) :
```bash
uv sync --no-dev --no-sources
```

### Sans uv (pip)
```bash
pip install -e .
pip install -e ../multiplayer # ou via git pour la production
```

## Lancement de l'application
```bash
streamlit run src/multiplayer_frontend/app.py
```

## Lancement des tests
```bash
uv run pytest
```

---

*Disponible en d'autres langues : [English (Anglais)](README.md), [Español (Espagnol)](README.es.md)*
