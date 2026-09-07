"""Tests of the exchanges between the frontend and a multiplayer server.

Every test of this module talks to a real `multiplayer.server.GameServer`
started by the fixtures of `conftest.py`, so the frontend is checked against
the actual implementation of the protocol.
"""

import pytest
from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, ServerHandle, unique_name

from multiplayer_frontend.constants import (
    AccessLevel,
    GameAction,
    GameState,
    ParticipationRole,
    ServerAction,
    UserRole,
)
from multiplayer_frontend.exceptions import ServerCommunicationError
from multiplayer_frontend.session import FrontendSession


# ---------------------------------------------------------------------- #
# Connection
# ---------------------------------------------------------------------- #
def test_connecting_reaches_the_basic_access_level(
    running_server: ServerHandle, session: FrontendSession
) -> None:
    """A successful connection brings the frontend to the `BASE` level."""
    session.connect(running_server.host, running_server.port)

    assert session.is_connected is True
    assert session.access_level is AccessLevel.BASE
    assert session.host == running_server.host
    assert session.port == running_server.port
    assert session.username is None
    assert session.role is None


def test_a_session_starts_disconnected(session: FrontendSession) -> None:
    """A new session is not connected and has the lowest access level."""
    assert session.is_connected is False
    assert session.access_level is AccessLevel.OPEN
    assert session.ID


def test_two_sessions_have_different_identifiers() -> None:
    """The identifier of a session is unique."""
    assert FrontendSession().ID != FrontendSession().ID


def test_disconnecting_forgets_the_access_level(
    connected_session: FrontendSession,
) -> None:
    """Disconnecting brings the frontend back to the `OPEN` level."""
    connected_session.disconnect()

    assert connected_session.is_connected is False
    assert connected_session.access_level is AccessLevel.OPEN


def test_disconnecting_twice_is_harmless(
    connected_session: FrontendSession,
) -> None:
    """Disconnecting an already disconnected session does nothing."""
    connected_session.disconnect()
    connected_session.disconnect()

    assert connected_session.is_connected is False


def test_connecting_to_a_closed_port_raises(session: FrontendSession) -> None:
    """A server that does not answer raises a communication error."""
    with pytest.raises(ServerCommunicationError) as raised:
        session.connect("127.0.0.1", 1)

    assert "127.0.0.1:1" in str(raised.value)
    assert session.is_connected is False


def test_connecting_without_an_address_raises(session: FrontendSession) -> None:
    """An empty address is refused before any network access."""
    with pytest.raises(ValueError):
        session.connect("", 65432)


@pytest.mark.parametrize("port", [0, -1, 70000, "65432"])
def test_connecting_on_an_invalid_port_raises(
    session: FrontendSession, port: object
) -> None:
    """An invalid TCP port is refused before any network access.

    Args:
        session (FrontendSession): The session under test.
        port (object): The invalid port.
    """
    with pytest.raises(ValueError):
        session.connect("127.0.0.1", port)  # type: ignore[arg-type]


def test_a_request_without_connection_raises(session: FrontendSession) -> None:
    """A request sent while disconnected raises a communication error."""
    with pytest.raises(ServerCommunicationError) as raised:
        session.list_groups()

    assert "not connected" in str(raised.value)


def test_the_server_password_is_presented(
    password_server: ServerHandle, session: FrontendSession
) -> None:
    """The server password brings the frontend to the `BASE` level."""
    session.connect(
        password_server.host, password_server.port, password="server-secret"
    )

    assert session.access_level is AccessLevel.BASE
    assert session.server_password == "server-secret"


def test_a_wrong_server_password_is_refused(
    password_server: ServerHandle, session: FrontendSession
) -> None:
    """A wrong server password leaves the frontend disconnected."""
    with pytest.raises(ServerCommunicationError):
        session.connect(
            password_server.host, password_server.port, password="wrong"
        )

    assert session.is_connected is False


def test_a_missing_server_password_is_detected_on_connection(
    password_server: ServerHandle, session: FrontendSession
) -> None:
    """Connecting without the required password fails immediately."""
    with pytest.raises(ServerCommunicationError):
        session.connect(password_server.host, password_server.port)

    assert session.is_connected is False


