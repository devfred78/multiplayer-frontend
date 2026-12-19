"""Tests of the state shared by the whole user interface.

These tests run the state against a real multiplayer server, so they check
both the exchanges with the server and what the interface would display.
"""

import contextlib
import json
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    free_port,
    start_server,
    unique_name,
)
from multiplayer.client import GameClient
from multiplayer.save import SaveFormat

from multiplayer_frontend import constants
from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.constants import (
    AccessLevel,
    GameAction,
    MainAreaMode,
    ParticipationRole,
    UserRole,
)
from multiplayer_frontend.exceptions import ServerCommunicationError
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState

StateFactory = Callable[[FrontendSession | None], ApplicationState]


@pytest.fixture
def state(state_factory: StateFactory) -> ApplicationState:
    """Provides a disconnected state using temporary files.

    Args:
        state_factory (StateFactory): The builder of application states.

    Returns:
        ApplicationState: The built state.
    """
    return state_factory(None)


@pytest.fixture
def connected_state(
    state_factory: StateFactory, running_server: ServerHandle
) -> ApplicationState:
    """Provides a state connected to a multiplayer server.

    Args:
        state_factory (StateFactory): The builder of application states.
        running_server (ServerHandle): The running server.

    Returns:
        ApplicationState: The state, at the `BASE` access level.
    """
    built = state_factory(None)
    built.connect(running_server.host, running_server.port)
    return built


@pytest.fixture
def admin_state(connected_state: ApplicationState) -> ApplicationState:
    """Provides a state authenticated as the server administrator.

    Args:
        connected_state (ApplicationState): The connected state.

    Returns:
        ApplicationState: The state, at the `ADMIN` access level.
    """
    connected_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    return connected_state


# ---------------------------------------------------------------------- #
# Connection
# ---------------------------------------------------------------------- #
def test_a_new_state_is_disconnected(state: ApplicationState) -> None:
    """A state starts disconnected, in "Home" mode and with no data."""
    assert state.is_connected is False
    assert state.access_level is AccessLevel.OPEN
    assert state.mode is MainAreaMode.HOME
    assert state.groups == []
    assert state.games == []
    assert state.server_config is None


def test_connecting_loads_the_data_of_the_server(
    connected_state: ApplicationState,
) -> None:
    """Connecting reads the groups and the games of the server."""
    assert connected_state.is_connected is True
    assert connected_state.access_level is AccessLevel.BASE
    assert connected_state.groups == []
    assert connected_state.games == []


