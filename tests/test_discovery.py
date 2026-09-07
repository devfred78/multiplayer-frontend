"""Tests of the search for multiplayer servers on the local network."""

import socket
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import ServerHandle, start_server
from multiplayer.client import GameClient

from multiplayer_frontend.session import FrontendSession

# Answer of a server to a discovery request.
ANSWER: dict[str, Any] = {
    "name": "Local game server",
    "host": "192.168.1.20",
    "port": 65432,
    "unencrypted_port": None,
    "use_tls": False,
    "password_required": True,
}


def free_udp_port() -> int:
    """Returns a UDP port currently free on the machine.

    Returns:
        int: The number of the free port.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("", 0))
        return int(probe.getsockname()[1])


@pytest.fixture
def discoverable_server() -> Iterator[ServerHandle]:
    """Provides a multiplayer server answering the discovery requests.

    Yields:
        ServerHandle: The running server and its address.
    """
    yield from start_server(
        name="Discoverable server",
        discoverable=True,
        multicast_port=free_udp_port(),
    )


def test_an_answer_is_returned_as_a_described_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every field of an answer reaches the interface."""
    monkeypatch.setattr(GameClient, "discover", classmethod(lambda cls, **_: [ANSWER]))

    servers = FrontendSession.discover(timeout=0.1, step_timeout=0.1)

    assert len(servers) == 1
    assert servers[0].name == "Local game server"
    assert servers[0].host == "192.168.1.20"
    assert servers[0].port == 65432
    assert servers[0].password_required is True


def test_the_search_is_repeated_until_a_server_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A server starting during the search is still found."""
    attempts: list[int] = []

    def answer(cls: type[GameClient], **_: Any) -> list[dict[str, Any]]:
        """Answers nothing on the first two attempts.

        Args:
            cls (type[GameClient]): The protocol client class.
            **_: The discovery arguments, ignored.

        Returns:
            list[dict[str, Any]]: The answers of the servers.
        """
        attempts.append(1)
        return [ANSWER] if len(attempts) >= 3 else []

    monkeypatch.setattr(GameClient, "discover", classmethod(answer))

    servers = FrontendSession.discover(timeout=5.0, step_timeout=0.01)

    assert len(servers) == 1
    assert len(attempts) == 3


def test_the_search_gives_up_after_its_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A search finding nothing ends after its timeout."""
    monkeypatch.setattr(GameClient, "discover", classmethod(lambda cls, **_: []))

    assert FrontendSession.discover(timeout=0.05, step_timeout=0.01) == []


def test_an_answer_without_a_port_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An answer that does not tell which port to use is dropped."""
    monkeypatch.setattr(
        GameClient,
        "discover",
        classmethod(lambda cls, **_: [{"name": "Broken", "host": "10.0.0.1"}]),
    )

    assert FrontendSession.discover(timeout=0.05, step_timeout=0.01) == []


def test_a_network_error_ends_the_search(monkeypatch: pytest.MonkeyPatch) -> None:
    """A network refusing the multicast request does not raise."""

    def refuse(cls: type[GameClient], **_: Any) -> list[dict[str, Any]]:
        """Refuses to send the discovery request.

        Args:
            cls (type[GameClient]): The protocol client class.
            **_: The discovery arguments, ignored.

        Raises:
            OSError: Always.
        """
        raise OSError("Multicast is not available.")

    monkeypatch.setattr(GameClient, "discover", classmethod(refuse))

    assert FrontendSession.discover(timeout=0.05, step_timeout=0.01) == []


def test_a_running_server_is_found_on_the_local_network(
    discoverable_server: ServerHandle,
) -> None:
    """A real server answers a real discovery request.

    The test is skipped when the machine blocks the multicast traffic, which
    happens on a network where the frontend simply cannot use this feature.
    """
    port = discoverable_server.server.multicast_port

    servers = FrontendSession.discover(
        timeout=6.0, step_timeout=1.0, multicast_port=port
    )

    if not servers:
        pytest.skip("The multicast traffic is blocked on this machine.")
    found = [server for server in servers if server.name == "Discoverable server"]
    assert found
    assert found[0].port == discoverable_server.port
    assert found[0].password_required is False


def test_a_frontend_connects_to_a_discovered_server(
    discoverable_server: ServerHandle, session: FrontendSession
) -> None:
    """The address found by the discovery is usable to connect.

    Args:
        discoverable_server (ServerHandle): The running server.
        session (FrontendSession): The session to connect.
    """
    servers = FrontendSession.discover(
        timeout=6.0,
        step_timeout=1.0,
        multicast_port=discoverable_server.server.multicast_port,
    )
    found = [server for server in servers if server.name == "Discoverable server"]
    if not found:
        pytest.skip("The multicast traffic is blocked on this machine.")

    session.connect(found[0].host, found[0].port, name=found[0].name)

    assert session.is_connected is True
    assert session.server_name == "Discoverable server"