# ---------------------------------------------------------------------- #
# Authentication
# ---------------------------------------------------------------------- #
def test_the_administrator_reaches_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """The bootstrap administrator account grants the `ADMIN` level.

    The protocol names that role `SERVER_ADMIN` while it names the matching
    access level `ADMIN`.
    """
    account = connected_session.login(ADMIN_USERNAME, ADMIN_PASSWORD)

    assert account.username == ADMIN_USERNAME
    assert account.role is UserRole.SERVER_ADMIN
    assert connected_session.access_level is AccessLevel.ADMIN
    assert connected_session.username == ADMIN_USERNAME
    assert connected_session.player_id


def test_a_wrong_password_is_refused(connected_session: FrontendSession) -> None:
    """A wrong password leaves the frontend at the `BASE` level."""
    with pytest.raises(ServerCommunicationError) as raised:
        connected_session.login(ADMIN_USERNAME, "wrong-password")

    assert raised.value.error_code == "INVALID_CREDENTIALS"
    assert connected_session.access_level is AccessLevel.BASE


def test_an_unknown_user_is_refused(connected_session: FrontendSession) -> None:
    """An unknown account cannot be authenticated."""
    with pytest.raises(ServerCommunicationError):
        connected_session.login(unique_name("ghost"), "password")


def test_authenticating_without_credentials_raises(
    connected_session: FrontendSession,
) -> None:
    """An empty name or password is refused before any request."""
    with pytest.raises(ValueError):
        connected_session.login("", "password")
    with pytest.raises(ValueError):
        connected_session.login("someone", "")


def test_authenticating_without_connection_raises(
    session: FrontendSession,
) -> None:
    """Authenticating while disconnected raises a communication error."""
    with pytest.raises(ServerCommunicationError):
        session.login("someone", "password")


def test_logging_out_goes_back_to_the_basic_level(
    admin_session: FrontendSession,
) -> None:
    """Logging out keeps the connection but drops the authentication."""
    admin_session.logout()

    assert admin_session.is_connected is True
    assert admin_session.access_level is AccessLevel.BASE
    assert admin_session.username is None
    assert admin_session.role is None


# ---------------------------------------------------------------------- #
# Accounts
# ---------------------------------------------------------------------- #
def test_an_account_can_be_created_and_used(
    connected_session: FrontendSession,
) -> None:
    """An account created at the `BASE` level can then authenticate."""
    username = unique_name("player")

    created = connected_session.create_account(username, "secret", email="a@b.c")

    assert created == username
    account = connected_session.login(username, "secret")
    assert account.role is UserRole.PLAYER
    assert connected_session.access_level is AccessLevel.PLAYER


def test_creating_an_account_twice_is_refused(
    connected_session: FrontendSession,
) -> None:
    """A name already taken cannot be used for a new account."""
    username = unique_name("player")
    connected_session.create_account(username, "secret")

    with pytest.raises(ServerCommunicationError) as raised:
        connected_session.create_account(username, "secret")

    assert "already taken" in str(raised.value).lower()


def test_creating_an_account_without_credentials_raises(
    connected_session: FrontendSession,
) -> None:
    """An empty name or password is refused before any request."""
    with pytest.raises(ValueError):
        connected_session.create_account("", "secret")
    with pytest.raises(ValueError):
        connected_session.create_account("someone", "")


def test_account_creation_can_be_disabled_by_the_server(
    admin_session: FrontendSession, running_server: ServerHandle
) -> None:
    """A server refusing registrations refuses the creation request."""
    admin_session.set_server_config(user_registration_enabled=False)
    visitor = FrontendSession()
    visitor.connect(running_server.host, running_server.port)
    try:
        with pytest.raises(ServerCommunicationError) as raised:
            visitor.create_account(unique_name("player"), "secret")
    finally:
        visitor.disconnect()

    assert "disabled" in str(raised.value).lower()


def test_a_password_can_be_changed(
    connected_session: FrontendSession, running_server: ServerHandle
) -> None:
    """A new password replaces the previous one on the server."""
    username = unique_name("player")
    connected_session.create_account(username, "first-password")
    connected_session.login(username, "first-password")

    connected_session.update_profile(password="second-password", email="new@b.c")

    connected_session.logout()
    with pytest.raises(ServerCommunicationError):
        connected_session.login(username, "first-password")
    assert connected_session.login(username, "second-password").username == username


def test_updating_a_profile_needs_something_to_update(
    admin_session: FrontendSession,
) -> None:
    """An update without any new value is refused."""
    with pytest.raises(ValueError):
        admin_session.update_profile()


