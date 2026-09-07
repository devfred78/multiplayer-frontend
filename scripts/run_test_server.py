"""Launch a local multiplayer server to exercise the frontend by hand.

The server is discoverable on the local network, so the `Search for a server
on the local network` button of the frontend finds it, and it bootstraps the
default `admin` / `admin` account of the multiplayer library, so every access
level of the frontend can be tried.

Example:
    uv run python scripts/run_test_server.py --name "Local game server"
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Make a direct execution work from a clone of the repository.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from multiplayer.server import (  # noqa: E402
    DEFAULT_MULTICAST_GROUP,
    DEFAULT_MULTICAST_PORT,
    DEFAULT_PORT,
    GameServer,
)

logger = logging.getLogger("run_test_server")


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser of the script.

    Returns:
        argparse.ArgumentParser: The configured parser.
    """
    parser = argparse.ArgumentParser(
        description="Launch a local multiplayer server for manual testing."
    )
    parser.add_argument("--host", default="127.0.0.1", help="listening address")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="TCP port")
    parser.add_argument("--name", default="Local game server", help="server name")
    parser.add_argument("--password", help="optional server password")
    parser.add_argument(
        "--multicast-group",
        default=DEFAULT_MULTICAST_GROUP,
        help="discovery multicast group",
    )
    parser.add_argument(
        "--multicast-port",
        type=int,
        default=DEFAULT_MULTICAST_PORT,
        help="discovery multicast port",
    )
    return parser


async def serve(arguments: argparse.Namespace) -> None:
    """Starts the server and runs it until the script is interrupted.

    Args:
        arguments (argparse.Namespace): The parsed command-line arguments.
    """
    server = GameServer(
        host=arguments.host,
        port=arguments.port,
        name=arguments.name,
        password=arguments.password,
        discoverable=True,
        multicast_group=arguments.multicast_group,
        multicast_port=arguments.multicast_port,
    )
    await server.start()
    logger.info(
        "Server '%s' listening on %s:%s (account admin / admin).",
        arguments.name,
        arguments.host,
        arguments.port,
    )
    try:
        while True:
            await asyncio.sleep(3600)
    except asyncio.CancelledError:
        logger.info("Stopping the server.")
    finally:
        await server.stop()


def main(argv: list[str] | None = None) -> int:
    """Runs the script.

    Args:
        argv (list[str] | None): The command-line arguments. When `None`, the
            arguments of the process are used. Defaults to `None`.

    Returns:
        int: Always `0`.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)-8s %(name)s: %(message)s"
    )
    arguments = build_parser().parse_args(argv)
    try:
        asyncio.run(serve(arguments))
    except KeyboardInterrupt:
        logger.info("Interrupted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
