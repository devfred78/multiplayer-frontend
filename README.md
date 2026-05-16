**English** | [Español](README.es.md) | [Français](README.fr.md) | [Italiano](README.it.md) | [Deutsch](README.de.md)

# Multiplayer Frontend

Web interface to access a server created by the `multiplayer` library.

## Installation

### Using uv (recommended)

#### Development Mode (Local)
To install the project and the `multiplayer` library in editable mode from the parent directory:
```bash
uv sync
```

#### Production Mode (GitHub)
To force the installation of the production version from GitHub (ignoring the local source):
```bash
uv sync --no-dev --no-sources
```

### Without uv (pip)
```bash
pip install -e .
pip install -e ../multiplayer # or via git for production
```

## Running the application
```bash
streamlit run src/multiplayer_frontend/app.py
```

## Run both server and frontend
To launch both the multiplayer server and the frontend interface at once:
```bash
uv run python scripts/run-all.py
```
You can also specify the server host, port and password:
```bash
uv run python scripts/run-all.py --host 0.0.0.0 --port 12345 --password mysecret
```

## Running tests
```bash
uv run pytest
```

## Project validation
To run both linting (ruff) and tests:
```bash
uv run python scripts/check-project.py
```

The frontend application now integrates the `multiplayer` library to communicate with a running server. It supports:
- Automatic server connection using `GameClient` (with optional password).
- Persistent account login (Username/Password).
- Administrator access using `ServerAdmin` to view server configuration.
- Real-time listing of active games.
- Persistent player account creation.
- MIT License.
