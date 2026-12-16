"""Tests of the list of known servers and of the change of server.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to real `multiplayer.server.GameServer` instances.
"""

from collections.abc import Iterator

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    eventually,
    fill,
    notified,
    press,
    start_server,
    wait_for_button,
)
from nicegui import ui
from nicegui.testing.user import User

from multiplayer_frontend.models import DiscoveredServer
from multiplayer_frontend.state import ApplicationState


@pytest.fixture
def other_server() -> Iterator[ServerHandle]:
    """Provides a second multiplayer server, named differently."""
    yield from start_server(name="Other server")


def _use_two_servers(
    state: ApplicationState, first: ServerHandle, second: ServerHandle
) -> tuple[str, str]:
    """Connects a state to two servers one after the other, then disconnects.

    Args:
        state (ApplicationState): The state to use.
        first (ServerHandle): The first server.
        second (ServerHandle): The second server.

    Returns:
        tuple[str, str]: The identifiers of the profiles of the two servers.
    """
    state.connect(first.host, first.port)
    first_id = state.config.active_profile_id
    state.connect(second.host, second.port)
    second_id = state.config.active_profile_id
    state.disconnect()
    return first_id, second_id


async def test_no_server_is_listed_on_a_new_installation(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """The connection form stands alone until a server has been used."""
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("connect.title"))
    await ui_user.should_not_see(ui_state.translate("profiles.title"))


async def test_a_server_already_used_is_listed(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The servers used before are offered with their address."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.disconnect()

    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("profiles.title"))
    await ui_user.should_see(f"{running_server.host}:{running_server.port}")


async def test_a_listed_server_is_used_without_typing_its_address(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    other_server: ServerHandle,
) -> None:
    """Clicking a known server connects the frontend to it again."""
    first_id, second_id = _use_two_servers(ui_state, running_server, other_server)
    ui_state.config.set_group_illustration("group-1", "second.webp")
    await ui_user.open("/")

    ui_user.find(marker=f"profile_use_{first_id}").click()

    await notified(ui_user, ui_state.translate("connect.connected"))
    assert ui_state.session.port == running_server.port
    assert ui_state.config.active_profile_id == first_id
    assert ui_state.config.group_illustration("group-1") is None
    assert second_id != first_id


async def test_a_server_can_be_renamed(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    other_server: ServerHandle,
) -> None:
    """The name chosen by the user replaces the one of the server."""
    first_id, _ = _use_two_servers(ui_state, running_server, other_server)
    await ui_user.open("/")

    ui_user.find(marker=f"profile_rename_{first_id}").click()
    await wait_for_button(ui_user, ui_state.translate("common.save"))
    await fill(ui_user, ui_state.translate("profiles.rename_title"), "My first server")
    await press(ui_user, ui_state.translate("common.save"))

    await eventually(
        lambda: ui_state.config.profile(first_id).label == "My first server"
    )
    await ui_user.should_see("My first server")


async def test_a_server_can_be_forgotten_with_its_data(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    other_server: ServerHandle,
) -> None:
    """Forgetting a server deletes its profile, after a confirmation."""
    first_id, second_id = _use_two_servers(ui_state, running_server, other_server)
    directory = ui_state.config.profiles_directory / second_id
    await ui_user.open("/")

    ui_user.find(marker=f"profile_delete_{first_id}").click()
    await wait_for_button(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("profiles.deleted"))
    assert [profile.id for profile in ui_state.config.profiles] == [second_id]
    assert directory.exists()


async def test_the_profile_in_use_cannot_be_forgotten(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    other_server: ServerHandle,
) -> None:
    """Only the other profiles offer the deletion."""
    first_id, second_id = _use_two_servers(ui_state, running_server, other_server)
    await ui_user.open("/")

    await ui_user.should_see(marker=f"profile_delete_{first_id}")
    await ui_user.should_not_see(marker=f"profile_delete_{second_id}")


async def test_a_non_admin_user_cannot_see_the_change_server_button(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The change server action is reserved to server administrators."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await ui_user.should_not_see(ui_state.translate("server_info.change_server"))


async def test_changing_server_goes_back_to_the_connection_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A server administrator can leave the server, after a confirmation."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.change_server"))
    await wait_for_button(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.confirm"))

    await ui_user.should_see(ui_state.translate("connect.title"))
    assert ui_state.is_connected is False
    await ui_user.should_see(ui_state.translate("profiles.title"))


async def test_changing_server_warns_when_other_windows_are_open(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The confirmation tells how many other windows follow the change."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.page_opened("another-window")
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.change_server"))

    await ui_user.should_see(
        ui_state.translate("server_info.confirm_change_server_pages", count=1)
    )


async def test_a_discovered_known_server_is_marked(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The servers found on the network which are already known are flagged."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.disconnect()
    found = DiscoveredServer(
        name="Discovered server",
        host=running_server.host,
        port=running_server.port,
        instance_id=running_server.server.instance_id,
    )
    monkeypatch.setattr(ui_state, "discover", lambda: [found])
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connect.search"))

    await ui_user.should_see(ui_state.translate("connect.servers_found"))
    await ui_user.should_see(kind=ui.icon, content="bookmark")
