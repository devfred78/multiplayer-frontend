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

## Ejecutar servidor y frontend
Para iniciar simultáneamente el servidor multijugador y la interfaz frontend:
```bash
uv run python scripts/run-all.py
```
También puede especificar el host, el puerto y la contraseña del servidor:
```bash
uv run python scripts/run-all.py --host 0.0.0.0 --port 12345 --password mysecret
```

## Ejecución de las pruebas
```bash
uv run pytest
```

## Validación del proyecto
Para ejecutar tanto el linting (ruff) como las pruebas:
```bash
uv run python scripts/check-project.py
```

La aplicación frontend ahora integra la biblioteca `multiplayer` para comunicarse con un servidor en ejecución. Soporta:
- Conexión automática al servidor usando `GameClient` (con contraseña opcional).
- Inicio de sesión en cuenta persistente (Nombre de usuario/Contraseña).
- Acceso de administrador usando `ServerAdmin` para ver la configuración del servidor.
- Listado en tiempo real de partidas activas.
- Creación de cuentas de jugador persistentes.
- Licencia MIT.

---

*Disponible en otros idiomas: [English (Inglés)](README.md), [Français (Francés)](README.fr.md)*