def test_updating_a_profile_needs_an_account(session: FrontendSession) -> None:
    """An update without any account to target is refused."""
    with pytest.raises(ValueError):
        session.update_profile(password="secret")


def test_the_connected_users_are_listed(admin_session: FrontendSession) -> None:
    """The administrator appears in the list of the connected users."""
    users = admin_session.list_users()

    assert [user.username for user in users] == [ADMIN_USERNAME]


def test_every_account_is_listed_to_an_administrator(
    admin_session: FrontendSession,
) -> None:
    """Every registered account is listed to an administrator."""
    username = unique_name("player")
    admin_session.create_account(username, "secret")

    accounts = {account.username for account in admin_session.list_all_users()}

    assert {ADMIN_USERNAME, username} <= accounts


def test_listing_every_account_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not list the registered accounts."""
    with pytest.raises(ServerCommunicationError) as raised:
        connected_session.list_all_users()

    assert "access level" in str(raised.value).lower()


def test_the_players_are_listed_to_an_administrator(
    admin_session: FrontendSession,
) -> None:
    """The players known by the server are listed to an administrator."""
    players = admin_session.list_all_players()

    assert any(player.name == ADMIN_USERNAME for player in players)


def test_a_session_player_can_be_created(
    connected_session: FrontendSession,
) -> None:
    """An unauthenticated frontend may create its own player."""
    player_id = connected_session.create_player("guest")

    assert player_id
    assert connected_session.player_id == player_id
    assert connected_session.ensure_player("guest") == player_id


def test_creating_a_player_without_a_name_raises(
    connected_session: FrontendSession,
) -> None:
    """An empty player name is refused before any request."""
    with pytest.raises(ValueError):
        connected_session.create_player("")


def test_the_administered_groups_of_an_account_can_be_assigned(
    admin_session: FrontendSession,
) -> None:
    """An administrator may turn an account into a group administrator."""
    username = unique_name("player")
    admin_session.create_account(username, "secret")
    group_id = admin_session.create_group(unique_name("group"))

    admin_session.set_group_administration(
        username, (group_id,), UserRole.GROUP_ADMIN
    )

    accounts = {
        account.username: account for account in admin_session.list_all_users()
    }
    assert accounts[username].role is UserRole.GROUP_ADMIN
    assert accounts[username].managed_groups == (group_id,)


def test_assigning_the_groups_of_an_account_needs_a_name(
    admin_session: FrontendSession,
) -> None:
    """An empty account name is refused before any request."""
    with pytest.raises(ValueError):
        admin_session.set_group_administration("", ("group-1",))


# ---------------------------------------------------------------------- #
# Groups
# ---------------------------------------------------------------------- #
def test_a_group_can_be_created_and_listed(
    admin_session: FrontendSession,
) -> None:
    """A created group is published by the server."""
    name = unique_name("group")

    group_id = admin_session.create_group(name, attributes={"illustration": "a.png"})

    groups = {group.group_id: group for group in admin_session.list_groups()}
    assert groups[group_id].name == name
    assert groups[group_id].requires_password is False
    assert groups[group_id].games_count == 0


def test_a_protected_group_reports_its_protection(
    admin_session: FrontendSession,
) -> None:
    """A group created with a password reports that it needs one."""
    group_id = admin_session.create_group(unique_name("group"), password="secret")

    groups = {group.group_id: group for group in admin_session.list_groups()}
    assert groups[group_id].requires_password is True


def test_creating_a_group_without_a_name_raises(
    admin_session: FrontendSession,
) -> None:
    """An empty group name is refused before any request."""
    with pytest.raises(ValueError):
        admin_session.create_group("")


def test_creating_a_group_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not create a group."""
    with pytest.raises(ServerCommunicationError):
        connected_session.create_group(unique_name("group"))


def test_the_password_of_a_group_can_be_set_and_removed(
    admin_session: FrontendSession,
) -> None:
    """The password protection of a group can be turned on and off."""
    group_id = admin_session.create_group(unique_name("group"))

    assert admin_session.set_group_password(group_id, "secret") is True
    assert admin_session.set_group_password(group_id, None) is False


def test_changing_the_password_of_a_group_needs_its_identifier(
    admin_session: FrontendSession,
) -> None:
    """An empty group identifier is refused before any request."""
    with pytest.raises(ValueError):
        admin_session.set_group_password("", "secret")


