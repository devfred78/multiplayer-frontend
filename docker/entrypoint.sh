#!/bin/sh
# Entrypoint of the multiplayer-frontend image.
#
# 1. Prepare the persistent directories and seed the default images.
# 2. Apply the SERVER_* environment variables to the server configuration
#    file, without touching the preferences or the user data files.
# 3. Start the embedded web server on all interfaces of the container.
#
# A former single `frontend.json` volume is migrated by the application on
# start-up: the missing files are filled from it and the original is archived.
set -eu

CONFIG_FILE="${MULTIPLAYER_FRONTEND_SERVER_CONFIG:-/data/frontend-server.json}"
SETTINGS_FILE="${MULTIPLAYER_FRONTEND_SETTINGS_CONFIG:-/data/frontend-settings.json}"
DATA_FILE="${MULTIPLAYER_FRONTEND_DATA_CONFIG:-/data/frontend-data.json}"
IMAGES_DIR="${MULTIPLAYER_FRONTEND_IMAGES:-/data/images}"
UI_PORT="${UI_PORT:-8080}"
LOG_LEVEL="${LOG_LEVEL:-INFO}"

export MULTIPLAYER_FRONTEND_SERVER_CONFIG="$CONFIG_FILE"
export MULTIPLAYER_FRONTEND_SETTINGS_CONFIG="$SETTINGS_FILE"
export MULTIPLAYER_FRONTEND_DATA_CONFIG="$DATA_FILE"
export MULTIPLAYER_FRONTEND_IMAGES="$IMAGES_DIR"
export UI_PORT LOG_LEVEL

mkdir -p "$(dirname "$CONFIG_FILE")" "$(dirname "$SETTINGS_FILE")" \
    "$(dirname "$DATA_FILE")" "$IMAGES_DIR"

# Refresh shipped images on every start so upgrades bring new assets, but keep
# user uploads (avatars/users) and temporary crop staging directories.
IMAGES_DIR="$IMAGES_DIR" python - <<'PY'
import os
import shutil
import sys
from pathlib import Path

source = Path("/app/images")
destination = Path(os.environ["IMAGES_DIR"])
staging_name = ".staging"


def ignore(directory: str, names: list[str]) -> set[str]:
    ignored = {name for name in names if name == staging_name}
    if Path(directory) == source / "avatars" and "users" in names:
        ignored.add("users")
    return ignored


try:
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True, ignore=ignore)
        shipped_users = source / "avatars" / "users"
        users_dir = destination / "avatars" / "users"
        if shipped_users.is_dir() and not users_dir.exists():
            shutil.copytree(
                shipped_users,
                users_dir,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(staging_name),
            )
except Exception as error:
    print(f"Warning: cannot seed images into {destination}: {error}", file=sys.stderr)
PY

# Python's ssl module honours SSL_CERT_FILE: this allows a private CA to be
# used for TLS connections to the multiplayer server without rebuilding the
# image or running the container as root.
if [ -n "${SERVER_CA_FILE:-}" ]; then
    export SSL_CERT_FILE="$SERVER_CA_FILE"
fi

CONFIG_FILE="$CONFIG_FILE" SETTINGS_FILE="$SETTINGS_FILE" python - <<'PY'
import json
import os
import sys
from pathlib import Path

path = Path(os.environ["CONFIG_FILE"])

if path.is_file():
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"Cannot read the configuration file {path}: {error}", file=sys.stderr)
        sys.exit(1)
    if not isinstance(content, dict):
        print(f"The configuration file {path} must contain a JSON object.", file=sys.stderr)
        sys.exit(1)
    data = content
else:
    data = {"version": 1}

server = data.get("server")
if not isinstance(server, dict):
    server = {}
    data["server"] = server


def supplied(name):
    """Return an environment value, ignoring unset and empty values."""
    value = os.environ.get(name)
    return value if value else None


changed = False

host = supplied("SERVER_HOST")
if host is not None:
    server["host"] = host
    changed = True

port = supplied("SERVER_PORT")
if port is not None:
    try:
        server["port"] = int(port)
    except ValueError:
        print(f"SERVER_PORT must be an integer, got {port!r}.", file=sys.stderr)
        sys.exit(1)
    changed = True

use_tls = supplied("SERVER_USE_TLS")
if use_tls is not None:
    lowered = use_tls.strip().lower()
    if lowered not in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
        print(
            f"SERVER_USE_TLS must be a boolean, got {use_tls!r}.",
            file=sys.stderr,
        )
        sys.exit(1)
    server["use_tls"] = lowered in {"1", "true", "yes", "on"}
    changed = True

# Unlike the other variables, an explicitly empty SERVER_PASSWORD means
# "no password": it clears a password remembered by a previous configuration.
password = os.environ.get("SERVER_PASSWORD")
if password is not None:
    server["password"] = password or None
    changed = True

name = supplied("SERVER_NAME")
if name is not None:
    server["name"] = name
    changed = True

if changed:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)

    # The variables describe the first profile, the one using the file above:
    # it becomes the profile used at start-up, as the variables take precedence
    # over the server last used from the interface.
    settings_path = Path(os.environ["SETTINGS_FILE"])
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        settings = None
    profiles = settings.get("profiles") if isinstance(settings, dict) else None
    if isinstance(profiles, dict):
        first = next(
            (
                identifier
                for identifier, entry in profiles.items()
                if isinstance(entry, dict) and not entry.get("directory")
            ),
            None,
        )
        if first is not None and settings.get("active_profile") != first:
            settings["active_profile"] = first
            temporary = settings_path.with_name(settings_path.name + ".tmp")
            temporary.write_text(
                json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, settings_path)
PY

exec multiplayer-frontend \
    --host 0.0.0.0 \
    --port "$UI_PORT" \
    --config "$CONFIG_FILE" \
    --images "$IMAGES_DIR" \
    --no-browser \
    --log-level "$LOG_LEVEL"
