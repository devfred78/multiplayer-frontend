"""Fixtures shared by the tests of multiplayer-frontend.

The tests that exchange messages with a multiplayer server talk to a real
`multiplayer.server.GameServer`, started on a free TCP port in a background
thread running its own event loop. Nothing is mocked, so the tests check the
frontend against the actual protocol implementation.
"""

import asyncio
import socket
import threading
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from multiplayer.server import GameServer

from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.constants import languages_directory
from multiplayer_frontend.i18n import Translator
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState

# Credentials of the account every multiplayer server bootstraps.
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin"


class ServerHandle:
    """A running multiplayer server, together with its address.

    Attributes:
        server (GameServer): The running server.
        host (str): The address the server listens on.
        port (int): The TCP port the server listens on.
        loop (asyncio.AbstractEventLoop): The event loop running the server.
    """

    def __init__(
        self,
        server: GameServer,
        host: str,
        port: int,
        loop: asyncio.AbstractEventLoop,
    ):
        """Stores the description of the running server.

        Args:
            server (GameServer): The running server.
            host (str): The address the server listens on.
            port (int): The TCP port the server listens on.
            loop (asyncio.AbstractEventLoop): The event loop running it.
        """
        self.server: GameServer = server
        self.host: str = host
        self.port: int = port
        self.loop: asyncio.AbstractEventLoop = loop

    def run(self, coroutine: object) -> object:
        """Runs a coroutine on the event loop of the server.

        Args:
            coroutine (object): The coroutine to run.

        Returns:
            object: The value returned by the coroutine.
        """
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)  # type: ignore[arg-type]
        return future.result(timeout=10)


def free_port() -> int:
    """Returns a TCP port currently free on the loopback interface.

    Returns:
        int: The number of the free port.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def unique_name(prefix: str) -> str:
    """Returns a name unique to the running process.

    The `multiplayer.game.User` class keeps a process-wide registry of the
    account names, so two tests cannot create the same account.

    Args:
        prefix (str): The prefix of the generated name.

    Returns:
        str: The generated name.
    """
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def start_server(**arguments: object) -> Iterator[ServerHandle]:
    """Starts a multiplayer server and stops it when the test ends.

    Args:
        **arguments: The keyword arguments passed to `GameServer`.

    Yields:
        ServerHandle: The running server and its address.
    """
    host = "127.0.0.1"
    port = free_port()
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, name="TestServerLoop", daemon=True)
    thread.start()

    server = GameServer(host=host, port=port, **arguments)  # type: ignore[arg-type]
    handle = ServerHandle(server, host, port, loop)
    handle.run(server.start())
    try:
        yield handle
    finally:
        try:
            handle.run(server.stop())
        finally:
            loop.call_soon_threadsafe(loop.stop)
            thread.join(timeout=5)
            loop.close()


@pytest.fixture
def running_server() -> Iterator[ServerHandle]:
    """Provides a multiplayer server without any server password.

    Yields:
        ServerHandle: The running server and its address.
    """
    yield from start_server(name="Test server")


@pytest.fixture
def password_server() -> Iterator[ServerHandle]:
    """Provides a multiplayer server protected by a server password.

    Yields:
        ServerHandle: The running server and its address.
    """
    yield from start_server(name="Protected server", password="server-secret")


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """Provides the path of a configuration file inside a temporary directory.

    Args:
        tmp_path (Path): The temporary directory of the test.

    Returns:
        Path: The path of the `frontend.json` file to use.
    """
    return tmp_path / "frontend.json"


@pytest.fixture
def config(config_path: Path) -> FrontendConfig:
    """Provides a fresh frontend configuration.

    Args:
        config_path (Path): The path of the configuration file.

    Returns:
        FrontendConfig: The loaded configuration.
    """
    return FrontendConfig(config_path)


@pytest.fixture
def translator() -> Translator:
    """Provides a translator reading the catalogues of the package.

    Returns:
        Translator: The translator, selecting English.
    """
    return Translator("en", languages_directory())


@pytest.fixture
def session() -> Iterator[FrontendSession]:
    """Provides a session, disconnected when the test ends.

    Yields:
        FrontendSession: The session to use.
    """
    created = FrontendSession()
    try:
        yield created
    finally:
        created.disconnect()


@pytest.fixture
def connected_session(
    running_server: ServerHandle, session: FrontendSession
) -> FrontendSession:
    """Provides a session connected to a multiplayer server.

    Args:
        running_server (ServerHandle): The running server.
        session (FrontendSession): The session to connect.

    Returns:
        FrontendSession: The connected session, at the `BASE` access level.
    """
    session.connect(running_server.host, running_server.port)
    return session


@pytest.fixture
def admin_session(connected_session: FrontendSession) -> FrontendSession:
    """Provides a session authenticated as the server administrator.

    Args:
        connected_session (FrontendSession): The connected session.

    Returns:
        FrontendSession: The session, at the `ADMIN` access level.
    """
    connected_session.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    return connected_session


@pytest.fixture
def state_factory(
    config_path: Path, translator: Translator
) -> Callable[[FrontendSession | None], ApplicationState]:
    """Provides a builder of application states using temporary files.

    Args:
        config_path (Path): The path of the configuration file.
        translator (Translator): The translator to use.

    Returns:
        Callable[[FrontendSession | None], ApplicationState]: A callable
        building a state, optionally around a given session.
    """

    def build(session: FrontendSession | None = None) -> ApplicationState:
        """Builds an application state.

        Args:
            session (FrontendSession | None): The session to use. When
                `None`, an empty session is created.

        Returns:
            ApplicationState: The built state.
        """
        return ApplicationState(
            config=FrontendConfig(config_path),
            translator=translator,
            assets=AssetLibrary(),
            session=session,
        )

    return build