def test_a_group_can_be_followed_and_unfollowed(
    admin_session: FrontendSession,
) -> None:
    """A session may subscribe to the notifications of a group."""
    group_id = admin_session.create_group(unique_name("group"))

    admin_session.subscribe_group(group_id)
    admin_session.subscribe_group(group_id)
    admin_session.unsubscribe_group(group_id)
    admin_session.unsubscribe_group(group_id)


def test_following_an_unknown_group_raises(
    admin_session: FrontendSession,
) -> None:
    """A group that does not exist cannot be followed."""
    with pytest.raises(ServerCommunicationError):
        admin_session.subscribe_group("unknown-group")
    with pytest.raises(ValueError):
        admin_session.subscribe_group("")


def test_a_group_can_be_deleted(admin_session: FrontendSession) -> None:
    """A deleted group is no longer published by the server."""
    group_id = admin_session.create_group(unique_name("group"))

    admin_session.delete_group(group_id)

    assert all(
        group.group_id != group_id for group in admin_session.list_groups()
    )
    with pytest.raises(ValueError):
        admin_session.delete_group("")


# ---------------------------------------------------------------------- #
# Games
# ---------------------------------------------------------------------- #
def test_a_game_can_be_created_and_listed(
    connected_session: FrontendSession,
) -> None:
    """A created game is published by the server with its capacities."""
    name = unique_name("game")

    game_id = connected_session.create_game(
        name, max_players=3, max_observers=7, password="secret"
    )

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].name == name
    assert games[game_id].max_players == 3
    assert games[game_id].max_observers == 7
    assert games[game_id].requires_password is True
    assert games[game_id].state is GameState.PENDING


def test_a_game_can_be_created_inside_a_group(
    admin_session: FrontendSession,
) -> None:
    """A game created in a group is listed with the games of that group."""
    group_id = admin_session.create_group(unique_name("group"))
    game_id = admin_session.create_game(unique_name("game"), group_id=group_id)

    games = admin_session.list_games(group_id)

    assert [game.game_id for game in games] == [game_id]
    assert games[0].group_id == group_id


def test_the_games_of_a_protected_group_need_its_password(
    admin_session: FrontendSession, running_server: ServerHandle
) -> None:
    """A protected group only lists its games against its password."""
    group_id = admin_session.create_group(unique_name("group"), password="secret")
    admin_session.create_game(
        unique_name("game"), group_id=group_id, group_password="secret"
    )

    visitor = FrontendSession()
    visitor.connect(running_server.host, running_server.port)
    try:
        with pytest.raises(ServerCommunicationError) as raised:
            visitor.list_games(group_id)
        assert "password" in str(raised.value).lower()
        assert len(visitor.list_games(group_id, "secret")) == 1
    finally:
        visitor.disconnect()


def test_an_administrator_reads_a_protected_group_without_its_password(
    admin_session: FrontendSession,
) -> None:
    """An administrator lists the games of a protected group for free."""
    group_id = admin_session.create_group(unique_name("group"), password="secret")
    admin_session.create_game(
        unique_name("game"), group_id=group_id, group_password="secret"
    )

    assert len(admin_session.list_games(group_id)) == 1


def test_creating_a_game_in_a_protected_group_needs_its_password(
    admin_session: FrontendSession,
) -> None:
    """Even an administrator presents the password of a protected group.

    The server only waives the group password for the listing requests, so a
    game creation always carries it.
    """
    group_id = admin_session.create_group(unique_name("group"), password="secret")

    with pytest.raises(ServerCommunicationError) as raised:
        admin_session.create_game(unique_name("game"), group_id=group_id)

    assert "group password" in str(raised.value).lower()


def test_creating_a_game_without_a_name_raises(
    connected_session: FrontendSession,
) -> None:
    """An empty game name is refused before any request."""
    with pytest.raises(ValueError):
        connected_session.create_game("")


def test_creating_a_game_with_a_negative_maximum_raises(
    connected_session: FrontendSession,
) -> None:
    """A negative number of players or spectators is refused."""
    with pytest.raises(ValueError) as raised:
        connected_session.create_game(unique_name("game"), max_players=-1)
    assert "max_players" in str(raised.value)

    with pytest.raises(ValueError):
        connected_session.create_game(unique_name("game"), max_observers=-2)


def test_orphan_games_can_be_forbidden_by_the_server(
    admin_session: FrontendSession,
) -> None:
    """A server forbidding orphan games refuses a game without a group."""
    admin_session.set_server_config(orphan_games_allowed=False)

    with pytest.raises(ServerCommunicationError) as raised:
        admin_session.create_game(unique_name("game"))

    assert "without a group" in str(raised.value).lower()


