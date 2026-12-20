"""Tests of the assembly of the window, of its menu and of its server area.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to a real `multiplayer.server.GameServer`.
"""

import asyncio
import contextlib
import threading
import time

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    eventually,
    fill,
    notified,
    press,
    shows_button,
    start_server,
    unique_name,
)
from nicegui.testing.user import User

from multiplayer_frontend.constants import MainAreaMode, ParticipationRole
from multiplayer_frontend.models import UserAccount
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui import layout


def _name_line(state: ApplicationState) -> str:
    """Returns the line of the server area naming the server.

    Args:
        state (ApplicationState): The state providing the localised texts.

    Returns:
        str: The text of the line.
    """
    return f"{state.translate('server_info.name')}: {state.server_display_name}"


def _version_line(state: ApplicationState) -> str:
    """Returns the line of the server area giving the library version.

    Args:
        state (ApplicationState): The state providing the localised texts.

    Returns:
        str: The text of the line.
    """
    version = (
        state.session.server_library_version
        or state.translate("server_info.version_unknown")
    )
    return f"{state.translate('server_info.version')}: {version}"


def _address_line(state: ApplicationState) -> str:
    """Returns the line of the server area giving the address of the server.

    Args:
        state (ApplicationState): The state providing the localised texts.

    Returns:
        str: The text of the line.
    """
    return (
        f"{state.translate('server_info.address')}: "
        f"{state.session.host}:{state.session.port}"
    )


