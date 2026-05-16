# Multiplayer Frontend

Interface web pour accéder à un serveur créé par la bibliothèque `multiplayer`.

## Installation

### Avec uv (recommandé)

#### Mode Développement (Local)
Pour installer le projet et la bibliothèque `multiplayer` en mode éditable depuis le dossier parent :
```bash
uv sync --group dev
```

#### Mode Production
Pour installer la version de production (définie dans `pyproject.toml` ou via installation directe) :
```bash
uv pip install .
uv pip install git+https://github.com/devfred78/multiplayer.git@1.0.0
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