def test_a_game_can_be_joined_as_a_player_and_left(
    connected_session: FrontendSession,
) -> None:
    """Joining a game as a player is reported by the server."""
    game_id = connected_session.create_game(unique_name("game"), max_players=2)

    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].players_count == 1

    connected_session.leave_game(game_id)
    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].players_count == 0


def test_a_game_can_be_watched(connected_session: FrontendSession) -> None:
    """Joining a game as a spectator is reported by the server."""
    game_id = connected_session.create_game(unique_name("game"))

    connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].observers_count == 1


def test_joining_a_protected_game_needs_its_password(
    connected_session: FrontendSession,
) -> None:
    """A game protected by a password refuses a wrong one."""
    game_id = connected_session.create_game(unique_name("game"), password="secret")

    with pytest.raises(ServerCommunicationError):
        connected_session.join_game(
            game_id, ParticipationRole.PLAYER, password="wrong"
        )

    connected_session.join_game(game_id, ParticipationRole.PLAYER, password="secret")


def test_joining_a_full_game_is_refused(
    connected_session: FrontendSession, running_server: ServerHandle
) -> None:
    """A game at its maximum number of players refuses a new one."""
    game_id = connected_session.create_game(unique_name("game"), max_players=1)
    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    visitor = FrontendSession()
    visitor.connect(running_server.host, running_server.port)
    try:
        with pytest.raises(ServerCommunicationError) as raised:
            visitor.join_game(game_id, ParticipationRole.PLAYER)
    finally:
        visitor.disconnect()

    assert "full" in str(raised.value).lower()


def test_joining_an_unknown_game_raises(
    connected_session: FrontendSession,
) -> None:
    """A game that does not exist cannot be joined."""
    with pytest.raises(ServerCommunicationError):
        connected_session.join_game("unknown-game", ParticipationRole.PLAYER)
    with pytest.raises(ValueError):
        connected_session.join_game("", ParticipationRole.PLAYER)


def test_leaving_a_game_needs_a_player(session: FrontendSession) -> None:
    """Leaving a game requires an identifier and a player."""
    with pytest.raises(ValueError):
        session.leave_game("")
    with pytest.raises(ValueError) as raised:
        session.leave_game("game-1")
    assert "no player" in str(raised.value)


def test_a_game_runs_through_its_states(
    connected_session: FrontendSession,
) -> None:
    """The frontend drives a game from waiting players to over."""
    game_id = connected_session.create_game(unique_name("game"), max_players=2)
    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    for action, expected in (
        (GameAction.START, GameState.IN_PROGRESS),
        (GameAction.PAUSE, GameState.PAUSING),
        (GameAction.RESUME, GameState.IN_PROGRESS),
        (GameAction.STOP, GameState.FINISHED),
    ):
        connected_session.control_game(game_id, action)
        games = {game.game_id: game for game in connected_session.list_games()}
        assert games[game_id].state is expected, action


def test_controlling_a_game_in_a_wrong_state_is_refused(
    connected_session: FrontendSession,
) -> None:
    """An action that the state of the game forbids is refused."""
    game_id = connected_session.create_game(unique_name("game"))
    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    with pytest.raises(ServerCommunicationError):
        connected_session.control_game(game_id, GameAction.PAUSE)
    with pytest.raises(ValueError):
        connected_session.control_game("", GameAction.START)


def test_a_participant_can_be_banned_from_a_game(
    admin_session: FrontendSession,
) -> None:
    """An administrator removes a spectator from a game."""
    game_id = admin_session.create_game(unique_name("game"))
    admin_session.join_game(game_id, ParticipationRole.OBSERVER)
    player_id = admin_session.player_id or ""

    admin_session.kick(game_id, player_id, reason="Inappropriate behaviour")

    games = {game.game_id: game for game in admin_session.list_games()}
    assert games[game_id].observers_count == 0


