"""Launch a local multiplayer server and the frontend, then open the browser.

The multiplayer server is started through `run_test_server.py`, so it is
discoverable on the local network and offers the default `admin` / `admin`
account. The frontend is started next, and the default web browser is opened
on its page once it accepts connections. Both processes are stopped when the
script is interrupted (Ctrl+C) or when one of them exits.

Example:
    uv run python scripts/run_local_stack.py --name "Local game server"
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

# Make a direct execution work from a clone of the repository.
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "src"
sys.path.insert(0, str(SOURCES))

from multiplayer.server import DEFAULT_PORT  # noqa: E402

from multiplayer_frontend.constants import (  # noqa: E402
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
)

logger = logging.getLogger("run_local_stack")

# Script launching the multiplayer server.
SERVER_SCRIPT = Path(__file__).resolve().parent / "run_test_server.py"

# Period, in seconds, between two checks of a listening port.
POLL_PERIOD = 0.2

# Time, in seconds, given to a process to stop before it is killed.
STOP_TIMEOUT = 5.0


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser of the script.

    Returns:
        argparse.ArgumentParser: The configured parser.
    """
    parser = argparse.ArgumentParser(
        description="Launch a local multiplayer server and the frontend, then "
        "open the default web browser on the frontend."
    )
    parser.add_argument(
        "--server-host", default="127.0.0.1", help="listening address of the server"
    )
    parser.add_argument(
        "--server-port", type=int, default=DEFAULT_PORT, help="TCP port of the server"
    )
    parser.add_argument("--name", default="Local game server", help="server name")
    parser.add_argument("--password", help="optional server password")
    parser.add_argument(
        "--ui-host", default=DEFAULT_UI_HOST, help="listening address of the frontend"
    )
    parser.add_argument(
        "--ui-port", type=int, default=DEFAULT_UI_PORT, help="TCP port of the frontend"
    )
    parser.add_argument(
        "--config", type=Path, help="path of the frontend.json file of the frontend"
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="do not open the web browser"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="time, in seconds, allowed to each process to start (default: 30)",
    )
    return parser


def connectable_host(host: str) -> str:
    """Returns an address a local client can use to reach a listening host.

    Args:
        host (str): The listening address.

    Returns:
        str: The loopback address when the host listens on every interface,
        and the host itself otherwise.
    """
    if host in ("", "0.0.0.0"):
        return "127.0.0.1"
    if host == "::":
        return "::1"
    return host


def wait_for_port(
    process: subprocess.Popen[bytes], host: str, port: int, timeout: float
) -> bool:
    """Waits until a process accepts TCP connections on a port.

    Args:
        process (subprocess.Popen[bytes]): The process expected to listen.
        host (str): The listening address.
        port (int): The listening TCP port.
        timeout (float): The maximum waiting time, in seconds.

    Returns:
        bool: `True` when the port accepts connections, and `False` when the
        process exited or the timeout expired first.
    """
    deadline = time.monotonic() + timeout
    address = connectable_host(host)
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            with socket.create_connection((address, port), timeout=POLL_PERIOD):
                return True
        except OSError:
            time.sleep(POLL_PERIOD)
    return False


def stop(process: subprocess.Popen[bytes], label: str) -> None:
    """Stops a process, killing it when it does not stop in time.

    Args:
        process (subprocess.Popen[bytes]): The process to stop.
        label (str): The name of the process, used in the messages.
    """
    if process.poll() is not None:
        return
    logger.info("Stopping the %s.", label)
    if sys.platform == "win32":
        process.terminate()
    else:
        process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        logger.warning("The %s does not stop, killing it.", label)
        process.kill()
        process.wait()


def server_command(arguments: argparse.Namespace) -> list[str]:
    """Builds the command launching the multiplayer server.

    Args:
        arguments (argparse.Namespace): The parsed command-line arguments.

    Returns:
        list[str]: The command and its arguments.
    """
    command = [
        sys.executable,
        str(SERVER_SCRIPT),
        "--host",
        arguments.server_host,
        "--port",
        str(arguments.server_port),
        "--name",
        arguments.name,
    ]
    if arguments.password:
        command += ["--password", arguments.password]
    return command


def frontend_command(arguments: argparse.Namespace) -> list[str]:
    """Builds the command launching the frontend.

    Args:
        arguments (argparse.Namespace): The parsed command-line arguments.

    Returns:
        list[str]: The command and its arguments.
    """
    command = [
        sys.executable,
        "-m",
        "multiplayer_frontend.app",
        "--host",
        arguments.ui_host,
        "--port",
        str(arguments.ui_port),
        "--no-browser",
    ]
    if arguments.config is not None:
        command += ["--config", str(arguments.config)]
    return command


def child_environment() -> dict[str, str]:
    """Builds the environment of the child processes.

    Returns:
        dict[str, str]: The environment of the script, with the sources of
        the repository added to the Python path.
    """
    environment = dict(os.environ)
    paths = [str(SOURCES), environment.get("PYTHONPATH", "")]
    environment["PYTHONPATH"] = os.pathsep.join(path for path in paths if path)
    return environment


def run(arguments: argparse.Namespace) -> int:
    """Starts both processes and supervises them until the end.

    Args:
        arguments (argparse.Namespace): The parsed command-line arguments.

    Returns:
        int: `0` when the processes were stopped normally, and `1` when one of
        them could not start or stopped unexpectedly.
    """
    environment = child_environment()
    processes: list[tuple[subprocess.Popen[bytes], str]] = []
    try:
        server = subprocess.Popen(server_command(arguments), cwd=ROOT, env=environment)
        processes.append((server, "multiplayer server"))
        if not wait_for_port(
            server, arguments.server_host, arguments.server_port, arguments.timeout
        ):
            logger.error("The multiplayer server did not start.")
            return 1

        frontend = subprocess.Popen(
            frontend_command(arguments), cwd=ROOT, env=environment
        )
        processes.append((frontend, "frontend"))
        if not wait_for_port(
            frontend, arguments.ui_host, arguments.ui_port, arguments.timeout
        ):
            logger.error("The frontend did not start.")
            return 1

        url = f"http://{connectable_host(arguments.ui_host)}:{arguments.ui_port}/"
        logger.info("Frontend available at %s (press Ctrl+C to stop).", url)
        if not arguments.no_browser:
            webbrowser.open(url)

        while True:
            for process, label in processes:
                if process.poll() is not None:
                    logger.error(
                        "The %s stopped with code %s.", label, process.returncode
                    )
                    return 1
            time.sleep(POLL_PERIOD)
    except KeyboardInterrupt:
        logger.info("Interrupted.")
        return 0
    finally:
        for process, label in reversed(processes):
            stop(process, label)


def main(argv: list[str] | None = None) -> int:
    """Runs the script.

    Args:
        argv (list[str] | None): The command-line arguments. When `None`, the
            arguments of the process are used. Defaults to `None`.

    Returns:
        int: `0` when the processes were stopped normally, and `1` otherwise.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)-8s %(name)s: %(message)s"
    )
    return run(build_parser().parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
