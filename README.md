# Multiplayer Frontend

Interface web pour accéder à un serveur créé par la bibliothèque `multiplayer`.

## Installation

### 1. Prérequis
Python 3.12 ou supérieur.

### 2. Installation des dépendances du projet
```bash
pip install -e .
```

### 3. Installation de la bibliothèque `multiplayer`

Selon votre environnement :

#### Mode Développement (Local)
Si vous travaillez sur la bibliothèque localement dans le dossier parent :
```bash
pip install -e ../multiplayer
```

#### Mode Production (GitHub)
Pour utiliser la version officielle étiquetée `1.0.0` :
```bash
pip install git+https://github.com/devfred78/multiplayer.git@1.0.0
```

## Lancement de l'application
```bash
streamlit run src/multiplayer_frontend/app.py
```