def test_banning_a_participant_is_refused_below_the_group_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not remove a participant from a game."""
    game_id = connected_session.create_game(unique_name("game"))
    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    with pytest.raises(ServerCommunicationError):
        connected_session.kick(game_id, connected_session.player_id or "")
    with pytest.raises(ValueError):
        connected_session.kick("", "player-1")
    with pytest.raises(ValueError):
        connected_session.kick("game-1", "")


# ---------------------------------------------------------------------- #
# Server administration
# ---------------------------------------------------------------------- #
def test_the_status_of_the_server_is_read(admin_session: FrontendSession) -> None:
    """The status of the server is read and its name is remembered."""
    info = admin_session.server_info()

    assert info.name == "Test server"
    assert info.connected_clients >= 1
    assert info.uptime >= 0
    assert admin_session.server_name == "Test server"


def test_reading_the_status_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not read the status of the server."""
    with pytest.raises(ServerCommunicationError):
        connected_session.server_info()


def test_the_configuration_of_the_server_is_read(
    admin_session: FrontendSession,
) -> None:
    """The configuration of the server is read with its default values."""
    config = admin_session.get_server_config()

    assert config.user_registration_enabled is True
    assert config.orphan_games_allowed is True
    assert config.server_password_set is False


def test_the_configuration_of_the_server_is_updated(
    admin_session: FrontendSession,
) -> None:
    """Every setting offered by the settings mode is applied."""
    updated = admin_session.set_server_config(
        user_registration_enabled=False,
        orphan_games_allowed=False,
        unauthenticated_game_creation_allowed=False,
        unauthenticated_player_join_allowed=False,
        unauthenticated_observer_join_allowed=False,
    )

    assert set(updated) == {
        "user_registration_enabled",
        "orphan_games_allowed",
        "unauthenticated_game_creation_allowed",
        "unauthenticated_player_join_allowed",
        "unauthenticated_observer_join_allowed",
    }
    config = admin_session.get_server_config()
    assert config.user_registration_enabled is False
    assert config.orphan_games_allowed is False
    assert config.unauthenticated_game_creation_allowed is False
    assert config.unauthenticated_player_join_allowed is False
    assert config.unauthenticated_observer_join_allowed is False


def test_updating_the_configuration_needs_a_setting(
    admin_session: FrontendSession,
) -> None:
    """An update without any setting is refused before any request."""
    with pytest.raises(ValueError):
        admin_session.set_server_config()


def test_updating_the_configuration_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not change the configuration of the server."""
    with pytest.raises(ServerCommunicationError):
        connected_session.set_server_config(orphan_games_allowed=False)


def test_the_server_can_be_asked_to_restart(
    admin_session: FrontendSession, running_server: ServerHandle
) -> None:
    """The restart request is accepted by the server."""
    admin_session.control_server(ServerAction.RESTART, delay=0.0)

    with pytest.raises(ValueError):
        admin_session.control_server(ServerAction.RESTART, delay=-1)


def test_stopping_the_server_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not stop the server."""
    with pytest.raises(ServerCommunicationError):
        connected_session.control_server(ServerAction.STOP)


# ---------------------------------------------------------------------- #
# Notifications
# ---------------------------------------------------------------------- #
def test_the_notifications_of_a_followed_group_are_collected(
    admin_session: FrontendSession,
) -> None:
    """A game of a followed group that changes produces a notification."""
    group_id = admin_session.create_group(unique_name("group"))
    game_id = admin_session.create_game(unique_name("game"), group_id=group_id)
    admin_session.subscribe_group(group_id)
    admin_session.pop_notifications()

    admin_session.join_game(game_id, ParticipationRole.PLAYER)

    messages = _wait_for_notifications(admin_session)
    assert any(message.get("type") == "GROUP_GAME_UPDATED" for message in messages)


def test_the_notification_queue_is_emptied_when_read(
    admin_session: FrontendSession,
) -> None:
    """Reading the notifications removes them from the queue."""
    group_id = admin_session.create_group(unique_name("group"))
    game_id = admin_session.create_game(unique_name("game"), group_id=group_id)
    admin_session.subscribe_group(group_id)
    admin_session.join_game(game_id, ParticipationRole.PLAYER)
    _wait_for_notifications(admin_session)

    assert admin_session.pop_notifications() == []


def _wait_for_notifications(
    session: FrontendSession, attempts: int = 50
) -> list[dict[str, object]]:
    """Waits until the session received at least one notification.

    Args:
        session (FrontendSession): The session to read.
        attempts (int): The number of reads before giving up. Defaults to 50.

    Returns:
        list[dict[str, object]]: The notifications received, possibly empty.
    """
    import time

    for _ in range(attempts):
        messages = session.pop_notifications()
        if messages:
            return messages
        time.sleep(0.05)
    return []
