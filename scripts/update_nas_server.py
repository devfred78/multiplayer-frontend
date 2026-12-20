"""Update the multiplayer-frontend container deployed on a Synology NAS over SSH.

This script is intended for LOCAL use only.
It reads connection information from a private (unversioned) config file,
connects to the NAS over SSH, then updates the local multiplayer-frontend
Docker container.

Important:
    - This script targets ONLY the 'multiplayer-frontend' container.
    - It never touches the 'multiplayer-server' container.

Prerequisites:
    pip install paramiko
    (or isolated run: uv run --with paramiko python scripts/update_nas_server.py)

Usage:
    python scripts/update_nas_server.py
    python scripts/update_nas_server.py --config path/to/nas_config.json
    python scripts/update_nas_server.py --yes

The private config file (default: scripts/nas_config.json) must contain the
fields: host, ssh_port, username, password.
A template is provided in scripts/nas_config.example.json.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from getpass import getpass
from pathlib import Path
from typing import Any

# Safety guard: this script contains local deployment logic and must not be used
# in CI.
if os.environ.get("CI"):
    print("Error: this script is intended for local use only.", file=sys.stderr)
    sys.exit(2)

try:
    import paramiko
except ImportError:  # pragma: no cover - optional local dependency
    print(
        "Error: the 'paramiko' module is required for this script.\n"
        "Install it locally with: pip install paramiko",
        file=sys.stderr,
    )
    sys.exit(2)

DEFAULT_CONFIG = Path(__file__).with_name("nas_config.json")
TARGET_CONTAINER = "multiplayer-frontend"
TARGET_IMAGE = "ghcr.io/devfred78/multiplayer-frontend:latest"
TARGET_NETWORK = "multiplayer-net"
FORBIDDEN_CONTAINERS = {"multiplayer-server"}


def load_config(path: Path) -> dict[str, Any]:
    """Load connection settings from a private JSON config file.

    Args:
        path: Path to the config file.

    Returns:
        Configuration dictionary.

    Raises:
        SystemExit: If the file is missing or invalid.
    """
    if not path.exists():
        print(
            f"Error: config file not found: {path}\n"
            "Create it from scripts/nas_config.example.json "
            "(copy it to scripts/nas_config.json and fill it in).",
            file=sys.stderr,
        )
        sys.exit(2)

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        print(f"Error: invalid JSON config ({path}): {exc}", file=sys.stderr)
        sys.exit(2)

    if not isinstance(data, dict):
        print("Error: the config must be a JSON object.", file=sys.stderr)
        sys.exit(2)

    # Accept "host" or "url" (the request refers to the Synology URL).
    host = data.get("host") or data.get("url")
    required = {
        "host/url": host,
        "ssh_port": data.get("ssh_port"),
        "username": data.get("username"),
    }
    missing = [name for name, value in required.items() if value in (None, "")]
    if "password" not in data:
        missing.append("password")
    if missing:
        print(
            "Error: missing config fields: " + ", ".join(missing),
            file=sys.stderr,
        )
        sys.exit(2)

    return {
        "host": str(host),
        "ssh_port": int(data["ssh_port"]),
        "username": str(data["username"]),
        "password": str(data.get("password") or ""),
    }


class SSHSession:
    """Simple SSH session wrapper based on paramiko."""

    def __init__(self, host: str, port: int, username: str, password: str) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.client = paramiko.SSHClient()
        # This script is local; load known system host keys when available.
        # For a local NAS, also accept an unknown key on first contact
        # (explicit policy, suitable for local/LAN use).
        self.client.load_system_host_keys()
        self.client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    def connect(self) -> None:
        """Open the SSH connection."""
        self.client.connect(
            hostname=self.host,
            port=self.port,
            username=self.username,
            password=self.password,
            look_for_keys=False,
            allow_agent=False,
            timeout=15,
        )

    def close(self) -> None:
        """Close the SSH connection."""
        self.client.close()

    def run(self, command: str, *, sudo: bool = False, check: bool = True) -> str:
        """Run a remote command and return stdout.

        Args:
            command: Shell command to execute.
            sudo: If true, run via ``sudo -S -p ''``.
            check: If true, raise an error when the exit code is non-zero.

        Returns:
            Standard output (text).

        Raises:
            RuntimeError: If the command fails and ``check`` is true.
        """
        if sudo:
            command = f"sudo -S -p '' {command}"
        stdin, stdout, stderr = self.client.exec_command(command, timeout=120)
        if sudo:
            # Send the sudo password then close stdin.
            stdin.write(self.password + "\n")
            stdin.flush()
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")
        if check and exit_code != 0:
            detail = (err or out).strip()
            raise RuntimeError(
                f"Remote command failed (exit code {exit_code}): {command}\n{detail}"
            )
        return out


def _docker_cmd(session: SSHSession) -> str:
    """Detect the docker binary path on the NAS.

    Args:
        session: Active SSH session.

    Returns:
        Docker binary path/command usable with sudo.
    """
    for candidate in ("/usr/local/bin/docker", "docker"):
        try:
            session.run(f"{candidate} --version", sudo=True)
            return candidate
        except RuntimeError:
            continue
    raise RuntimeError("Unable to find the docker binary on the NAS.")


def ensure_network(session: SSHSession, docker: str, network: str) -> None:
    """Ensure a Docker network exists, creating it when missing.

    Args:
        session: Active SSH session.
        docker: Docker binary path.
        network: Docker network name.
    """
    try:
        session.run(f"{docker} network inspect {shlex.quote(network)}", sudo=True)
        print(f"  Network '{network}' already exists.")
    except RuntimeError:
        print(f"  Network '{network}' not found, creating it...")
        session.run(f"{docker} network create {shlex.quote(network)}", sudo=True)
        print(f"  Network '{network}' created.")


def _parse_json_output(raw: str, context: str) -> Any:
    """Parse JSON output from a remote command.

    Args:
        raw: Raw command output.
        context: Description used in error messages.

    Returns:
        Decoded Python object.
    """
    text = raw.strip()
    if not text:
        raise RuntimeError(f"Unexpected empty output for: {context}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON for {context}: {exc}\n{text}") from exc


def get_target_container(session: SSHSession, docker: str, name: str) -> dict[str, str]:
    """Get a specific Docker container by exact name.

    This intentionally does NOT select the "latest" container. It only returns
    the container whose name exactly matches ``name``, to avoid touching any
    other container (such as multiplayer-server).

    Args:
        session: Active SSH session.
        docker: Docker binary path.
        name: Exact container name to target.

    Returns:
        Dictionary with id, name, image, created_at.

    Raises:
        RuntimeError: If the target container is not found.
    """
    fmt = "{{.ID}}|{{.Names}}|{{.Image}}|{{.CreatedAt}}"
    raw = session.run(
        f"{docker} ps -a --format {shlex.quote(fmt)}",
        sudo=True,
    ).strip()
    if not raw:
        raise RuntimeError(
            f"No Docker containers found on the NAS (expected '{name}')."
        )

    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("|", 3)
        if len(parts) < 4:
            continue
        container = {
            "id": parts[0].strip(),
            "name": parts[1].strip(),
            "image": parts[2].strip(),
            "created_at": parts[3].strip(),
        }
        if container["name"] == name:
            return container

    raise RuntimeError(
        f"Container '{name}' not found on the NAS. "
        "Refusing to select another container automatically."
    )


def inspect_container(session: SSHSession, docker: str, container_id: str) -> dict[str, Any]:
    """Inspect a Docker container.

    Args:
        session: Active SSH session.
        docker: Docker binary path.
        container_id: Container identifier.

    Returns:
        Container JSON description.
    """
    raw = session.run(f"{docker} inspect {shlex.quote(container_id)}", sudo=True)
    data = _parse_json_output(raw, f"docker inspect {container_id}")
    if isinstance(data, list):
        if not data:
            raise RuntimeError(f"Container not found: {container_id}")
        data = data[0]
    if not isinstance(data, dict):
        raise TypeError(f"Unexpected inspect structure for {container_id}")
    return data


def _shell_join(parts: list[str]) -> str:
    """Join a shell command in a readable/safe way."""
    return " ".join(shlex.quote(part) for part in parts)


def build_run_command(
    info: dict[str, Any],
    *,
    image: str,
    network: str | None = None,
) -> str:
    """Build the ``docker run`` command used to recreate the container.

    Data (bind mounts) stays on the NAS: existing container mounts are reused.

    Args:
        info: ``docker inspect`` result.
        image: Image to run.
        network: Docker network to attach the container to. When provided, the
            container is attached only to this network.

    Returns:
        Docker run command (without sudo/docker binary prefix).
    """
    name = info.get("Name", "").lstrip("/")
    config = info.get("Config") or {}
    host_config = info.get("HostConfig") or {}

    args: list[str] = ["run", "-d", "--name", name or TARGET_CONTAINER]

    restart = (host_config.get("RestartPolicy") or {}).get("Name") or ""
    if restart and restart != "no":
        max_retry = (host_config.get("RestartPolicy") or {}).get("MaximumRetryCount") or 0
        if restart == "on-failure" and max_retry:
            args += ["--restart", f"on-failure:{max_retry}"]
        else:
            args += ["--restart", restart]

    if network:
        args += ["--network", network]
    else:
        network_mode = host_config.get("NetworkMode") or ""
        if network_mode and network_mode not in ("default", "bridge"):
            args += ["--network", network_mode]

    # Mounts (binds / named volumes). Prefer HostConfig.Binds for fidelity,
    # then fall back to Mounts.
    binds = host_config.get("Binds") or []
    if binds:
        for bind in binds:
            args += ["-v", str(bind)]
    else:
        for mount in info.get("Mounts") or []:
            mtype = mount.get("Type")
            src = mount.get("Source")
            dst = mount.get("Destination")
            if not src or not dst:
                continue
            if mtype == "bind":
                spec = f"{src}:{dst}"
                mode = mount.get("Mode")
                if mode:
                    spec += f":{mode}"
                elif not mount.get("RW", True):
                    spec += ":ro"
                args += ["-v", spec]
            elif mtype == "volume":
                vol_name = mount.get("Name") or src
                spec = f"{vol_name}:{dst}"
                if not mount.get("RW", True):
                    spec += ":ro"
                args += ["-v", spec]

    # Port publications.
    port_bindings = host_config.get("PortBindings") or {}
    for container_port, bindings in port_bindings.items():
        if not bindings:
            # Exposed port with no publication: preserve the exposure.
            args += ["--expose", str(container_port)]
            continue
        for binding in bindings:
            host_ip = (binding or {}).get("HostIp") or ""
            host_port = (binding or {}).get("HostPort") or ""
            if not host_port:
                args += ["-p", str(container_port)]
                continue
            if host_ip and host_ip not in ("0.0.0.0", "::"):
                args += ["-p", f"{host_ip}:{host_port}:{container_port}"]
            else:
                args += ["-p", f"{host_port}:{container_port}"]

    # Environment variables (exclude common internal variables).
    for env in config.get("Env") or []:
        if not isinstance(env, str) or "=" not in env:
            continue
        key = env.split("=", 1)[0]
        if key in {"PATH", "HOME", "HOSTNAME"}:
            continue
        args += ["-e", env]

    workdir = config.get("WorkingDir") or ""
    if workdir:
        args += ["-w", workdir]

    user = config.get("User") or ""
    if user:
        args += ["--user", user]

    args.append(image)

    # Container command/arguments (CMD). Do not force entrypoint: the project
    # image already defines ENTRYPOINT + CMD defaults.
    cmd = config.get("Cmd") or []
    if isinstance(cmd, list) and cmd:
        args.extend(str(x) for x in cmd)

    return _shell_join(args)


def confirm(prompt: str, *, assume_yes: bool) -> bool:
    """Ask the user for confirmation.

    Args:
        prompt: Question to display.
        assume_yes: If true, return yes automatically.

    Returns:
        True if confirmed.
    """
    if assume_yes:
        return True
    try:
        answer = input(f"{prompt} [y/N] ").strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Args:
        argv: CLI arguments (default: sys.argv).

    Returns:
        Exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"Path to the private config file (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Do not ask for confirmation before applying the update.",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    # The password may be empty in the file: prompt locally in that case.
    if not config["password"] or config["password"] == "YOUR_PASSWORD":
        config["password"] = getpass("NAS account password: ")

    print(
        f"Connecting over SSH to {config['username']}@{config['host']}:{config['ssh_port']} ..."
    )
    session = SSHSession(
        host=config["host"],
        port=config["ssh_port"],
        username=config["username"],
        password=config["password"],
    )
    try:
        session.connect()
    except (paramiko.SSHException, OSError, ValueError) as exc:
        print(f"SSH connection error: {exc}", file=sys.stderr)
        return 1

    try:
        docker = _docker_cmd(session)
        print(f"Docker detected: {docker}")

        container = get_target_container(session, docker, TARGET_CONTAINER)
        container_name = container["name"]

        # Safety guard: never touch the game server container.
        if container_name in FORBIDDEN_CONTAINERS or container_name != TARGET_CONTAINER:
            raise RuntimeError(
                f"Refusing to update unexpected container '{container_name}'. "
                f"This script only manages '{TARGET_CONTAINER}'."
            )

        print(f"Target container (only this container will be updated):")
        print(f"  ID:         {container['id']}")
        print(f"  Name:       {container_name}")
        print(f"  Image:      {container['image']}")
        print(f"  Created at: {container['created_at']}")

        info = inspect_container(session, docker, container["id"])
        inspected_name = (info.get("Name") or "").lstrip("/")
        if inspected_name != TARGET_CONTAINER:
            raise RuntimeError(
                f"Refusing to update '{inspected_name}': expected '{TARGET_CONTAINER}'."
            )

        image = TARGET_IMAGE

        run_cmd = build_run_command(info, image=image, network=TARGET_NETWORK)
        print("\nUpdate plan:")
        print(f"  Target:     {TARGET_CONTAINER} (multiplayer-server will NOT be touched)")
        print(f"  1. Ensure Docker network exists: {TARGET_NETWORK}")
        print(f"  2. Pull image: {image}")
        print(f"  3. Stop container: {container_name}")
        print("  4. Remove container (NAS-mounted volumes/folders are preserved)")
        print(f"  5. Recreate container: {docker} {run_cmd}")
        print("\nNote: data folders mounted on the NAS are not deleted.")

        if not confirm("\nProceed with the update?", assume_yes=args.yes):
            print("Cancelled.")
            return 0

        print(f"\n[1/5] Ensuring Docker network {TARGET_NETWORK} ...")
        ensure_network(session, docker, TARGET_NETWORK)

        print(f"[2/5] Pulling image {image} ...")
        pull_out = session.run(f"{docker} pull {shlex.quote(image)}", sudo=True)
        if pull_out.strip():
            print(pull_out.strip())

        print(f"[3/5] Stopping container {container_name} ...")
        session.run(f"{docker} stop {shlex.quote(container_name)}", sudo=True, check=False)

        print(f"[4/5] Removing container {container_name} ...")
        session.run(f"{docker} rm {shlex.quote(container_name)}", sudo=True)

        print(f"[5/5] Recreating container {container_name} ...")
        create_out = session.run(f"{docker} {run_cmd}", sudo=True)
        new_id = create_out.strip().splitlines()[-1] if create_out.strip() else ""
        if new_id:
            print(f"New container created: {new_id}")

        # Quick status check.
        status = session.run(
            f"{docker} ps --filter id={shlex.quote(new_id or container_name)} "
            f"--format {shlex.quote('{{.ID}}|{{.Names}}|{{.Status}}')}",
            sudo=True,
            check=False,
        ).strip()
        if status:
            print(f"Status: {status}")
        else:
            print("Warning: container started but not visible in `docker ps` (check logs).")

        print("\nUpdate completed.")
        return 0
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
