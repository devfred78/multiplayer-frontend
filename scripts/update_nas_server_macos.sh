#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# update_nas_server_macos.sh
# ---------------------------------------------------------------------------
# Purpose
#   Local macOS launcher for the Synology NAS multiplayer-frontend update
#   workflow. This script runs the Python helper "update_nas_server.py"
#   through "uv" and forwards command-line options to it.
#
# What it does
#   1. Resolves the directory that contains this script so it can be run from
#      any working directory.
#   2. Runs:
#        uv run --with paramiko python update_nas_server.py <forwarded args>
#      "uv run --with paramiko" ensures the "paramiko" dependency is available
#      in an isolated environment without permanently adding it to the
#      project's runtime dependencies.
#   3. Exits with the same exit code as the Python script.
#
# What the Python script does (summary)
#   - Reads NAS connection settings from a private local JSON config file
#     (Synology URL/host, SSH port, admin account, password). The real config
#     file is intended to stay local and must never be committed or pushed
#     (scripts/nas_config.json is ignored by git).
#   - Connects to the Synology NAS over SSH.
#   - Detects the Docker binary on the NAS and targets ONLY the local Docker
#     container named "multiplayer-frontend" (exact name match). It never
#     selects another container automatically and never touches
#     "multiplayer-server".
#   - Inspects that container to capture its runtime settings (name, image,
#     bind mounts/volumes, published ports, restart policy, env vars,
#     command, etc.).
#   - Pulls the latest version of the multiplayer-frontend image.
#   - Stops and removes the "multiplayer-frontend" container, then recreates
#     it with the same settings so NAS-mounted data folders (for example
#     /data bind mounts) are preserved.
#
# Accepted options (forwarded to update_nas_server.py)
#   --config <path>   Path to the private JSON config file.
#                     Default: scripts/nas_config.json (next to the Python
#                     script).
#   --yes             Skip the interactive confirmation prompt before the
#                     update is applied.
#
#   Any other arguments are also forwarded as-is to the Python script.
#
# Prerequisites
#   - macOS with "uv" installed and available on PATH.
#   - Network access to the Synology NAS over SSH.
#   - A private config file created from scripts/nas_config.example.json.
#
# Usage examples
#   ./scripts/update_nas_server_macos.sh
#   ./scripts/update_nas_server_macos.sh --yes
#   ./scripts/update_nas_server_macos.sh --config /path/to/nas_config.json
#   ./scripts/update_nas_server_macos.sh --config /path/to/nas_config.json --yes
#
# Notes
#   - This script is intended for LOCAL use only. Do not run it in CI.
#   - The private config contains credentials; keep it out of source control.
#   - The update recreates the Docker container but keeps host-mounted NAS
#     folders intact (data is not deleted by "docker rm").
#   - Only the "multiplayer-frontend" container is updated; "multiplayer-server"
#     is never touched.
# ---------------------------------------------------------------------------

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PY_SCRIPT="${SCRIPT_DIR}/update_nas_server.py"

if [[ ! -f "${PY_SCRIPT}" ]]; then
  echo "Error: Python script not found: ${PY_SCRIPT}" >&2
  exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
  echo 'Error: "uv" was not found on PATH. Install uv first: https://docs.astral.sh/uv/' >&2
  exit 1
fi

exec uv run --with paramiko python "${PY_SCRIPT}" "$@"
