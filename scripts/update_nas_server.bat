@echo off
setlocal EnableExtensions

rem ---------------------------------------------------------------------------
rem update_nas_server.bat
rem ---------------------------------------------------------------------------
rem Purpose
rem   Local Windows launcher for the Synology NAS multiplayer-frontend update
rem   workflow. This script runs the Python helper "update_nas_server.py"
rem   through "uv" and forwards command-line options to it.
rem
rem What it does
rem   1. Resolves the directory that contains this .bat file so it can be run
rem      from any working directory (for example from the repository root or
rem      directly from the scripts/ folder).
rem   2. Runs:
rem        uv run --with paramiko python update_nas_server.py <forwarded args>
rem      "uv run --with paramiko" ensures the "paramiko" dependency is
rem      available in an isolated environment without permanently adding it to
rem      the project's runtime dependencies.
rem   3. Exits with the same exit code as the Python script.
rem
rem What the Python script does (summary)
rem   - Reads NAS connection settings from a private local JSON config file
rem     (Synology URL/host, SSH port, admin account, password). The real
rem     config file is intended to stay local and must never be committed or
rem     pushed (scripts/nas_config.json is ignored by git).
rem   - Connects to the Synology NAS over SSH.
rem   - Detects the Docker binary on the NAS and targets ONLY the local Docker
rem     container named "multiplayer-frontend" (exact name match). It never
rem     selects another container automatically and never touches
rem     "multiplayer-server".
rem   - Inspects that container to capture its runtime settings (name, image,
rem     bind mounts/volumes, published ports, restart policy, env vars,
rem     command, etc.).
rem   - Pulls the latest version of the multiplayer-frontend image.
rem   - Stops and removes the "multiplayer-frontend" container, then recreates
rem     it with the same settings so NAS-mounted data folders (for example
rem     /data bind mounts) are preserved.
rem
rem Accepted options (forwarded to update_nas_server.py)
rem   --config <path>   Path to the private JSON config file.
rem                     Default: scripts/nas_config.json (next to the Python
rem                     script).
rem   --yes             Skip the interactive confirmation prompt before the
rem                     update is applied.
rem
rem   Any other arguments are also forwarded as-is to the Python script.
rem
rem Prerequisites
rem   - Windows with "uv" installed and available on PATH.
rem   - Network access to the Synology NAS over SSH.
rem   - A private config file created from scripts/nas_config.example.json.
rem
rem Usage examples
rem   scripts\update_nas_server.bat
rem   scripts\update_nas_server.bat --yes
rem   scripts\update_nas_server.bat --config C:\path\to\nas_config.json
rem   scripts\update_nas_server.bat --config C:\path\to\nas_config.json --yes
rem
rem Notes
rem   - This script is intended for LOCAL use only. Do not run it in CI.
rem   - The private config contains credentials; keep it out of source control.
rem   - The update recreates the Docker container but keeps host-mounted NAS
rem     folders intact (data is not deleted by "docker rm").
rem   - Only the "multiplayer-frontend" container is updated; "multiplayer-server"
rem     is never touched.
rem ---------------------------------------------------------------------------

set "SCRIPT_DIR=%~dp0"
set "PY_SCRIPT=%SCRIPT_DIR%update_nas_server.py"

if not exist "%PY_SCRIPT%" (
    echo Error: Python script not found: "%PY_SCRIPT%"
    exit /b 1
)

where uv >nul 2>nul
if errorlevel 1 (
    echo Error: "uv" was not found on PATH. Install uv first: https://docs.astral.sh/uv/
    exit /b 1
)

uv run --with paramiko python "%PY_SCRIPT%" %*
exit /b %ERRORLEVEL%
