"""Tests of the main area in "Home" mode.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to a real `multiplayer.server.GameServer`. Only the
search for servers on the local network is replaced, because multicast
traffic cannot be relied upon on a test machine.
"""

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    button_enabled,
    click_on,
    eventually,
    failure,
    fill,
    notified,
    press,
    shows_button,
    tick,
    toggle_switch,
    unique_name,
    value_of,
    wait_for_button,
)
from nicegui import ui
from nicegui.testing.user import User

from multiplayer_frontend.constants import (
    GameAction,
    GameState,
    ParticipationRole,
    UserRole,
)
from multiplayer_frontend.models import DiscoveredServer
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState


async def test_home_title_uses_frontend_site_name(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The home page uses the configured site name instead of the server name."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.config.site_name = "My multiplayer club"
    await ui_user.open("/")
    await ui_user.should_see("My multiplayer club")
    await ui_user.should_not_see(ui_state.server_display_name)


def _game_state(state: ApplicationState, game_id: str) -> GameState | None:
    """Returns the state of a game, as last read from the server.

    Args:
        state (ApplicationState): The state of the application.
        game_id (str): The identifier of the game.

    Returns:
        GameState | None: The state of the game, or `None` when unknown.
    """
    game = state.game(game_id)
    return game.state if game is not None else None


# ---------------------------------------------------------------------- #
# Connection form
# ---------------------------------------------------------------------- #
async def test_the_connection_form_is_shown_while_disconnected(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """A disconnected frontend shows the connection form and its search."""
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("connect.title"))
    await ui_user.should_see(ui_state.translate("connect.search"))
    await ui_user.should_not_see(ui_state.translate("home.new_game"))


async def test_the_connection_form_recalls_the_last_server(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """The address of the last server pre-fills the connection form."""
    ui_state.config.remember_server("192.168.1.20", 4242, use_tls=True)
    await ui_user.open("/")

    address = await value_of(ui_user, ui_state.translate("connect.server_address"))
    port = await value_of(ui_user, ui_state.translate("connect.server_port"))
    assert address == "192.168.1.20"
    assert port == 4242


async def test_the_connection_form_connects_to_a_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Connecting from the form shows the home of the server."""
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("connect.server_address"), running_server.host)
    await fill(ui_user, ui_state.translate("connect.server_port"), running_server.port)
    await press(ui_user, ui_state.translate("connect.connect"))

    await notified(ui_user, ui_state.translate("connect.connected"))
    assert ui_state.is_connected
    assert ui_state.config.server["port"] == running_server.port
    await ui_user.should_see(ui_state.translate("home.server_groups"))
    await ui_user.should_see(
        ui_state.translate(
            "home.access_level", level=ui_state.translate("access_level.base")
        )
    )


async def test_the_connection_form_needs_an_address(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """An empty address is reported without any connection attempt."""
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("connect.server_address"), "")
    await press(ui_user, ui_state.translate("connect.connect"))

    await notified(ui_user, ui_state.translate("connect.address_required"))
    assert not ui_state.is_connected


async def test_an_unreachable_server_is_reported(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """A server that does not answer is reported by the connection form."""
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("connect.server_address"), "127.0.0.1")
    await fill(ui_user, ui_state.translate("connect.server_port"), 1)
    await press(ui_user, ui_state.translate("connect.connect"))

    await notified(ui_user, failure(ui_state, "connect.failed"))
    assert not ui_state.is_connected
    await ui_user.should_see(ui_state.translate("connect.title"))


async def test_a_search_without_answer_is_reported(
    ui_user: User, ui_state: ApplicationState, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A search finding no server tells the user so."""
    monkeypatch.setattr(ui_state, "discover", list)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connect.search"))

    await notified(ui_user, ui_state.translate("connect.no_server_found"))


async def test_a_discovered_server_is_listed_and_joined(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clicking a server found on the network connects the frontend to it."""
    found = DiscoveredServer(
        name="Discovered server", host=running_server.host, port=running_server.port
    )
    monkeypatch.setattr(ui_state, "discover", lambda: [found])
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connect.search"))
    await ui_user.should_see(ui_state.translate("connect.servers_found"))
    await click_on(ui_user, "Discovered server")

    await notified(ui_user, ui_state.translate("connect.connected"))
    assert ui_state.session.server_name == "Discovered server"


async def test_a_discovered_server_asks_for_its_password(
    ui_user: User,
    ui_state: ApplicationState,
    password_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A protected server found on the network asks for its password."""
    found = DiscoveredServer(
        name="Protected server",
        host=password_server.host,
        port=password_server.port,
        password_required=True,
    )
    monkeypatch.setattr(ui_state, "discover", lambda: [found])
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connect.search"))
    await ui_user.should_see(ui_state.translate("connect.servers_found"))
    await click_on(ui_user, "Protected server")
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "server-secret")
    await press(ui_user, ui_state.translate("common.ok"))

    await notified(ui_user, ui_state.translate("connect.connected"))
    assert ui_state.session.server_password == "server-secret"


async def test_cancelling_the_server_password_keeps_the_frontend_disconnected(
    ui_user: User,
    ui_state: ApplicationState,
    password_server: ServerHandle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancelling the password window does not connect the frontend."""
    found = DiscoveredServer(
        name="Protected server",
        host=password_server.host,
        port=password_server.port,
        password_required=True,
    )
    monkeypatch.setattr(ui_state, "discover", lambda: [found])
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connect.search"))
    await ui_user.should_see(ui_state.translate("connect.servers_found"))
    await click_on(ui_user, "Protected server")
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await press(ui_user, ui_state.translate("common.cancel"))

    await ui_user.should_see(ui_state.translate("connect.servers_found"))
    assert not ui_state.is_connected


# ---------------------------------------------------------------------- #
# Sections of a connected frontend
# ---------------------------------------------------------------------- #
async def test_a_basic_connection_shows_the_public_sections(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A basic connection sees the groups and the orphan games only."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("home.new_game"))
    await ui_user.should_see(ui_state.translate("home.server_groups"))
    await ui_user.should_see(ui_state.translate("home.orphan_games"))
    await ui_user.should_not_see(ui_state.translate("home.new_group"))


async def test_an_administrator_may_also_create_groups(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A server administrator sees the same two sections and may create groups."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("home.new_group"))
    await ui_user.should_see(ui_state.translate("home.server_groups"))
    await ui_user.should_see(ui_state.translate("home.orphan_games"))


async def test_a_group_administrator_sees_their_groups_among_the_server_ones(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The groups of a group administrator are among the groups of the server."""
    username = unique_name("manager")
    group_name = unique_name("group")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.create_account(username, "secret")
    group_id = ui_state.create_group(group_name)
    ui_state.assign_group_administrators(group_id, [username])
    ui_state.logout()
    ui_state.login(username, "secret")
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("home.server_groups"))
    await ui_user.should_see(group_name)


async def test_a_player_sees_the_administrators_of_a_group(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The administrator list of a group is displayed to every account."""
    manager = unique_name("manager")
    player = unique_name("player")
    group_name = unique_name("group")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.create_account(manager, "secret")
    ui_state.create_account(player, "secret")
    group_id = ui_state.create_group(group_name)
    ui_state.assign_group_administrators(group_id, [manager])
    ui_state.logout()
    ui_state.login(player, "secret")
    await ui_user.open("/")

    await click_on(ui_user, group_name)

    await ui_user.should_see(ui_state.translate("group.administrators"))
    await ui_user.should_see(manager)


async def test_a_group_administrator_can_edit_their_group(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The management window is reachable from the group they administer."""
    username = unique_name("manager")
    group_name = unique_name("group")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.create_account(username, "secret", role=UserRole.GROUP_ADMIN)
    group_id = ui_state.create_group(group_name)
    ui_state.assign_group_administrators(group_id, [username])
    other = unique_name("other")
    ui_state.create_group(other)
    ui_state.logout()
    ui_state.login(username, "secret")
    await ui_user.open("/")

    await click_on(ui_user, other)
    await ui_user.should_see(ui_state.translate("group.opened", name=other))
    await ui_user.should_not_see("edit-group-image")
    await click_on(ui_user, group_name)
    await ui_user.should_see("edit-group-image")
    ui_user.find("edit-group-image").click()
    ui_user.find("group:blue:tree").click()
    await press(ui_user, ui_state.translate("common.cancel"))
    assert ui_state.config.group_illustration(group_id) is None
    await press(ui_user, ui_state.translate("group.edit"))
    await ui_user.should_see(
        ui_state.translate("group.manage_title", name=group_name)
    )
    with ui_user:
        administrators = next(
            field for field in ui_user.find(kind=ui.select).elements
            if field.props.get("label") == ui_state.translate("new_group.administrators")
        )
        assert not administrators.enabled
        assert administrators.value == [username]
    ui_user.find("manage-group-image").click()
    ui_user.find("group:blue:tree").click()
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.cancel"))
    assert ui_state.config.group_illustration(group_id) is None


async def test_the_refresh_button_reloads_the_server_data(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A game created by another client appears after a refresh."""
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

    await press(ui_user, ui_state.translate("common.refresh"))

    await ui_user.should_see(name, retries=50)


# ---------------------------------------------------------------------- #
# Creation forms
# ---------------------------------------------------------------------- #
async def test_a_game_is_created_from_the_new_game_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new game area creates a game shown with its square."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    name = unique_name("game")

    await press(ui_user, ui_state.translate("home.new_game"))
    await ui_user.should_see(ui_state.translate("new_game.title"))
    await fill(ui_user, ui_state.translate("new_game.group"), "")
    await fill(ui_user, ui_state.translate("new_game.name"), name)
    await fill(ui_user, ui_state.translate("new_game.min_players"), 2)
    await fill(ui_user, ui_state.translate("new_game.max_players"), 2)
    image, other = "game:blue:dice", "game:blue:cards"
    ui_user.find("new-game-image").click()
    ui_user.find(image).click()
    await press(ui_user, ui_state.translate("common.confirm"))
    ui_user.find("new-game-image").click()
    ui_user.find(other).click()
    await press(ui_user, ui_state.translate("common.cancel"))
    await press(ui_user, ui_state.translate("common.set_optional_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_game.created", name=name))
    await eventually(lambda: any(game.name == name for game in ui_state.games))
    created = next(game for game in ui_state.games if game.name == name)
    assert created.requires_password
    assert created.min_players == 2
    assert created.max_players == 2
    assert created.game_id in ui_state.created_game_ids()
    assert ui_state.config.game_illustration(created.game_id) == image
    await ui_user.should_see(name)
    with ui_user:
        assert not any(d.value for d in ui_user.find(kind=ui.dialog).elements)


async def test_a_new_game_needs_a_name(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A game without a name is reported without any request."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_game"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_game.name_required"))
    assert ui_state.games == []


async def test_a_minimum_above_the_maximum_is_refused(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A minimum number of players above the maximum is reported."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    name = unique_name("game")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), "")
    await fill(ui_user, ui_state.translate("new_game.name"), name)
    await fill(ui_user, ui_state.translate("new_game.min_players"), 5)
    await fill(ui_user, ui_state.translate("new_game.max_players"), 3)
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_game.min_above_max"))
    assert all(game.name != name for game in ui_state.games)


async def test_a_refused_game_creation_is_reported(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A game refused by the server is reported by the new game area."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), "")
    await fill(ui_user, ui_state.translate("new_game.name"), unique_name("game"))
    await fill(ui_user, ui_state.translate("new_game.max_players"), -1)
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, failure(ui_state, "new_game.failed"))


async def test_a_game_of_a_protected_group_asks_for_its_password(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Creating a game in a protected group asks for the group password."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name, password="secret")
    await ui_user.open("/")
    name = unique_name("game")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), group_id)
    await fill(ui_user, ui_state.translate("new_game.name"), name)
    await press(ui_user, ui_state.translate("common.create"))
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "secret")
    await press(ui_user, ui_state.translate("common.ok"))

    await notified(ui_user, ui_state.translate("new_game.created", name=name))
    assert len(ui_state.session.list_games(group_id)) == 1


async def test_a_group_is_created_from_the_new_group_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new group area creates a group shown with its square."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    name = unique_name("group")

    await press(ui_user, ui_state.translate("home.new_group"))
    await ui_user.should_see(ui_state.translate("new_group.title"))
    await fill(ui_user, ui_state.translate("new_group.name"), name)
    image, other = "group:blue:guild", "group:blue:tree"
    ui_user.find("new-group-image").click()
    ui_user.find(image).click()
    await press(ui_user, ui_state.translate("common.confirm"))
    ui_user.find("new-group-image").click()
    ui_user.find(other).click()
    await press(ui_user, ui_state.translate("common.cancel"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_group.created", name=name))
    await eventually(lambda: any(group.name == name for group in ui_state.groups))
    created = next(group for group in ui_state.groups if group.name == name)
    assert ui_state.config.group_illustration(created.group_id) == image
    await ui_user.should_see(name)


async def test_new_group_password_requires_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A cancelled password edit preserves the confirmed group password."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    name = unique_name("group")
    await press(ui_user, ui_state.translate("home.new_group"))
    await fill(ui_user, ui_state.translate("new_group.name"), name)
    await press(ui_user, ui_state.translate("common.set_optional_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "other")
    await press(ui_user, ui_state.translate("common.confirm"))
    await notified(ui_user, ui_state.translate("account.password_mismatch"))
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.set_optional_password"))
    await press(ui_user, ui_state.translate("common.cancel"))
    assert await value_of(ui_user, ui_state.translate("new_group.name")) == name
    await press(ui_user, ui_state.translate("common.create"))
    await notified(ui_user, ui_state.translate("new_group.created", name=name))
    with ui_user:
        assert not any(d.value for d in ui_user.find(kind=ui.dialog).elements)
    group = next(item for item in ui_state.groups if item.name == name)
    assert group.requires_password


async def test_dismissing_new_group_discards_draft(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Opening a new dialog after dismissal starts with an empty name."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("home.new_group"))
    await fill(ui_user, ui_state.translate("new_group.name"), "discard")
    with ui_user:
        dialog = next(d for d in ui_user.find(kind=ui.dialog).elements if d.value)
        assert not dialog.props.get("persistent")
        dialog.set_value(False)
    await press(ui_user, ui_state.translate("home.new_group"))
    assert not await value_of(ui_user, ui_state.translate("new_group.name"))


async def test_a_new_group_needs_a_name(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A group without a name is reported without any request."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_group"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_group.name_required"))


async def test_the_new_game_button_opens_a_dialog(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new game button opens the creation form in a dialog."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_game"))

    await ui_user.should_see(ui_state.translate("new_game.title"))


# ---------------------------------------------------------------------- #
# Groups
# ---------------------------------------------------------------------- #
async def test_clicking_a_group_opens_its_games(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A public group opens the area holding its games, and closes it."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    ui_state.create_game(game_name, group_id=group_id)
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, group_name)

    await ui_user.should_see(ui_state.translate("group.opened", name=group_name))
    await ui_user.should_see(game_name)
    await click_on(ui_user, group_name)
    await ui_user.should_not_see(
        ui_state.translate("group.opened", name=group_name)
    )


async def test_clicking_a_group_displays_its_games_in_a_table(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An opened group lists its games in a table."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game1_name = unique_name("game1")
    game2_name = unique_name("game2")
    group_id = ui_state.create_group(group_name)
    ui_state.create_game(game1_name, group_id=group_id)
    ui_state.create_game(game2_name, group_id=group_id)
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, group_name)

    await ui_user.should_see(ui_state.translate("group.opened", name=group_name))
    await ui_user.should_see(game1_name)
    await ui_user.should_see(game2_name)


async def test_the_group_games_table_shows_the_creator(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The group games table includes the creator of each game."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    ui_state.create_game(game_name, group_id=group_id)
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, group_name)

    await ui_user.should_see(ui_state.translate("group.col_creator"))
    await ui_user.should_see(ADMIN_USERNAME)


async def test_the_group_game_filters_can_be_toggled(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Game filters keep their state and filter the table."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    ui_state.create_game(game_name, group_id=group_id)
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await ui_user.should_see(game_name)

    await tick(ui_user, ui_state.translate("group.filter_player"))
    await ui_user.should_not_see(game_name)

    await tick(ui_user, ui_state.translate("group.filter_player"))
    await ui_user.should_see(game_name)


async def test_the_player_filter_matches_a_previously_joined_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A game joined as a player is matched by the player filter."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    game_id = ui_state.create_game(game_name, group_id=group_id)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.logout()
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await ui_user.should_see(game_name)

    await tick(ui_user, ui_state.translate("group.filter_player"))
    await ui_user.should_see(game_name)


async def test_the_observer_filter_matches_a_previously_joined_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A game joined as an observer is matched by the observer filter."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    game_name = unique_name("game")
    group_id = ui_state.create_group(group_name)
    game_id = ui_state.create_game(game_name, group_id=group_id)
    ui_state.join_game(game_id, ParticipationRole.OBSERVER)
    ui_state.logout()
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await ui_user.should_see(game_name)

    await tick(ui_user, ui_state.translate("group.filter_observer"))
    await ui_user.should_see(game_name)


async def test_opening_a_group_closes_the_other_group(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Opening a group closes the area listing the games of another group."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    first_group_name = unique_name("group1")
    second_group_name = unique_name("group2")
    first_game_name = unique_name("game1")
    second_game_name = unique_name("game2")
    first_group_id = ui_state.create_group(first_group_name)
    second_group_id = ui_state.create_group(second_group_name)
    ui_state.create_game(first_game_name, group_id=first_group_id)
    ui_state.create_game(second_game_name, group_id=second_group_id)
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, first_group_name)
    await ui_user.should_see(
        ui_state.translate("group.opened", name=first_group_name)
    )
    await ui_user.should_see(first_game_name)

    await click_on(ui_user, second_group_name)
    await ui_user.should_see(
        ui_state.translate("group.opened", name=second_group_name)
    )
    await ui_user.should_see(second_game_name)
    await ui_user.should_not_see(
        ui_state.translate("group.opened", name=first_group_name)
    )
    await ui_user.should_not_see(first_game_name)


async def test_a_protected_group_asks_for_its_password(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A wrong group password is reported and the right one opens it."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    ui_state.create_group(group_name, password="secret")
    ui_state.logout()
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "wrong")
    await press(ui_user, ui_state.translate("common.ok"))
    await notified(ui_user, ui_state.translate("group.wrong_password", reason=""))

    await click_on(ui_user, group_name)
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "secret")
    await press(ui_user, ui_state.translate("common.ok"))
    await ui_user.should_see(
        ui_state.translate("group.opened", name=group_name), retries=50
    )


async def test_an_administrator_opens_the_group_and_can_edit_it(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Clicking an administered group opens it with its management action."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    ui_state.create_group(group_name)
    await ui_user.open("/")

    await click_on(ui_user, group_name)

    await ui_user.should_see(
        ui_state.translate("group.opened", name=group_name), retries=50
    )
    await ui_user.should_see(ui_state.translate("group.edit"))


async def test_the_management_window_protects_a_group_and_assigns_an_admin(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The management window saves a confirmed password, an image and an administrator."""
    username = unique_name("player")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.create_account(username, "secret")
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await ui_user.should_see(
        ui_state.translate("group.manage_title", name=group_name)
    )
    await fill(ui_user, ui_state.translate("new_group.administrators"), [username])
    ui_user.find("manage-group-image").click()
    ui_user.find("group:blue:guild").click()
    await press(ui_user, ui_state.translate("common.confirm"))
    assert ui_state.config.group_illustration(group_id) is None
    await press(ui_user, ui_state.translate("common.set_optional_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.save"))

    await notified(ui_user, ui_state.translate("group.password_updated"))
    await notified(ui_user, ui_state.translate("group.illustration_saved"))
    assert ui_state.config.group_illustration(group_id) == "group:blue:guild"
    assert any(u.username == username and group_id in u.managed_groups for u in ui_state.users)
    await eventually(
        lambda: (group := ui_state.group(group_id)) is not None
        and group.requires_password
    )


async def test_the_management_window_removes_a_password(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Password protection can be removed."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name, password="secret")
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "secret")
    await press(ui_user, ui_state.translate("common.ok"))
    await press(ui_user, ui_state.translate("group.edit"))
    await press(ui_user, ui_state.translate("group.remove_password"))
    await notified(ui_user, ui_state.translate("group.password_updated"))
    await eventually(
        lambda: (group := ui_state.group(group_id)) is not None
        and not group.requires_password
    )


async def test_the_group_image_opens_the_illustration_picker(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The illustration chosen for a group is stored by the frontend."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name)
    illustration = "group:blue:castle"
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await ui_user.should_see("edit-group-image")
    ui_user.find("edit-group-image").click()
    ui_user.find(illustration).click()
    await press(ui_user, ui_state.translate("common.save"))

    await notified(ui_user, ui_state.translate("group.illustration_saved"))
    assert ui_state.config.group_illustration(group_id) == illustration


async def test_a_group_is_deleted_after_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Deleting a group asks for a confirmation first."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await press(ui_user, ui_state.translate("group.delete"))
    await ui_user.should_see(
        ui_state.translate("group.confirm_delete", name=group_name)
    )
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("group.deleted", name=group_name))
    assert ui_state.group(group_id) is None


async def test_cancelling_the_deletion_keeps_the_group(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Refusing the confirmation leaves the group on the server."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await press(ui_user, ui_state.translate("group.delete"))
    await ui_user.should_see(
        ui_state.translate("group.confirm_delete", name=group_name)
    )
    await press(ui_user, ui_state.translate("common.cancel"))

    await ui_user.should_see(
        ui_state.translate("group.manage_title", name=group_name)
    )
    assert ui_state.group(group_id) is not None


# ---------------------------------------------------------------------- #
# Games
# ---------------------------------------------------------------------- #
async def test_clicking_a_game_shows_its_details(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The area opened below a game shows its state and its actions."""
    ui_state.connect(running_server.host, running_server.port)
    name = unique_name("game")
    ui_state.create_game(name, max_players=2)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)

    await eventually(lambda: shows_button(ui_user, ui_state.translate("game.play")))
    assert shows_button(ui_user, ui_state.translate("game.spectate"))
    await ui_user.should_see(
        f"{ui_state.translate('game.state')}: "
        f"{ui_state.translate('game.state_pending')}"
    )
    # The creator of a game sees its participants.
    await ui_user.should_see(ui_state.translate("game.no_participant"))
    await click_on(ui_user, name)
    await eventually(
        lambda: not shows_button(ui_user, ui_state.translate("game.play"))
    )


async def test_opening_a_game_closes_the_other_game_details(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Opening a game closes the details area of any other opened game."""
    ui_state.connect(running_server.host, running_server.port)
    first_name = unique_name("first_game")
    second_name = unique_name("second_game")
    first_id = ui_state.create_game(first_name, max_players=2)
    second_id = ui_state.create_game(second_name, max_players=2)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, first_name)
    await eventually(lambda: ui_state.open_games == {first_id})

    await click_on(ui_user, second_name)
    await eventually(
        lambda: ui_state.open_games == {second_id}
        and shows_button(ui_user, ui_state.translate("game.play"))
    )
    assert ui_state.open_games == {second_id}


async def test_opening_a_game_keeps_all_game_squares_rendered(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Opening one game displays its details while all game squares stay visible."""
    ui_state.connect(running_server.host, running_server.port)
    first_name = unique_name("first_game")
    second_name = unique_name("second_game")
    third_name = unique_name("third_game")
    ui_state.create_game(first_name, max_players=2)
    ui_state.create_game(second_name, max_players=2)
    ui_state.create_game(third_name, max_players=2)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await ui_user.should_see(first_name)
    await ui_user.should_see(second_name)
    await ui_user.should_see(third_name)

    await click_on(ui_user, first_name)
    await eventually(lambda: shows_button(ui_user, ui_state.translate("game.play")))

    await ui_user.should_see(first_name)
    await ui_user.should_see(second_name)
    await ui_user.should_see(third_name)


async def test_the_participants_of_a_game_created_by_another_are_hidden(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A visitor does not see the participants of a game created by another."""
    other_session = FrontendSession()
    try:
        other_session.connect(running_server.host, running_server.port)
        name = unique_name("game")
        other_session.create_game(name)
        ui_state.connect(running_server.host, running_server.port)
        ui_state.orphan_games_expanded = True
        await ui_user.open("/")

        await click_on(ui_user, name)

        await ui_user.should_see(
            ui_state.translate("game.participants_unavailable")
        )
    finally:
        other_session.disconnect()


async def test_a_game_is_joined_and_left(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Playing a game opens the simulated game window, and leaving works."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.play"))

    await ui_user.should_see(
        ui_state.translate("game.simulated_player_title"), retries=50
    )
    assert ui_state.participation(game_id) is ParticipationRole.PLAYER
    await press(ui_user, ui_state.translate("common.close"))
    await ui_user.should_see(ui_state.translate("game.you_play"))
    await ui_user.should_see(ADMIN_USERNAME)
    await ui_user.should_see(ui_state.translate("game.role_player"))
    assert not shows_button(ui_user, ui_state.translate("game.ban"))

    await press(ui_user, ui_state.translate("game.leave"))
    await notified(ui_user, ui_state.translate("game.left", name=name))
    assert ui_state.participation(game_id) is None


async def test_a_game_is_watched(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Spectating a game opens the simulated spectator window."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.spectate"))

    await ui_user.should_see(
        ui_state.translate("game.simulated_spectator_title"), retries=50
    )
    assert ui_state.participation(game_id) is ParticipationRole.OBSERVER
    await press(ui_user, ui_state.translate("common.close"))
    await ui_user.should_see(ADMIN_USERNAME)
    await ui_user.should_see(ui_state.translate("game.role_observer"))


async def test_a_participant_is_banned_from_the_game_details(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An administrator can ban another participant directly from the game details list."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    other_username = unique_name("other")
    ui_state.create_account(other_username, "password")

    other_session = FrontendSession()
    try:
        other_session.connect(running_server.host, running_server.port)
        other_session.login(other_username, "password")
        name = unique_name("game")
        game_id = ui_state.create_game(name, max_players=2)
        ui_state.join_game(game_id, ParticipationRole.PLAYER)
        other_session.join_game(game_id, ParticipationRole.OBSERVER)
        ui_state.orphan_games_expanded = True
        await ui_user.open("/")

        await click_on(ui_user, name)
        await ui_user.should_see(ADMIN_USERNAME)
        await ui_user.should_see(other_username)
        assert shows_button(ui_user, ui_state.translate("game.ban"))

        await press(ui_user, ui_state.translate("game.ban"))
        await ui_user.should_see(
            ui_state.translate("game.confirm_kick", name=other_username)
        )
        await press(ui_user, ui_state.translate("common.confirm"))
        await notified(ui_user, ui_state.translate("game.kicked"))
        await eventually(
            lambda: (game := ui_state.game(game_id)) is not None
            and game.observers_count == 0
        )
        assert len(ui_state.participants(game_id)) == 1
        assert not shows_button(ui_user, ui_state.translate("game.ban"))
    finally:
        other_session.disconnect()


async def test_a_protected_game_asks_for_its_password(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A wrong game password is reported, and cancelling joins nothing."""
    ui_state.connect(running_server.host, running_server.port)
    name = unique_name("game")
    game_id = ui_state.create_game(name, password="secret")
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.play"))
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "wrong")
    await press(ui_user, ui_state.translate("common.ok"))
    await notified(ui_user, failure(ui_state, "game.join_failed"))

    await press(ui_user, ui_state.translate("game.play"))
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await press(ui_user, ui_state.translate("common.cancel"))
    assert ui_state.participation(game_id) is None

    await press(ui_user, ui_state.translate("game.play"))
    await wait_for_button(ui_user, ui_state.translate("common.ok"))
    await fill(ui_user, ui_state.translate("connection.password"), "secret")
    await press(ui_user, ui_state.translate("common.ok"))
    await ui_user.should_see(
        ui_state.translate("game.simulated_player_title"), retries=50
    )


async def test_a_game_is_driven_from_its_management_window(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The management window starts a game and stops it after confirmation."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.manage"))
    await ui_user.should_see(ui_state.translate("game.manage_title", name=name))
    await press(ui_user, ui_state.translate("game.start"))
    await notified(
        ui_user, ui_state.translate("game.controlled", action="START")
    )
    assert _game_state(ui_state, game_id) is GameState.IN_PROGRESS

    await press(ui_user, ui_state.translate("game.manage"))
    await press(ui_user, ui_state.translate("game.stop"))
    await ui_user.should_see(ui_state.translate("game.confirm_stop", name=name))
    await press(ui_user, ui_state.translate("common.confirm"))
    await notified(ui_user, ui_state.translate("game.controlled", action="STOP"))
    assert _game_state(ui_state, game_id) is GameState.FINISHED


async def test_a_game_without_enough_players_cannot_be_started(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The `Start` command stays disabled below the minimum of players."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, min_players=2, max_players=4)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await ui_user.should_see(ui_state.translate("game.min_players", minimum=2))
    await press(ui_user, ui_state.translate("game.manage"))
    await ui_user.should_see(ui_state.translate("game.manage_title", name=name))
    await ui_user.should_see(
        ui_state.translate("game.not_enough_players", minimum=2, count=1)
    )
    assert not await button_enabled(ui_user, ui_state.translate("game.start"))
    assert await button_enabled(ui_user, ui_state.translate("game.stop"))


async def test_the_management_window_follows_the_state_of_the_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The commands that do not apply to the state of the game are greyed out."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.control_game(game_id, GameAction.START)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    # Keep the game visible once it is stopped, to check its commands then.
    await toggle_switch(ui_user, ui_state.translate("home.show_finished_games"))
    start = ui_state.translate("game.start")
    pause = ui_state.translate("game.pause")
    resume = ui_state.translate("game.resume")
    stop = ui_state.translate("game.stop")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.manage"))
    await ui_user.should_see(ui_state.translate("game.manage_title", name=name))
    assert not await button_enabled(ui_user, start)
    assert await button_enabled(ui_user, pause)
    assert not await button_enabled(ui_user, resume)
    assert await button_enabled(ui_user, stop)

    await press(ui_user, pause)
    await notified(ui_user, ui_state.translate("game.controlled", action="PAUSE"))
    await press(ui_user, ui_state.translate("game.manage"))
    assert not await button_enabled(ui_user, start)
    assert not await button_enabled(ui_user, pause)
    assert await button_enabled(ui_user, resume)
    assert await button_enabled(ui_user, stop)

    await press(ui_user, stop)
    await press(ui_user, ui_state.translate("common.confirm"))
    await notified(ui_user, ui_state.translate("game.controlled", action="STOP"))
    await eventually(lambda: _game_state(ui_state, game_id) is GameState.FINISHED)
    assert not await button_enabled(ui_user, ui_state.translate("game.manage"))


async def test_a_refused_game_action_is_reported(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An action made obsolete while the management window is open is reported.

    The window enables its commands from the state of the game when it opens,
    so a game started meanwhile by another client is refused a second start.
    """
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.manage"))
    await ui_user.should_see(ui_state.translate("game.manage_title", name=name))
    other = FrontendSession()
    other.connect(running_server.host, running_server.port)
    try:
        other.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        other.control_game(game_id, GameAction.START)
    finally:
        other.disconnect()
    await press(ui_user, ui_state.translate("game.start"))

    await notified(ui_user, failure(ui_state, "game.control_failed"))


# ---------------------------------------------------------------------- #
# Finished games
# ---------------------------------------------------------------------- #
def _create_finished_game(
    ui_state: ApplicationState, running_server: ServerHandle
) -> str:
    """Creates a finished orphan game, authenticated as the administrator.

    Args:
        ui_state (ApplicationState): The state displayed by the browser.
        running_server (ServerHandle): The running multiplayer server.

    Returns:
        str: The name of the finished game.
    """
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    ui_state.control_game(game_id, GameAction.START)
    ui_state.control_game(game_id, GameAction.STOP)
    assert _game_state(ui_state, game_id) is GameState.FINISHED
    return name


async def test_a_basic_profile_has_no_switch_and_hides_finished_games(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A guest never gets the switch and never sees finished games."""
    name = _create_finished_game(ui_state, running_server)
    ui_state.logout()
    await ui_user.open("/")

    await ui_user.should_not_see(ui_state.translate("home.show_finished_games"))
    await ui_user.should_not_see(name)
    assert ui_state.show_finished_games is False


async def test_an_authenticated_profile_hides_finished_games_by_default(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Authenticated users get a switch, initially off, hiding finished games."""
    name = _create_finished_game(ui_state, running_server)
    await ui_user.open("/")

    await ui_user.should_not_see(ui_state.translate("home.show_finished_games"))
    ui_user.find("home.orphan_games_toggle").click()
    await ui_user.should_see(ui_state.translate("home.show_finished_games"))
    await ui_user.should_not_see(name)
    assert ui_state.show_finished_games is False


async def test_group_finished_games_are_independent(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A group switch leaves other groups and orphan games unchanged."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("group")
    first = ui_state.create_group(name)
    second = ui_state.create_group(unique_name("other"))
    await ui_user.open("/")
    await click_on(ui_user, name)
    await toggle_switch(ui_user, ui_state.translate("home.show_finished_games"))
    assert ui_state.shows_finished_games_in(first)
    assert not ui_state.shows_finished_games_in(second)
    assert not ui_state.show_finished_games


async def test_the_switch_shows_and_hides_finished_games(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Turning the switch on reveals finished games, off hides them again."""
    name = _create_finished_game(ui_state, running_server)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    label = ui_state.translate("home.show_finished_games")

    await toggle_switch(ui_user, label)
    await ui_user.should_see(name)
    assert ui_state.show_finished_games is True

    await toggle_switch(ui_user, label)
    await ui_user.should_not_see(name)
    assert ui_state.show_finished_games is False


async def test_no_delete_action_when_deletion_is_disabled(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An administrator cannot delete a finished game by default."""
    name = _create_finished_game(ui_state, running_server)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await toggle_switch(ui_user, ui_state.translate("home.show_finished_games"))
    await click_on(ui_user, name)

    await ui_user.should_not_see(ui_state.translate("game.delete"))


async def test_an_administrator_can_delete_a_finished_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The delete action asks for confirmation and removes the game."""
    name = _create_finished_game(ui_state, running_server)
    ui_state.session.set_server_config(finished_game_deletion_allowed=True)
    ui_state.refresh()
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await toggle_switch(ui_user, ui_state.translate("home.show_finished_games"))
    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.delete"))
    await ui_user.should_see(ui_state.translate("game.confirm_delete", name=name))
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("game.deleted", name=name))
    assert name not in {game.name for game in ui_state.session.list_games()}


# ---------------------------------------------------------------------- #
# Pending games
# ---------------------------------------------------------------------- #
def _create_pending_game(
    ui_state: ApplicationState, running_server: ServerHandle
) -> str:
    """Creates a pending orphan game, authenticated as the administrator.

    Args:
        ui_state (ApplicationState): The state displayed by the browser.
        running_server (ServerHandle): The running multiplayer server.

    Returns:
        str: The name of the pending game.
    """
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2)
    ui_state.join_game(game_id, ParticipationRole.PLAYER)
    assert _game_state(ui_state, game_id) is GameState.PENDING
    return name


async def test_no_pending_deletion_action_when_deletion_is_disabled(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An administrator cannot delete a pending game by default."""
    name = _create_pending_game(ui_state, running_server)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)

    await ui_user.should_not_see(ui_state.translate("game.delete"))


async def test_an_administrator_can_delete_a_pending_game(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The delete action asks for confirmation and removes the pending game."""
    name = _create_pending_game(ui_state, running_server)
    ui_state.session.set_server_config(pending_game_deletion_allowed=True)
    ui_state.refresh()
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.delete"))
    await ui_user.should_see(
        ui_state.translate("game.confirm_delete_pending", name=name)
    )
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("game.deleted", name=name))
    assert name not in {game.name for game in ui_state.session.list_games()}

@pytest.mark.parametrize("actor", ["admin", "manager", "creator", "other_manager", "player"])
async def test_game_image_permissions(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle, actor: str
) -> None:
    """Only the creator and administrators responsible for this game may edit it."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    group_id = ui_state.create_group(unique_name("group"))
    username = unique_name("player")
    manager = actor in ("manager", "other_manager")
    ui_state.create_account(
        username, "secret", role=UserRole.GROUP_ADMIN if manager else UserRole.PLAYER
    )
    if manager:
        managed = group_id if actor == "manager" else ui_state.create_group(unique_name("other"))
        ui_state.assign_group_administrators(managed, [username])
    if actor == "creator":
        ui_state.logout()
        ui_state.login(username, "secret")
    game_id = ui_state.create_game(unique_name("game"), group_id=group_id)
    if actor not in ("admin", "creator"):
        ui_state.logout()
        ui_state.login(username, "secret")
    original, replacement = "group:red:guild", "game:blue:race"
    ui_state.config.set_group_illustration(group_id, original)
    ui_state.open_groups = {group_id}
    ui_state.open_games = {game_id}
    await ui_user.open("/")
    await ui_user.should_see(ui_state.translate("game.state") + ": " + ui_state.translate("game.state_pending"))
    if actor in ("player", "other_manager"):
        await ui_user.should_not_see("edit-game-image")
        return
    ui_user.find("edit-game-image").click()
    ui_user.find(replacement).click()
    await press(ui_user, ui_state.translate("common.save"))
    await notified(ui_user, ui_state.translate("game.illustration_saved"))
    assert ui_state.config.game_illustration(game_id) == replacement
    assert ui_state.config.group_illustration(group_id) == original


async def test_guest_game_image_dismissal_and_permission_change(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A guest may edit their orphan game only during the creating session."""
    ui_state.connect(running_server.host, running_server.port)
    name = unique_name("game")
    game_id = ui_state.create_game(name)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    await click_on(ui_user, name)
    await ui_user.should_see("edit-game-image")
    ui_user.find("edit-game-image").click()
    image = "game:blue:tiles"
    ui_user.find(image).click()
    await press(ui_user, ui_state.translate("common.cancel"))
    assert ui_state.config.game_illustration(game_id) is None
    ui_user.find("edit-game-image").click()
    ui_user.find(image).click()
    ui_state.disconnect()
    ui_state.connect(running_server.host, running_server.port)
    await press(ui_user, ui_state.translate("common.save"))
    assert ui_state.config.game_illustration(game_id) is None


async def test_new_game_previews_group_image_without_copying_it(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Switching groups updates the preview and keeps inheritance on creation."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    first, second = "group:green:tree", "group:red:ship"
    groups = [
        ui_state.create_group(unique_name("group"), illustration=image)
        for image in (first, second)
    ]
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("home.new_game"))
    await ui_user.should_see("new-game-image")
    button = next(iter(ui_user.find("new-game-image").elements))
    preview = next(child for child in button if isinstance(child, ui.image))
    for group_id, image in zip(groups, (first, second), strict=True):
        await fill(ui_user, ui_state.translate("new_game.group"), group_id)
        assert preview.source == ui_state.assets.illustration_url(image)
    name = unique_name("game")
    await fill(ui_user, ui_state.translate("new_game.name"), name)
    await press(ui_user, ui_state.translate("common.create"))
    await notified(ui_user, ui_state.translate("new_game.created", name=name))
    game = next(game for game in ui_state.games if game.name == name)
    assert ui_state.config.game_illustration(game.game_id) is None
    assert ui_state.illustration_of_game(game) == second
