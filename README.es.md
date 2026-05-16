# Frontend Multiplayer

Interfaz web para acceder a un servidor creado por la biblioteca `multiplayer`.

## Instalación

### Usando uv (recomendado)

#### Modo de Desarrollo (Local)
Para instalar el proyecto y la biblioteca `multiplayer` en modo editable desde el directorio superior:
```bash
uv sync
```

#### Modo de Producción (GitHub)
Para forzar la instalación de la versión de producción desde GitHub (ignorando la fuente local):
```bash
uv sync --no-dev --no-sources
```

### Sin uv (pip)
```bash
pip install -e .
pip install -e ../multiplayer # o vía git para producción
```

## Ejecución de la aplicación
```bash
streamlit run src/multiplayer_frontend/app.py
```

## Ejecución de las pruebas
```bash
uv run pytest
```

---

*Disponible en otros idiomas: [English (Inglés)](README.md), [Français (Francés)](README.fr.md)*