# ---------------------------------------------------------------------- #
# Menu area
# ---------------------------------------------------------------------- #
async def test_the_menu_is_hidden_below_the_administration_level(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A basic connection may not open the server settings."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await ui_user.should_not_see("admin-tab")
    await ui_user.should_not_see(ui_state.translate("menu.title"))
    assert not shows_button(ui_user, ui_state.translate("menu.home"))
    assert not shows_button(ui_user, ui_state.translate("menu.user_management"))
    assert not shows_button(ui_user, ui_state.translate("menu.server_settings"))


async def test_the_menu_switches_between_the_modes_of_the_main_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An administrator moves from the home to the settings and back."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    tab = ui_user.find("admin-tab")
    button = next(iter(tab.elements))
    assert button.props["aria-expanded"] == "false"
    tab.click()
    assert button.props["aria-expanded"] == "true"
    tab.click()
    assert button.props["aria-expanded"] == "false"
    tab.click()
    ui_user.find("admin-backdrop").click()
    assert button.props["aria-expanded"] == "false"
    await ui_user.should_not_see("admin-backdrop")
    tab.click()
    ui_user.find("admin-drawer").trigger("dismiss")
    assert button.props["aria-expanded"] == "false"
    assert ui_state.mode is MainAreaMode.HOME
    tab.click()
    await press(ui_user, ui_state.translate("menu.server_settings"))

    await ui_user.should_see(ui_state.translate("settings.title"))
    assert ui_state.mode is MainAreaMode.SERVER_SETTINGS
    assert button.props["aria-expanded"] == "false"
    tab.click()
    await press(ui_user, ui_state.translate("menu.home"))
    await ui_user.should_see(ui_state.translate("home.server_groups"))
    assert ui_state.mode is MainAreaMode.HOME


async def test_logout_returns_admin_to_home(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Leaving the admin account closes the settings view."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.mode = MainAreaMode.SERVER_SETTINGS
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("connection.logout"))
    await press(ui_user, ui_state.translate("common.confirm"))
    await ui_user.should_see(ui_state.translate("home.server_groups"))
    assert ui_state.mode is MainAreaMode.HOME
    await ui_user.should_not_see("admin-tab")


async def test_demotion_returns_admin_to_home(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An updated account role closes administration without logging out."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.mode = MainAreaMode.USER_MANAGEMENT
    await ui_user.open("/")
    monkeypatch.setattr(
        UserAccount,
        "from_payload",
        staticmethod(lambda item: UserAccount(item["username"])),
    )
    ui_state.refresh()
    assert ui_state.username == ADMIN_USERNAME
    assert ui_state.mode is MainAreaMode.HOME


# ---------------------------------------------------------------------- #
# Server information area
# ---------------------------------------------------------------------- #
async def test_the_server_area_is_hidden_while_disconnected(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """Without a server, the server area shows nothing."""
    await ui_user.open("/")

    await ui_user.should_not_see(ui_state.translate("server_info.disconnect"))
    assert not shows_button(ui_user, ui_state.translate("server_info.restart"))


async def test_the_server_area_is_hidden_from_a_visitor(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Visitors cannot see the server panel."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await ui_user.should_not_see(_name_line(ui_state))
    await ui_user.should_not_see(_address_line(ui_state))
    assert not shows_button(ui_user, ui_state.translate("server_info.disconnect"))


async def test_the_server_area_shows_everything_to_an_administrator(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A server administrator sees the address, the users and the buttons."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await ui_user.should_see(_version_line(ui_state))
    await ui_user.should_see(_name_line(ui_state))
    await ui_user.should_see(_address_line(ui_state))
    await ui_user.should_see(
        f"{ui_state.translate('server_info.connected_users')}: "
        f"{ui_state.connected_users}"
    )
    assert shows_button(ui_user, ui_state.translate("server_info.disconnect"))
    assert shows_button(ui_user, ui_state.translate("server_info.restart"))
    assert shows_button(ui_user, ui_state.translate("server_info.save"))


async def test_the_server_area_shows_a_fallback_version_when_missing(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An old server without library version shows the fallback label."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.session.server_library_version = None
    await ui_user.open("/")

    await ui_user.should_see(
        f"{ui_state.translate('server_info.version')}: "
        f"{ui_state.translate('server_info.version_unknown')}"
    )


async def test_the_server_area_asks_the_server_to_save_persistence(
    ui_user: User, ui_state: ApplicationState, persisting_server: ServerHandle
) -> None:
    """Clicking the save button asks the server to save its persistence."""
    ui_state.connect(persisting_server.host, persisting_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.save"))
    await notified(ui_user, ui_state.translate("server_info.save_requested"))


async def test_the_server_area_disconnects_after_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Confirming the disconnection brings back the connection form."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.disconnect"))
    await ui_user.should_see(ui_state.translate("server_info.confirm_disconnect"))
    await press(ui_user, ui_state.translate("common.confirm"))

    await eventually(lambda: not ui_state.is_connected)
    await ui_user.should_see(ui_state.translate("connect.title"))


async def test_cancelling_the_disconnection_keeps_the_connection(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Refusing the confirmation keeps the frontend connected."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.disconnect"))
    await ui_user.should_see(ui_state.translate("server_info.confirm_disconnect"))
    await press(ui_user, ui_state.translate("common.cancel"))

    await eventually(
        lambda: not shows_button(ui_user, ui_state.translate("common.confirm"))
    )
    assert ui_state.is_connected
    assert shows_button(ui_user, ui_state.translate("server_info.disconnect"))


async def test_the_server_area_asks_the_server_to_restart(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle,
    restart_completed: threading.Event,
) -> None:
    """Confirming the restart sends the request to the server."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("server_info.restart"))
    await ui_user.should_see(ui_state.translate("server_info.confirm_restart"))
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("server_info.restart_requested"))
    await eventually(restart_completed.is_set)


# ---------------------------------------------------------------------- #
# Automatic updates
# ---------------------------------------------------------------------- #
async def test_a_server_shutdown_is_announced(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The `SERVER_SHUTDOWN` notification warns the user."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    ui_state.session._collect_notification({"type": "SERVER_SHUTDOWN"})

    await notified(ui_user, ui_state.translate("connect.server_shutdown"))


async def test_a_notification_redraws_the_changed_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A player joining a game of a followed group updates its table row."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    game_id = ui_state.create_game(game_name, group_id=group_id, max_players=4)
    ui_state.authorize_group(group_id, None)
    ui_state.open_groups.add(group_id)
    await ui_user.open("/")
    await ui_user.should_see(game_name)

    other = FrontendSession()
    other.connect(running_server.host, running_server.port)
    try:
        other.join_game(game_id, ParticipationRole.PLAYER)
        await ui_user.should_see(
            ui_state.translate("game.players", count=1, maximum=4), retries=100
        )
    finally:
        other.disconnect()


async def test_a_lost_connection_brings_back_the_connection_form(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The periodic refresh detects that the server is gone."""
    monkeypatch.setattr(layout, "REFRESH_PERIOD", 0.1)
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    await ui_user.should_see(ui_state.translate("home.server_groups"))

    ui_state.session.disconnect()

    await notified(ui_user, ui_state.translate("connect.lost"))
    await ui_user.should_see(ui_state.translate("connect.title"))
    assert ui_state.server_info is None


async def test_a_slow_login_is_not_interrupted_by_the_periodic_refresh(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The refresh does not delete the login button while the login runs.

    The user is authenticated before the answer reaches the interface, so a
    refresh running meanwhile would see a changed state and redraw the
    connection area, deleting the button the login was started from. A
    browser then fails to display the notification of the login.
    """
    monkeypatch.setattr(layout, "REFRESH_PERIOD", 0.1)
    ui_state.connect(running_server.host, running_server.port)
    login = ui_state.login
    render = layout.PageView.render
    renders: list[None] = []
    renders_during_login: list[int] = []

    def slow_login(username: str, password: str) -> None:
        """Logs in, then waits long enough for several refresh ticks."""
        before = len(renders)
        login(username, password)
        time.sleep(0.5)
        renders_during_login.append(len(renders) - before)

    def counted_render(view: layout.PageView) -> None:
        """Counts the redraws of the window."""
        renders.append(None)
        render(view)

    monkeypatch.setattr(ui_state, "login", slow_login)
    monkeypatch.setattr(layout.PageView, "render", counted_render)
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("connection.login"))
    await fill(ui_user, ui_state.translate("connection.username"), ADMIN_USERNAME)
    await fill(ui_user, ui_state.translate("connection.password"), ADMIN_PASSWORD)

    await press(ui_user, ui_state.translate("connection.login"))

    await notified(
        ui_user,
        ui_state.translate("connection.logged_in", username=ADMIN_USERNAME),
    )
    await ui_user.should_see(ui_state.translate("connection.logout"))
    assert renders_during_login == [0]


async def test_the_periodic_refresh_reloads_the_server_data(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A game created by another client appears without any click."""
    monkeypatch.setattr(layout, "REFRESH_PERIOD", 0.1)
    ui_state.connect(running_server.host, running_server.port)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    name = unique_name("game")

    other = FrontendSession()
    other.connect(running_server.host, running_server.port)
    try:
        other.create_game(name)
    finally:
        other.disconnect()

    await ui_user.should_see(name, retries=100)


# ---------------------------------------------------------------------- #
# Change of server
# ---------------------------------------------------------------------- #
async def test_an_open_page_is_counted_by_the_state(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The state knows how many pages a change of server concerns."""
    ui_state.connect(running_server.host, running_server.port)
    assert ui_state.other_pages("nobody") == 0

    await ui_user.open("/")

    assert ui_state.other_pages("nobody") == 1


async def test_a_page_reloads_when_the_server_in_use_changes(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another page switching of server makes this one start again."""
    monkeypatch.setattr(layout, "REFRESH_PERIOD", 0.1)
    reloads: list[None] = []
    monkeypatch.setattr(
        layout.PageView, "_reload_window", staticmethod(lambda: reloads.append(None))
    )
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")
    await ui_user.should_see(ui_state.translate("home.server_groups"))

    await asyncio.sleep(0.4)
    assert reloads == []

    with contextlib.contextmanager(start_server)(name="Other server") as other:
        ui_state.connect(other.host, other.port)

        await eventually(lambda: bool(reloads))
        ui_state.disconnect()


async def test_a_page_does_not_reload_for_the_same_server(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Connecting again to the same server leaves the pages alone."""
    monkeypatch.setattr(layout, "REFRESH_PERIOD", 0.1)
    reloads: list[None] = []
    monkeypatch.setattr(
        layout.PageView, "_reload_window", staticmethod(lambda: reloads.append(None))
    )
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    ui_state.connect(running_server.host, running_server.port)
    await asyncio.sleep(0.6)

    assert reloads == []
