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

## Lancer le serveur et le frontend
Pour lancer simultanément le serveur multijoueur et l'interface frontend :
```bash
uv run python scripts/run-all.py
```

## Lancement des tests
```bash
uv run pytest
```

## Validation du projet
Pour lancer à la fois le linting (ruff) et les tests :
```bash
uv run python scripts/check-project.py
```

L'application frontend intègre désormais la bibliothèque `multiplayer` pour communiquer avec un serveur en cours d'exécution. Elle prend en charge :
- Connexion automatique au serveur via `GameClient`.
- Accès administrateur via `ServerAdmin` pour visualiser la configuration du serveur.
- Liste en temps réel des parties actives.
- Création de comptes de joueurs persistants.
- Licence MIT.

---

*Disponible en d'autres langues : [English (Anglais)](README.md), [Español (Espagnol)](README.es.md)*