def test_connecting_remembers_the_server(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A successful connection is stored in the configuration file."""
    stored = connected_state.config.server

    assert stored["host"] == running_server.host
    assert stored["port"] == running_server.port
    assert stored["use_tls"] is False


def test_the_stored_server_is_used_again_on_start(
    connected_state: ApplicationState, state_factory: StateFactory
) -> None:
    """A restarted frontend reconnects to the server it was using."""
    connected_state.disconnect()
    restarted = state_factory(None)

    assert restarted.reconnect_last_server() is True
    assert restarted.is_connected is True
    restarted.disconnect()


def test_reconnecting_without_a_stored_server_does_nothing(
    state: ApplicationState,
) -> None:
    """Without a usable stored server, the frontend stays disconnected."""
    state.config.remember_server("127.0.0.1", 1)

    assert state.reconnect_last_server() is False
    assert state.is_connected is False


def test_reconnecting_ignores_an_incomplete_stored_server(
    state: ApplicationState, config_path: Path
) -> None:
    """A configuration without a stored address is ignored."""
    server_path = state.config.path
    stored = json.loads(server_path.read_text(encoding="utf-8"))
    stored["server"]["host"] = ""
    server_path.write_text(json.dumps(stored), encoding="utf-8")
    reloaded = ApplicationState(
        config=FrontendConfig(config_path),
        translator=state.translator,
        assets=state.assets,
    )

    assert reloaded.reconnect_last_server() is False


def test_reconnecting_uses_the_server_of_a_migrated_legacy_file(
    config_path: Path, running_server: ServerHandle, state_factory: StateFactory
) -> None:
    """A former single file is migrated, then its server is reconnected to."""
    config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "server": {"host": running_server.host, "port": running_server.port},
            }
        ),
        encoding="utf-8",
    )
    migrated = state_factory(None)

    assert not config_path.exists()
    assert config_path.with_name("frontend-server.json").exists()
    assert migrated.reconnect_last_server() is True
    assert migrated.is_connected is True
    migrated.disconnect()


def test_disconnecting_forgets_the_data_of_the_server(
    admin_state: ApplicationState,
) -> None:
    """Disconnecting empties everything read from the server."""
    admin_state.create_group(unique_name("group"))

    admin_state.disconnect()

    assert admin_state.groups == []
    assert admin_state.games == []
    assert admin_state.server_config is None
    assert admin_state.connected_users is None
    assert admin_state.mode is MainAreaMode.HOME


def test_connecting_to_another_server_forgets_the_data_of_the_first(
    admin_state: ApplicationState,
) -> None:
    """Nothing read from a server remains once another one is connected."""
    admin_state.create_group(unique_name("group"))
    admin_state.orphan_games_expanded = True
    factory_revision = admin_state.factory_revision
    assert admin_state.groups

    with contextlib.contextmanager(start_server)(name="Other server") as other:
        admin_state.connect(other.host, other.port)

        assert admin_state.is_connected is True
        assert admin_state.groups == []
        assert admin_state.server_config is None
        assert admin_state.orphan_games_expanded is False
        assert admin_state.mode is MainAreaMode.HOME
        assert admin_state.factory_revision > factory_revision
        admin_state.disconnect()


def test_a_failed_connection_leaves_no_data_of_the_previous_server(
    admin_state: ApplicationState,
) -> None:
    """The data of the former server are dropped even if the new one fails."""
    admin_state.create_group(unique_name("group"))

    with pytest.raises(ServerCommunicationError):
        admin_state.connect("127.0.0.1", free_port())

    assert admin_state.is_connected is False
    assert admin_state.groups == []
    assert admin_state.games == []


def test_the_first_connection_binds_the_existing_profile_to_the_server(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The data stored before the identifiers existed are kept."""
    profile = connected_state.config.active_profile

    assert len(connected_state.config.profiles) == 1
    assert profile.instance_id == running_server.server.instance_id
    assert (profile.host, profile.port) == (running_server.host, running_server.port)


def test_each_server_has_its_own_profile(connected_state: ApplicationState) -> None:
    """The data of a server are found again when it is connected again."""
    config = connected_state.config
    first_id = config.active_profile_id
    config.set_group_illustration("group-1", "first.webp")

    with contextlib.contextmanager(start_server)(name="Other server") as other:
        connected_state.connect(other.host, other.port)

        assert len(config.profiles) == 2
        assert config.active_profile_id != first_id
        assert config.active_profile.instance_id == other.server.instance_id
        assert config.group_illustration("group-1") is None
        config.set_group_illustration("group-1", "second.webp")
        connected_state.disconnect()

    first = config.profile(first_id)
    connected_state.connect(first.host, first.port)

    assert config.active_profile_id == first_id
    assert len(config.profiles) == 2
    assert config.group_illustration("group-1") == "first.webp"
    connected_state.disconnect()


def test_a_server_is_recognised_when_its_address_changes(
    state_factory: StateFactory, tmp_path: Path
) -> None:
    """The profile follows the identifier of the server, not its address."""
    save_file = tmp_path / "moving.json"
    built = state_factory(None)
    arguments: dict[str, Any] = {
        "name": "Moving server",
        "persistence_mode": SaveFormat.JSON,
        "persistence_path": save_file,
    }
    with contextlib.contextmanager(start_server)(**arguments) as before:
        built.connect(before.host, before.port)
        profile_id = built.config.active_profile_id
        built.config.set_group_illustration("group-1", "kept.webp")
        built.disconnect()

    with contextlib.contextmanager(start_server)(**arguments) as after:
        assert after.port != before.port
        built.connect(after.host, after.port)

        assert built.config.active_profile_id == profile_id
        assert len(built.config.profiles) == 1
        assert built.config.active_profile.port == after.port
        assert built.config.group_illustration("group-1") == "kept.webp"
        built.disconnect()


def test_a_reinstalled_server_does_not_inherit_the_data_of_the_former_one(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Another identifier at the same address makes another profile."""
    config = connected_state.config
    config.set_group_illustration("group-1", "former.webp")
    connected_state.disconnect()
    running_server.run(running_server.server.stop())

    with contextlib.contextmanager(start_server)(name="Reinstalled") as fresh:
        config.remember_server(fresh.host, fresh.port)
        connected_state.connect(fresh.host, fresh.port)

        assert len(config.profiles) == 2
        assert config.group_illustration("group-1") is None
        connected_state.disconnect()


def test_switching_profile_reconnects_to_the_server_of_the_profile(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A known server is reached again from its profile, without any typing."""
    config = connected_state.config
    first_id = config.active_profile_id
    config.set_group_illustration("group-1", "first.webp")

    with contextlib.contextmanager(start_server)(name="Other server") as other:
        connected_state.connect(other.host, other.port)
        second_id = config.active_profile_id
        assert connected_state.session.port == other.port

        connected_state.switch_profile(first_id)

        assert connected_state.session.port == running_server.port
        assert config.active_profile_id == first_id
        assert config.group_illustration("group-1") == "first.webp"
        assert connected_state.is_connected is True

        connected_state.switch_profile(second_id)
        assert connected_state.session.port == other.port
        connected_state.disconnect()


def test_switching_profile_uses_the_stored_server_password(
    state_factory: StateFactory, password_server: ServerHandle
) -> None:
    """The password of a protected server is not asked again."""
    built = state_factory(None)
    built.connect(
        password_server.host, password_server.port, password="server-secret"
    )
    protected = built.config.active_profile_id
    built.disconnect()
    with contextlib.contextmanager(start_server)(name="Open") as other:
        built.connect(other.host, other.port)
        assert built.config.active_profile_id != protected

        built.switch_profile(protected)

        assert built.is_connected is True
        assert built.config.active_profile_id == protected
        built.disconnect()


def test_switching_to_an_unknown_profile_is_refused(
    connected_state: ApplicationState,
) -> None:
    """Nothing changes when the profile does not exist."""
    with pytest.raises(ValueError):
        connected_state.switch_profile("missing")

    assert connected_state.is_connected is True


def test_the_profile_revision_only_changes_with_the_server(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The pages reload for another server, not for a mere reconnection."""
    revision = connected_state.profile_revision
    assert revision > 0

    connected_state.connect(running_server.host, running_server.port)
    assert connected_state.profile_revision == revision

    with contextlib.contextmanager(start_server)(name="Other server") as other:
        connected_state.connect(other.host, other.port)
        assert connected_state.profile_revision == revision + 1
        connected_state.disconnect()


def test_the_state_is_switching_only_while_connecting(
    state_factory: StateFactory, running_server: ServerHandle
) -> None:
    """The pages are told not to refresh while the data are replaced."""
    built = state_factory(None)
    seen: list[bool] = []
    original = built.session.connect

    def spy(*arguments: Any, **keywords: Any) -> None:
        seen.append(built.switching)
        original(*arguments, **keywords)

    built.session.connect = spy  # type: ignore[method-assign]
    assert built.switching is False

    built.connect(running_server.host, running_server.port)

    assert seen == [True]
    assert built.switching is False
    built.disconnect()


def test_the_open_pages_are_counted(state: ApplicationState) -> None:
    """A change of server can tell how many pages it concerns."""
    state.page_opened("first")
    state.page_opened("second")
    state.page_opened("second")

    assert state.other_pages("first") == 1
    assert state.other_pages("unknown") == 2
    state.page_closed("second")
    state.page_closed("second")
    assert state.other_pages("first") == 0


def test_the_name_of_the_server_falls_back_to_its_address(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Below the administration level, the address names the server."""
    expected = f"{running_server.host}:{running_server.port}"

    assert connected_state.server_display_name == expected


def test_the_name_advertised_on_the_network_names_the_server(
    state_factory: StateFactory, running_server: ServerHandle
) -> None:
    """A name found by the discovery is used as the name of the server."""
    built = state_factory(None)
    built.connect(running_server.host, running_server.port, name="Discovered")
    try:
        assert built.server_display_name == "Discovered"
    finally:
        built.disconnect()


def answering_discovery(
    monkeypatch: pytest.MonkeyPatch, *answers: dict[str, Any]
) -> None:
    """Enables the name discovery request and fixes the answers it receives.

    Args:
        monkeypatch (pytest.MonkeyPatch): The patching fixture.
        *answers (dict[str, Any]): The answers of the servers, in the format
            of `multiplayer.client.GameClient.discover`.
    """
    monkeypatch.setattr(constants, "SERVER_NAME_DISCOVERY_TIMEOUT", 0.1)
    monkeypatch.setattr(
        GameClient, "discover", classmethod(lambda cls, **_: list(answers))
    )


def test_an_unknown_name_is_asked_through_the_discovery(
    monkeypatch: pytest.MonkeyPatch,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """Below the administration level, the server advertises its name."""
    answering_discovery(
        monkeypatch,
        {"name": "Elsewhere", "host": "192.168.1.20", "port": running_server.port},
        {"name": "Local", "host": running_server.host, "port": running_server.port},
    )
    built = state_factory(None)
    built.connect("localhost", running_server.port)
    try:
        assert built.access_level is AccessLevel.BASE
        assert built.server_display_name == "Local"
        assert built.config.server["name"] == "Local"
    finally:
        built.disconnect()


def test_the_answers_of_other_servers_do_not_name_the_server(
    monkeypatch: pytest.MonkeyPatch,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """Only an answer matching the address of the server gives its name."""
    answering_discovery(
        monkeypatch,
        {"name": "Same host", "host": running_server.host, "port": 1},
        {"name": "Same port", "host": "192.168.1.20", "port": running_server.port},
    )
    built = state_factory(None)
    built.connect(running_server.host, running_server.port)
    try:
        expected = f"{running_server.host}:{running_server.port}"
        assert built.server_display_name == expected
        assert built.config.server["name"] == ""
    finally:
        built.disconnect()


def test_an_administrator_reads_the_real_name_of_the_server(
    admin_state: ApplicationState,
) -> None:
    """An administrator reads the name and the status of the server."""
    assert admin_state.server_display_name == "Test server"
    assert admin_state.server_info is not None
    assert admin_state.server_config is not None
    assert admin_state.connected_users is not None


def test_the_site_name_is_frontend_without_a_connection(
    state: ApplicationState,
) -> None:
    """A disconnected frontend shows `frontend` until a name is configured."""
    assert state.default_site_name == "frontend"
    assert state.site_name == "frontend"


def test_the_site_name_follows_the_connected_server(
    connected_state: ApplicationState, admin_state: ApplicationState
) -> None:
    """Without a configured name, the server names the site."""
    assert connected_state.site_name == connected_state.server_display_name
    assert admin_state.site_name == "Test server"


def test_a_configured_site_name_overrides_the_server_name(
    admin_state: ApplicationState,
) -> None:
    """A configured name is used whether the frontend is connected or not."""
    admin_state.config.site_name = "My site"

    assert admin_state.site_name == "My site"
    admin_state.disconnect()
    assert admin_state.site_name == "My site"


def test_an_empty_site_name_restores_the_automatic_name(
    state: ApplicationState,
) -> None:
    """Clearing the name gives the default back."""
    state.config.site_name = "My site"
    state.config.site_name = ""

    assert state.site_name == "frontend"


# ---------------------------------------------------------------------- #
# Language, accounts and profile
# ---------------------------------------------------------------------- #
def test_the_language_of_the_interface_is_stored(state: ApplicationState) -> None:
    """Choosing a language stores it and translates the texts at once."""
    state.set_language("fr")

    assert state.translator.language == "fr"
    assert state.config.language == "fr"
    assert state.translate("menu.home") == "Accueil"


def test_an_unknown_language_is_refused(state: ApplicationState) -> None:
    """A language outside the available ones is refused."""
    with pytest.raises(ValueError):
        state.set_language("de")


def test_the_language_of_an_account_is_restored_on_login(
    connected_state: ApplicationState,
) -> None:
    """The interface switches to the language stored for the account."""
    username = unique_name("player")
    connected_state.create_account(username, "secret", language="fr", avatar="wq.png")
    connected_state.set_language("en")

    connected_state.login(username, "secret")

    assert connected_state.translator.language == "fr"
    assert connected_state.config.account_avatar(username) == "wq.png"


def test_the_customisations_of_a_created_account_are_stored(
    connected_state: ApplicationState,
) -> None:
    """The language and the avatar chosen at creation are stored."""
    username = unique_name("player")

    created = connected_state.create_account(
        username, "secret", email="a@b.c", language="fr", avatar="bk.png"
    )

    assert created == username
    assert connected_state.config.account_language(username) == "fr"
    assert connected_state.config.account_avatar(username) == "bk.png"


def test_a_profile_update_reaches_the_server_and_the_configuration(
    connected_state: ApplicationState,
) -> None:
    """The password reaches the server while the avatar stays local."""
    username = unique_name("player")
    connected_state.create_account(username, "first")
    connected_state.login(username, "first")

    connected_state.update_profile(
        password="second", email="new@b.c", language="fr", avatar="wn.png"
    )

    assert connected_state.config.account_avatar(username) == "wn.png"
    assert connected_state.config.account_language(username) == "fr"
    connected_state.logout()
    connected_state.login(username, "second")


def test_a_basic_profile_never_shows_finished_games(
    connected_state: ApplicationState,
) -> None:
    """A guest connected at the BASE level has no choice about finished games."""
    assert connected_state.access_level is AccessLevel.BASE
    assert connected_state.finished_games_switch_visible is False
    assert connected_state.show_finished_games is False

    connected_state.set_show_finished_games(True)

    assert connected_state.show_finished_games is False


def test_the_choice_of_showing_finished_games_is_kept_for_an_account(
    connected_state: ApplicationState,
) -> None:
    """Only authenticated users choose, and the choice survives a logout."""
    username = unique_name("player")
    connected_state.create_account(username, "secret")
    connected_state.login(username, "secret")

    assert connected_state.finished_games_switch_visible is True
    assert connected_state.show_finished_games is False

    connected_state.set_show_finished_games(True)
    assert connected_state.show_finished_games is True
    assert connected_state.config.account_show_finished_games(username) is True

    connected_state.logout()
    assert connected_state.show_finished_games is False
    connected_state.login(username, "secret")
    assert connected_state.show_finished_games is True


def test_logging_out_goes_back_to_the_basic_level(
    admin_state: ApplicationState,
) -> None:
    """Logging out drops the administration rights and the data."""
    admin_state.logout()

    assert admin_state.access_level is AccessLevel.BASE
    assert admin_state.username is None
    assert admin_state.role is None


def test_the_role_and_the_administered_groups_are_exposed(
    admin_state: ApplicationState,
) -> None:
    """The role of the authenticated user is available to the interface."""
    assert admin_state.role is UserRole.SERVER_ADMIN
    assert admin_state.managed_groups == ()


def test_a_group_administrator_knows_the_groups_they_administer(
    admin_state: ApplicationState,
) -> None:
    """The administered groups are read from the account list after login."""
    username = unique_name("manager")
    group_id = admin_state.create_group(unique_name("group"))
    admin_state.create_account(username, "secret", role=UserRole.GROUP_ADMIN)
    admin_state.assign_group_administrators(group_id, [username])
    admin_state.logout()
    admin_state.login(username, "secret")

    assert admin_state.access_level is AccessLevel.GROUP_ADMIN
    assert admin_state.managed_groups == (group_id,)


def test_an_administrator_creates_an_account_with_a_role(
    admin_state: ApplicationState,
) -> None:
    """The role chosen by an administrator is applied to the new account."""
    username = unique_name("admin")

    admin_state.create_account(
        username, "secret", language="fr", role=UserRole.SERVER_ADMIN
    )

    accounts = {account.username: account.role for account in admin_state.users}
    assert accounts[username] is UserRole.SERVER_ADMIN
    assert admin_state.config.account_language(username) == "fr"
    assert admin_state.config.language == "en"
    admin_state.logout()
    admin_state.login(username, "secret")
    assert admin_state.access_level is AccessLevel.ADMIN


def test_an_administrator_updates_another_account(
    admin_state: ApplicationState,
) -> None:
    """Password and role reach the server, language and avatar the file."""
    username = unique_name("player")
    admin_state.create_account(username, "first")

    admin_state.update_account(
        username,
        password="second",
        role=UserRole.SERVER_ADMIN,
        language="fr",
        avatar="bk.png",
    )

    accounts = {account.username: account.role for account in admin_state.users}
    assert accounts[username] is UserRole.SERVER_ADMIN
    assert admin_state.config.account_language(username) == "fr"
    assert admin_state.config.account_avatar(username) == "bk.png"
    assert admin_state.config.language == "en"
    assert admin_state.translator.language == "en"
    admin_state.logout()
    admin_state.login(username, "second")
    assert admin_state.access_level is AccessLevel.ADMIN


def test_an_administrator_cannot_change_their_own_role(
    admin_state: ApplicationState,
) -> None:
    """Demoting oneself is refused before any request."""
    with pytest.raises(ValueError):
        admin_state.update_account(ADMIN_USERNAME, role=UserRole.PLAYER)

    assert admin_state.role is UserRole.SERVER_ADMIN


def test_a_deleted_account_is_forgotten(admin_state: ApplicationState) -> None:
    """Deleting an account removes it from the list and from the file."""
    username = unique_name("player")
    admin_state.create_account(username, "secret", avatar="bk.png")

    admin_state.delete_account(username)

    assert username not in admin_state.user_names()
    assert admin_state.config.account_avatar(username) is None


def test_a_guest_can_read_every_registered_account(
    admin_state: ApplicationState,
) -> None:
    """Every client learns the accounts and the groups they administer."""
    username = unique_name("player")
    admin_state.create_account(username, "secret")
    admin_state.logout()

    assert admin_state.access_level is AccessLevel.BASE
    assert username in admin_state.user_names()
    assert username in {user.username for user in admin_state.users}


# ---------------------------------------------------------------------- #
# Groups
# ---------------------------------------------------------------------- #
def test_a_created_group_is_displayed_with_its_illustration(
    admin_state: ApplicationState,
) -> None:
    """A created group keeps the illustration chosen for it."""
    name = unique_name("group")

    group_id = admin_state.create_group(name, illustration="Chess.png")

    assert [group.name for group in admin_state.groups] == [name]
    assert admin_state.config.group_illustration(group_id) == "Chess.png"
    assert admin_state.group(group_id) is not None


def test_a_deleted_group_is_forgotten(admin_state: ApplicationState) -> None:
    """Deleting a group removes it and its local metadata."""
    group_id = admin_state.create_group(unique_name("group"), illustration="Chess.png")

    admin_state.delete_group(group_id)

    assert admin_state.groups == []
    assert admin_state.config.group_illustration(group_id) is None


def test_the_password_of_a_group_can_be_changed(
    admin_state: ApplicationState,
) -> None:
    """A group password can be set and removed through the state."""
    group_id = admin_state.create_group(unique_name("group"))

    assert admin_state.set_group_password(group_id, "secret") is True
    assert admin_state.group_requires_password(group_id) is False

    assert admin_state.set_group_password(group_id, None) is False


def test_opening_a_protected_group_needs_its_password(
    admin_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A visitor reads the games of a protected group with its password."""
    group_id = admin_state.create_group(unique_name("group"), password="secret")
    admin_state.create_game(
        unique_name("game"), group_id=group_id, group_password="secret"
    )

    visitor = state_factory(None)
    visitor.connect(running_server.host, running_server.port)
    try:
        with pytest.raises(ServerCommunicationError):
            visitor.authorize_group(group_id, None)
        assert visitor.is_group_authorized(group_id) is False

        visitor.authorize_group(group_id, "secret")

        assert visitor.is_group_authorized(group_id) is True
        assert visitor.group_password(group_id) == "secret"
        assert len(visitor.games_of_group(group_id)) == 1
    finally:
        visitor.disconnect()


def test_the_administrators_of_a_group_are_assigned(
    admin_state: ApplicationState,
) -> None:
    """An account assigned to a group becomes a group administrator."""
    username = unique_name("player")
    admin_state.create_account(username, "secret")
    admin_state.refresh()
    group_id = admin_state.create_group(unique_name("group"))

    admin_state.assign_group_administrators(group_id, [username, "ghost"])

    accounts = {account.username: account for account in admin_state.users}
    assert accounts[username].role is UserRole.GROUP_ADMIN
    assert accounts[username].managed_groups == (group_id,)


def test_removing_a_group_administrator_preserves_other_groups(
    admin_state: ApplicationState,
) -> None:
    """Only the selected assignment is revoked."""
    username = unique_name("manager")
    admin_state.create_account(username, "secret")
    first = admin_state.create_group(unique_name("first"))
    second = admin_state.create_group(unique_name("second"))
    admin_state.assign_group_administrators(first, [username])
    admin_state.assign_group_administrators(second, [username])

    admin_state.assign_group_administrators(first, [], removed=(username,))

    account = next(user for user in admin_state.users if user.username == username)
    assert account.managed_groups == (second,)
    assert account.role is UserRole.GROUP_ADMIN


def test_assigning_no_administrator_does_nothing(
    admin_state: ApplicationState,
) -> None:
    """An empty assignment sends no request."""
    group_id = admin_state.create_group(unique_name("group"))

    admin_state.assign_group_administrators(group_id, [])
    admin_state.assign_group_administrators("", [ADMIN_USERNAME])


# ---------------------------------------------------------------------- #
# Games
# ---------------------------------------------------------------------- #
def test_a_created_game_is_remembered_as_created_by_the_user(
    admin_state: ApplicationState,
) -> None:
    """A created game is remembered, so the interface can list it."""
    game_id = admin_state.create_game(unique_name("game"), illustration="Poker.png")

    assert admin_state.created_game_ids() == (game_id,)
    assert admin_state.config.game_illustration(game_id) == "Poker.png"
    assert admin_state.game(game_id) is not None


def test_a_game_inherits_the_illustration_of_its_group(
    admin_state: ApplicationState,
) -> None:
    """A game without illustration uses the one of its group."""
    group_id = admin_state.create_group(unique_name("group"), illustration="Chess.png")
    game_id = admin_state.create_game(unique_name("game"), group_id=group_id)
    admin_state.authorize_group(group_id, None)

    game = admin_state.game(game_id)
    assert game is not None
    assert admin_state.illustration_of_game(game) == "Chess.png"
    assert admin_state.group_of_game(game_id) == group_id


def test_an_illustrated_game_keeps_its_own_illustration(
    admin_state: ApplicationState,
) -> None:
    """A game with its own illustration ignores the one of its group."""
    group_id = admin_state.create_group(unique_name("group"), illustration="Chess.png")
    game_id = admin_state.create_game(
        unique_name("game"), group_id=group_id, illustration="Poker.png"
    )

    game = admin_state.game(game_id)
    assert game is not None
    assert admin_state.illustration_of_game(game) == "Poker.png"


def test_an_orphan_game_is_listed_apart(admin_state: ApplicationState) -> None:
    """A game belonging to no group is listed as an orphan game."""
    group_id = admin_state.create_group(unique_name("group"))
    grouped = admin_state.create_game(unique_name("game"), group_id=group_id)
    orphan = admin_state.create_game(unique_name("game"))

    admin_state.refresh()

    identifiers = [game.game_id for game in admin_state.orphan_games]
    assert orphan in identifiers
    assert grouped not in identifiers
    assert admin_state.orphan_games_exact is True


def test_an_unreadable_group_makes_the_orphan_games_approximate(
    admin_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A protected group that cannot be read is reported to the interface."""
    group_id = admin_state.create_group(unique_name("group"), password="secret")
    admin_state.create_game(
        unique_name("game"), group_id=group_id, group_password="secret"
    )

    visitor = state_factory(None)
    visitor.connect(running_server.host, running_server.port)
    try:
        assert visitor.orphan_games_exact is False
        assert visitor.games_of_group(group_id) == []
    finally:
        visitor.disconnect()


def test_joining_and_leaving_a_game_is_remembered(
    admin_state: ApplicationState,
) -> None:
    """The role held in a game is remembered while the game is joined."""
    game_id = admin_state.create_game(unique_name("game"), max_players=2)

    admin_state.join_game(game_id, ParticipationRole.PLAYER)

    assert admin_state.participation(game_id) is ParticipationRole.PLAYER
    game = admin_state.game(game_id)
    assert game is not None
    assert game.players_count == 1

    admin_state.leave_game(game_id)

    assert admin_state.participation(game_id) is None


def test_the_participants_of_a_game_are_listed_to_an_administrator(
    admin_state: ApplicationState,
) -> None:
    """An administrator reads the players and the spectators of a game."""
    game_id = admin_state.create_game(unique_name("game"))
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)

    participants = admin_state.participants(game_id)

    assert [(player.name, role) for player, role in participants] == [
        (ADMIN_USERNAME, ParticipationRole.OBSERVER.value)
    ]


def test_the_participants_are_listed_to_the_creator_of_a_game(
    connected_state: ApplicationState,
) -> None:
    """The creator of a game reads its participants below the admin level."""
    game_id = connected_state.create_game(unique_name("game"))
    connected_state.join_game(game_id, ParticipationRole.PLAYER)

    assert connected_state.participants(game_id) is None
    connected_state.load_participants(game_id)

    participants = connected_state.participants(game_id)
    assert participants is not None
    assert [role for _, role in participants] == [ParticipationRole.PLAYER.value]


def test_the_participants_are_hidden_from_the_other_visitors(
    connected_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A visitor who did not create a game does not see its participants."""
    game_id = connected_state.create_game(unique_name("game"))
    connected_state.join_game(game_id, ParticipationRole.PLAYER)
    visitor = state_factory(None)
    visitor.connect(running_server.host, running_server.port)
    visitor.open_games.add(game_id)

    visitor.refresh()

    assert visitor.participants(game_id) is None


def test_the_participants_are_listed_to_an_administrator_of_the_group(
    admin_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A group administrator sees the participants of the games of the group."""
    username = unique_name("player")
    admin_state.create_account(username, "secret")
    admin_state.refresh()
    group_id = admin_state.create_group(unique_name("group"))
    admin_state.assign_group_administrators(group_id, [username])
    game_id = admin_state.create_game(unique_name("game"), group_id=group_id)
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)
    group_admin = state_factory(None)
    group_admin.connect(running_server.host, running_server.port)
    group_admin.login(username, "secret")
    group_admin.open_games.add(game_id)

    group_admin.refresh()

    participants = group_admin.participants(game_id)
    assert participants is not None
    assert [(player.name, role) for player, role in participants] == [
        (ADMIN_USERNAME, ParticipationRole.OBSERVER.value)
    ]


def test_the_participants_are_visible_to_everyone_when_allowed(
    admin_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """Every visitor sees the participants once the setting is enabled."""
    game_id = admin_state.create_game(unique_name("game"))
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)
    applied = admin_state.save_server_settings(participants_visible_to_all=True)
    assert "participants_visible_to_all" in applied
    assert admin_state.server_config is not None
    assert admin_state.server_config.participants_visible_to_all is True
    visitor = state_factory(None)
    visitor.connect(running_server.host, running_server.port)
    visitor.open_games.add(game_id)

    visitor.refresh()

    participants = visitor.participants(game_id)
    assert participants is not None
    assert [(player.name, role) for player, role in participants] == [
        (ADMIN_USERNAME, ParticipationRole.OBSERVER.value)
    ]


def test_the_games_of_a_restored_group_show_their_participants(
    state_factory: StateFactory, tmp_path: Path
) -> None:
    """A server restored from its save file still counts the participants.

    Such a server lists stale copies of the games of a group, so the frontend
    must take the counters from the list of every game.
    """
    save_file = tmp_path / "multiplayer.json"
    persistence = {
        "persistence_mode": SaveFormat.JSON,
        "persistence_path": save_file,
    }
    with contextlib.contextmanager(start_server)(**persistence) as first:
        creator = state_factory(None)
        creator.connect(first.host, first.port)
        creator.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        group_id = creator.create_group(unique_name("group"))
        game_id = creator.create_game(unique_name("game"), group_id=group_id)
        creator.save_persistence()
        creator.disconnect()

    with contextlib.contextmanager(start_server)(**persistence) as restored:
        visitor = state_factory(None)
        visitor.connect(restored.host, restored.port)
        try:
            visitor.join_game(game_id, ParticipationRole.OBSERVER)

            [game] = visitor.games_of_group(group_id)
            assert game.observers_count == 1
            assert game.group_id == group_id
        finally:
            visitor.disconnect()


def test_a_visitor_leaves_a_game_watched_as_a_guest(
    connected_state: ApplicationState,
) -> None:
    """A visitor watches then leaves a game through its guest player."""
    game_id = connected_state.create_game(unique_name("game"))

    connected_state.join_game(game_id, ParticipationRole.OBSERVER)

    assert connected_state.participation(game_id) is ParticipationRole.OBSERVER
    assert connected_state.participations() == {
        game_id: ParticipationRole.OBSERVER
    }

    connected_state.leave_game(game_id)

    assert connected_state.participation(game_id) is None
    game = connected_state.game(game_id)
    assert game is not None
    assert game.observers_count == 0


def test_the_games_of_a_guest_are_forgotten_with_the_connection(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A reconnected visitor no longer claims the games of its former guest."""
    game_id = connected_state.create_game(unique_name("game"))
    connected_state.join_game(game_id, ParticipationRole.OBSERVER)

    connected_state.disconnect()
    connected_state.connect(running_server.host, running_server.port)

    assert connected_state.participation(game_id) is None
    assert connected_state.participations() == {}


def test_the_games_of_a_user_are_kept_across_connections(
    admin_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The player of an account stays in its games when the connection closes."""
    game_id = admin_state.create_game(unique_name("game"))
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)

    admin_state.disconnect()
    admin_state.connect(running_server.host, running_server.port)
    admin_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)

    assert admin_state.participation(game_id) is ParticipationRole.OBSERVER
    game = admin_state.game(game_id)
    assert game is not None
    assert game.observers_count == 1
    admin_state.leave_game(game_id)
    assert admin_state.participation(game_id) is None


def test_the_games_of_an_administrator_are_recognized_after_a_change_of_user(
    admin_state: ApplicationState,
) -> None:
    """A game joined before another user logged in still offers to be left.

    Logging out keeps the player of the account in its games, so the
    participants published by the server are trusted over the memory of the
    frontend, which is reset whenever another player uses the connection.
    """
    username = unique_name("player")
    admin_state.create_account(username, "secret")
    game_id = admin_state.create_game(unique_name("game"))
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)

    admin_state.logout()
    admin_state.login(username, "secret")
    assert admin_state.participation(game_id) is None
    admin_state.logout()
    admin_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    admin_state.refresh()

    assert admin_state.participation(game_id) is ParticipationRole.OBSERVER
    admin_state.leave_game(game_id)
    assert admin_state.participation(game_id) is None


def test_the_games_of_a_creator_are_recognized_after_a_change_of_user(
    admin_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A user who sees the participants of a game recognizes its own role."""
    creator_name = unique_name("player")
    other_name = unique_name("player")
    admin_state.create_account(creator_name, "secret")
    admin_state.create_account(other_name, "secret")
    frontend = state_factory(None)
    frontend.connect(running_server.host, running_server.port)
    try:
        frontend.login(creator_name, "secret")
        game_id = frontend.create_game(unique_name("game"), max_players=2)
        frontend.join_game(game_id, ParticipationRole.PLAYER)

        frontend.logout()
        frontend.login(other_name, "secret")
        assert frontend.participation(game_id) is None
        frontend.logout()
        frontend.login(creator_name, "secret")
        frontend.open_games.add(game_id)
        frontend.refresh()

        assert frontend.participation(game_id) is ParticipationRole.PLAYER
    finally:
        frontend.disconnect()


def test_the_games_of_a_user_survive_a_full_restart(
    state_factory: StateFactory, tmp_path: Path
) -> None:
    """Restarting the server and the frontend keeps the joined games.

    The server saves the participants of the user accounts and restores them
    with their role, so the frontend offers again to leave the game.
    """
    persistence = {
        "persistence_mode": SaveFormat.JSON,
        "persistence_path": tmp_path / "multiplayer.json",
    }
    with contextlib.contextmanager(start_server)(**persistence) as first:
        spectator = state_factory(None)
        spectator.connect(first.host, first.port)
        spectator.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        game_id = spectator.create_game(unique_name("game"))
        spectator.join_game(game_id, ParticipationRole.OBSERVER)
        spectator.save_persistence()
    spectator.disconnect()

    with contextlib.contextmanager(start_server)(**persistence) as restored:
        restarted = state_factory(None)
        restarted.connect(restored.host, restored.port)
        restarted.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        try:
            game = restarted.game(game_id)
            assert game is not None
            assert game.observers_count == 1
            assert restarted.participation(game_id) is ParticipationRole.OBSERVER
            restarted.leave_game(game_id)
            assert restarted.participation(game_id) is None
        finally:
            restarted.disconnect()


def test_the_games_of_a_guest_are_forgotten_by_a_new_frontend(
    connected_state: ApplicationState,
    state_factory: StateFactory,
    running_server: ServerHandle,
) -> None:
    """A restarted frontend does not restore the games of a former guest."""
    game_id = connected_state.create_game(unique_name("game"))
    connected_state.join_game(game_id, ParticipationRole.OBSERVER)
    connected_state.disconnect()

    restarted = state_factory(None)
    restarted.connect(running_server.host, running_server.port)
    try:
        assert restarted.participation(game_id) is None
    finally:
        restarted.disconnect()


def test_a_game_can_be_controlled(admin_state: ApplicationState) -> None:
    """Controlling a game updates the state the interface displays."""
    game_id = admin_state.create_game(unique_name("game"), max_players=2)
    admin_state.join_game(game_id, ParticipationRole.PLAYER)

    admin_state.control_game(game_id, GameAction.START)

    game = admin_state.game(game_id)
    assert game is not None
    assert game.is_running is True


def test_a_participant_can_be_banned_from_a_game(
    admin_state: ApplicationState,
) -> None:
    """Banning a participant updates the counters of the game."""
    game_id = admin_state.create_game(unique_name("game"))
    admin_state.join_game(game_id, ParticipationRole.OBSERVER)
    player_id = admin_state.session.player_of_game(game_id)
    assert player_id is not None

    admin_state.kick(game_id, player_id, "cheating")

    game = admin_state.game(game_id)
    assert game is not None
    assert game.observers_count == 0
    # The banned player takes part in no game anymore: it joins the next one.
    assert admin_state.participation(game_id) is None
    assert admin_state.session.player_of_game(game_id) is None
    other = admin_state.create_game(unique_name("game"))
    admin_state.join_game(other, ParticipationRole.OBSERVER)
    assert admin_state.session.player_of_game(other) == player_id


def test_a_user_plays_and_watches_several_games_at_once(
    admin_state: ApplicationState,
) -> None:
    """Every game joined by the user is recognized and can be left."""
    playing = admin_state.create_game(unique_name("game"), max_players=2)
    watching = admin_state.create_game(unique_name("game"))

    admin_state.join_game(playing, ParticipationRole.PLAYER)
    admin_state.join_game(watching, ParticipationRole.OBSERVER)

    assert admin_state.participation(playing) is ParticipationRole.PLAYER
    assert admin_state.participation(watching) is ParticipationRole.OBSERVER
    assert admin_state.participations() == {
        playing: ParticipationRole.PLAYER,
        watching: ParticipationRole.OBSERVER,
    }
    for game_id in (playing, watching):
        participants = admin_state.participants(game_id)
        assert participants is not None
        assert [player.name for player, _ in participants] == [ADMIN_USERNAME]

    admin_state.leave_game(playing)

    assert admin_state.participation(playing) is None
    assert admin_state.participation(watching) is ParticipationRole.OBSERVER


def test_several_games_of_a_user_are_kept_across_connections(
    connected_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The games joined through distinct players are all found back."""
    username = unique_name("player")
    connected_state.create_account(username, "secret")
    connected_state.login(username, "secret")
    first = connected_state.create_game(unique_name("game"), max_players=2)
    second = connected_state.create_game(unique_name("game"))
    connected_state.join_game(first, ParticipationRole.PLAYER)
    connected_state.join_game(second, ParticipationRole.OBSERVER)

    connected_state.disconnect()
    connected_state.connect(running_server.host, running_server.port)
    connected_state.login(username, "secret")
    connected_state.open_games.update({first, second})
    connected_state.refresh()

    assert connected_state.participation(first) is ParticipationRole.PLAYER
    assert connected_state.participation(second) is ParticipationRole.OBSERVER
    connected_state.leave_game(second)
    assert connected_state.participation(second) is None
    assert connected_state.participation(first) is ParticipationRole.PLAYER


def test_an_unknown_game_or_group_is_reported_as_missing(
    connected_state: ApplicationState,
) -> None:
    """Looking up something the server does not publish returns nothing."""
    assert connected_state.game("absent") is None
    assert connected_state.group("absent") is None
    assert connected_state.group_of_game("absent") is None
    assert connected_state.group_requires_password("absent") is False


# ---------------------------------------------------------------------- #
# Server settings
# ---------------------------------------------------------------------- #
def test_the_settings_of_the_server_are_saved(
    admin_state: ApplicationState,
) -> None:
    """Saved settings are applied by the server and read back."""
    updated = admin_state.save_server_settings(
        user_registration_enabled=False,
        orphan_games_allowed=False,
        persistence_enabled=True,
        persistence_periodicity=120,
        persistence_on_change=True,
    )

    assert set(updated) == {
        "user_registration_enabled",
        "orphan_games_allowed",
        "persistence_enabled",
        "persistence_periodicity",
        "persistence_on_change",
    }
    assert admin_state.server_config is not None
    assert admin_state.server_config.user_registration_enabled is False
    assert admin_state.server_config.orphan_games_allowed is False
    assert admin_state.server_config.persistence_enabled is True
    assert admin_state.server_config.persistence_periodicity == 120
    assert admin_state.server_config.persistence_on_change is True


def test_renaming_the_server_disconnects_the_frontend(
    admin_state: ApplicationState,
) -> None:
    """Renaming the server applies the change and drops the connection.

    The server disconnects every client when its name changes, so it never
    answers the request: the frontend stores the new name and goes back to
    its connection form.
    """
    updated = admin_state.save_server_settings(name="Renamed server")

    assert updated == ("name",)
    assert admin_state.config.server["name"] == "Renamed server"
    assert admin_state.is_connected is False
    assert admin_state.groups == []
    assert admin_state.server_config is None


def test_saving_the_settings_is_refused_below_the_administration_level(
    connected_state: ApplicationState,
) -> None:
    """A visitor may not change the configuration of the server."""
    with pytest.raises(ServerCommunicationError):
        connected_state.save_server_settings(orphan_games_allowed=False)


def test_the_server_can_be_asked_to_restart(
    admin_state: ApplicationState, restart_completed: threading.Event,
) -> None:
    """The restart request is accepted by the server."""
    admin_state.restart_server()
    assert restart_completed.wait(timeout=10), "The server did not finish restarting"


def test_the_server_can_be_asked_to_save_persistence(
    persisting_server: ServerHandle,
    state_factory: Callable[[FrontendSession | None], ApplicationState],
) -> None:
    """The persistence save request is accepted by the server."""
    session = FrontendSession()
    try:
        session.connect(persisting_server.host, persisting_server.port)
        session.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        state = state_factory(session)
        state.save_persistence()
    finally:
        session.disconnect()


# ---------------------------------------------------------------------- #
# Change detection
# ---------------------------------------------------------------------- #
def test_the_signature_is_stable_without_any_change(
    admin_state: ApplicationState,
) -> None:
    """Refreshing without any change keeps the same signature."""
    before = admin_state.signature()

    admin_state.refresh()

    assert admin_state.signature() == before


def test_the_signature_changes_with_the_data(
    admin_state: ApplicationState,
) -> None:
    """A new group changes the signature of the state."""
    before = admin_state.signature()

    admin_state.create_group(unique_name("group"))

    assert admin_state.signature() != before


def test_the_signature_changes_with_the_language(
    admin_state: ApplicationState,
) -> None:
    """A language change changes the signature of the state."""
    before = admin_state.signature()

    admin_state.set_language("fr")

    assert admin_state.signature() != before


def test_a_refresh_without_connection_empties_the_state(
    state: ApplicationState,
) -> None:
    """Refreshing while disconnected simply empties the data."""
    state.refresh()

    assert state.groups == []
    assert state.games == []


def test_the_notifications_are_exposed_to_the_interface(
    admin_state: ApplicationState,
) -> None:
    """The state exposes the notifications collected by the session."""
    assert admin_state.pending_notifications() == []


def test_the_users_are_cached_for_the_interface(
    admin_state: ApplicationState,
) -> None:
    """The accounts known by the server are cached by the refresh."""
    assert ADMIN_USERNAME in admin_state.user_names()


def test_the_avatar_falls_back_to_the_default_one(
    state: ApplicationState,
) -> None:
    """Without any choice, the first available avatar is used."""
    assert state.avatar == state.assets.default_avatar


def test_a_deleted_game_forgets_its_local_data(
    state_factory: Callable[[FrontendSession | None], ApplicationState],
) -> None:
    """A deletion notification releases the data attached to the game."""
    state = state_factory(None)
    state.config.add_created_game(None, "game-1")
    state.open_games.add("game-1")

    reload = state.apply_notifications(
        [{"type": "GAME_DELETED", "payload": {"game_id": "game-1"}}]
    )

    assert reload is True
    assert state.open_games == set()
    assert state.config.created_games(None) == ()


def test_deleting_a_pending_game_forgets_its_local_data(
    admin_state: ApplicationState,
) -> None:
    """The state forgets a pending game deleted by its own request."""
    game_id = admin_state.create_game(unique_name("game"), max_players=2)
    admin_state.config.add_created_game(ADMIN_USERNAME, game_id)
    admin_state.open_games.add(game_id)
    admin_state.session.set_server_config(pending_game_deletion_allowed=True)
    admin_state.refresh()

    admin_state.delete_pending_game(game_id)

    assert game_id not in {game.game_id for game in admin_state.games}
    assert admin_state.open_games == set()
    assert admin_state.config.created_games(ADMIN_USERNAME) == ()
