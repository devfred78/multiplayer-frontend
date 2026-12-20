"""Tests of the exchanges between the frontend and a multiplayer server.

Almost every test of this module talks to a real
`multiplayer.server.GameServer` started by the fixtures of `conftest.py`, so
the frontend is checked against the actual implementation of the protocol.
Only the failures of the transport, which a real server cannot be made to
produce on demand, are reproduced by a scripted client.
"""

import logging
import threading
from typing import Any

import pytest
from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, ServerHandle, unique_name
from multiplayer.exceptions import (
    MultiplayerError,
    PasswordError,
    PlayerNotFoundError,
    UserNotFoundError,
)

from multiplayer_frontend import session as session_module
from multiplayer_frontend.constants import (
    DISRUPTIVE_REQUEST_TIMEOUT,
    REQUEST_TIMEOUT,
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


def test_connecting_reads_the_instance_id_of_the_server(
    running_server: ServerHandle, session: FrontendSession
) -> None:
    """The permanent identifier of the server is known once connected."""
    assert session.server_instance_id is None

    session.connect(running_server.host, running_server.port)

    assert session.server_instance_id == running_server.server.instance_id
    session.disconnect()
    assert session.server_instance_id is None


def test_connecting_reads_the_library_version_of_the_server(
    running_server: ServerHandle, session: FrontendSession
) -> None:
    """The multiplayer library version of the server is known once connected."""
    assert session.server_library_version is None

    session.connect(running_server.host, running_server.port)

    assert isinstance(session.server_library_version, str)
    assert session.server_library_version
    session.disconnect()
    assert session.server_library_version is None


def test_the_instance_id_is_known_before_the_server_password_is_given(
    password_server: ServerHandle, session: FrontendSession
) -> None:
    """The identifier does not depend on the authentication."""
    with pytest.raises(ServerCommunicationError):
        session.connect(password_server.host, password_server.port)
    assert session.server_instance_id is None
    assert session.server_library_version is None

    session.connect(
        password_server.host, password_server.port, password="server-secret"
    )

    assert session.server_instance_id == password_server.server.instance_id
    assert isinstance(session.server_library_version, str)
    assert session.server_library_version


def test_a_session_starts_disconnected(session: FrontendSession) -> None:
    """A new session is not connected and has the lowest access level."""
    assert session.is_connected is False
    assert session.access_level is AccessLevel.OPEN
    assert session.ID


def test_two_sessions_have_different_identifiers() -> None:
    """The identifier of a session is unique."""
    assert FrontendSession().ID != FrontendSession().ID


def test_each_connection_has_its_own_identifier(
    session: FrontendSession, running_server: ServerHandle
) -> None:
    """A connection is identified until it closes, then a new one is drawn."""
    assert session.connection_id is None

    session.connect(running_server.host, running_server.port)
    first = session.connection_id
    session.disconnect()

    assert first
    assert session.connection_id is None

    session.connect(running_server.host, running_server.port)

    assert session.connection_id not in (None, first)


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


def test_a_user_gets_a_player_named_after_the_account(
    connected_session: FrontendSession,
) -> None:
    """A user owning no active player gets one when joining a game."""
    username = unique_name("player")
    connected_session.create_account(username, "secret")
    connected_session.login(username, "secret")

    assert connected_session.player_ids == ()

    game_id = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(game_id, ParticipationRole.PLAYER)

    assert connected_session.player_ids == (player_id,)
    assert connected_session.player_of_game(game_id) == player_id
    participants = connected_session.list_game_participants(game_id)
    assert [player.name for player, _ in participants] == [username]


def test_a_user_finds_its_player_back_at_the_next_login(
    connected_session: FrontendSession,
) -> None:
    """The active player of a user is attached again at the next login."""
    username = unique_name("player")
    connected_session.create_account(username, "secret")
    connected_session.login(username, "secret")
    game_id = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    connected_session.logout()
    assert connected_session.player_ids == ()
    assert connected_session.participations() == {}
    connected_session.login(username, "secret")

    assert connected_session.player_ids == (player_id,)


def test_a_user_takes_part_in_several_games_through_distinct_players(
    connected_session: FrontendSession,
) -> None:
    """Each game is joined through its own player, attached to the account."""
    username = unique_name("player")
    connected_session.create_account(username, "secret")
    connected_session.login(username, "secret")
    first = connected_session.create_game(unique_name("game"), max_players=2)
    second = connected_session.create_game(unique_name("game"))

    playing = connected_session.join_game(first, ParticipationRole.PLAYER)
    watching = connected_session.join_game(second, ParticipationRole.OBSERVER)

    assert playing != watching
    assert connected_session.participations() == {
        first: ParticipationRole.PLAYER,
        second: ParticipationRole.OBSERVER,
    }
    for game_id, player_id, role in (
        (first, playing, ParticipationRole.PLAYER),
        (second, watching, ParticipationRole.OBSERVER),
    ):
        participants = connected_session.list_game_participants(game_id)
        assert [(p.player_id, p.name, r) for p, r in participants] == [
            (player_id, username, role.value)
        ]

    connected_session.logout()
    connected_session.login(username, "secret")

    assert set(connected_session.player_ids) == {playing, watching}


def test_a_player_leaving_a_game_is_reused_for_the_next_one(
    connected_session: FrontendSession,
) -> None:
    """A player taking part in no game anymore joins the next game."""
    first = connected_session.create_game(unique_name("game"))
    second = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(first, ParticipationRole.OBSERVER)

    connected_session.leave_game(first)

    assert connected_session.player_of_game(first) is None
    assert connected_session.join_game(second, ParticipationRole.OBSERVER) == player_id
    assert connected_session.player_ids == (player_id,)


def test_a_reused_player_joins_with_an_empty_state(
    connected_session: FrontendSession, running_server: ServerHandle
) -> None:
    """The attributes left by a former game are emptied before the next one."""
    first = connected_session.create_game(unique_name("game"))
    second = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(first, ParticipationRole.OBSERVER)
    player = running_server.server._players[player_id]
    player.static_state["colour"] = "white"
    player.dynamic_state["score"] = 12
    connected_session.leave_game(first)

    assert connected_session.join_game(second, ParticipationRole.OBSERVER) == player_id

    assert player.static_state == {}
    assert player.dynamic_state == {}


def test_the_players_of_a_former_connection_are_reused_when_free(
    connected_session: FrontendSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A player attached at the login is tried before a new one is created.

    The player still taking part in a game is refused by the server, without
    any warning, and the one which left its game is reused.
    """
    username = unique_name("player")
    connected_session.create_account(username, "secret")
    connected_session.login(username, "secret")
    kept = connected_session.create_game(unique_name("game"))
    left = connected_session.create_game(unique_name("game"))
    third = connected_session.create_game(unique_name("game"))
    busy = connected_session.join_game(kept, ParticipationRole.OBSERVER)
    free = connected_session.join_game(left, ParticipationRole.OBSERVER)
    connected_session.leave_game(left)
    connected_session.logout()
    connected_session.login(username, "secret")
    assert connected_session.participations() == {}

    with caplog.at_level(logging.WARNING, logger=session_module.__name__):
        assert connected_session.join_game(third, ParticipationRole.OBSERVER) == free

    assert caplog.text == ""
    assert set(connected_session.player_ids) == {busy, free}
    assert connected_session.participations() == {third: ParticipationRole.OBSERVER}


def test_a_game_already_joined_through_a_former_connection_is_recognized(
    connected_session: FrontendSession,
) -> None:
    """Joining again a game joined before the login reports the participation."""
    username = unique_name("player")
    connected_session.create_account(username, "secret")
    connected_session.login(username, "secret")
    game_id = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(game_id, ParticipationRole.OBSERVER)
    connected_session.logout()
    connected_session.login(username, "secret")

    with pytest.raises(ServerCommunicationError):
        connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    assert connected_session.player_of_game(game_id) == player_id
    assert connected_session.player_ids == (player_id,)
    connected_session.leave_game(game_id)
    assert connected_session.player_of_game(game_id) is None


def test_a_wrong_password_is_refused(connected_session: FrontendSession) -> None:
    """A wrong password leaves the frontend at the `BASE` level."""
    with pytest.raises(ServerCommunicationError) as raised:
        connected_session.login(ADMIN_USERNAME, "wrong-password")

    assert raised.value.error_code == "INVALID_CREDENTIALS"
    assert connected_session.access_level is AccessLevel.BASE


def test_refused_credentials_are_logged_without_traceback(
    connected_session: FrontendSession, caplog: pytest.LogCaptureFixture
) -> None:
    """A refusal is an expected answer, logged as a warning on a single line."""
    with (
        caplog.at_level(logging.WARNING, logger=session_module.__name__),
        pytest.raises(ServerCommunicationError),
    ):
        connected_session.login(ADMIN_USERNAME, "wrong-password")

    records = [
        record for record in caplog.records if record.name == session_module.__name__
    ]
    assert [record.levelno for record in records] == [logging.WARNING]
    assert records[0].exc_info is None
    assert "Invalid username or password" in records[0].getMessage()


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


def test_email_is_private_to_the_authenticated_session(
    connected_session: FrontendSession,
) -> None:
    """Login supplies the email and public account refreshes never expose it."""
    session = connected_session
    username = unique_name("player")
    session.create_account(username, "secret", email="first@example.org")
    assert session.login(username, "secret").email == "first@example.org"
    assert all(not account.email for account in session.list_all_users())
    assert session.user is not None and session.user.email == "first@example.org"
    session.update_profile(email="second@example.org")
    assert session.user.email == "second@example.org"
    session.logout()
    assert session.user is None
    assert session.login(username, "secret").email == "second@example.org"
    session.update_profile(email="")
    session.logout()
    assert session.login(username, "secret").email == ""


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


def test_an_administrator_changes_the_role_of_an_account(
    admin_session: FrontendSession,
) -> None:
    """The role sent by an administrator is applied to the account."""
    username = unique_name("player")
    admin_session.create_account(username, "secret")

    admin_session.update_profile(username=username, role=UserRole.SERVER_ADMIN)

    accounts = {item.username: item.role for item in admin_session.list_all_users()}
    assert accounts[username] is UserRole.SERVER_ADMIN


def test_an_administrator_deletes_an_account(admin_session: FrontendSession) -> None:
    """A deleted account disappears and can no longer log in."""
    username = unique_name("player")
    admin_session.create_account(username, "secret")

    admin_session.delete_account(username)

    accounts = {item.username for item in admin_session.list_all_users()}
    assert username not in accounts
    with pytest.raises(ServerCommunicationError):
        admin_session.login(username, "secret")


def test_an_administrator_cannot_delete_their_own_account(
    admin_session: FrontendSession,
) -> None:
    """The server refuses the deletion of the account issuing it."""
    with pytest.raises(ServerCommunicationError):
        admin_session.delete_account(ADMIN_USERNAME)


def test_deleting_an_account_needs_its_name(admin_session: FrontendSession) -> None:
    """A deletion without any account name is refused."""
    with pytest.raises(ValueError):
        admin_session.delete_account("")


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


def test_every_account_is_listed_to_a_basic_connection(
    admin_session: FrontendSession,
) -> None:
    """Every connected client may list the accounts and their groups."""
    username = unique_name("player")
    admin_session.create_account(username, "secret")
    admin_session.logout()

    accounts = {account.username: account for account in admin_session.list_all_users()}

    assert {ADMIN_USERNAME, username} <= set(accounts)
    assert accounts[ADMIN_USERNAME].role is UserRole.SERVER_ADMIN


def test_the_players_are_listed_to_an_administrator(
    admin_session: FrontendSession,
) -> None:
    """The players known by the server are listed to an administrator."""
    admin_session.join_game(
        admin_session.create_game(unique_name("game")), ParticipationRole.OBSERVER
    )

    players = admin_session.list_all_players()

    assert any(player.name == ADMIN_USERNAME for player in players)


def test_a_session_player_can_be_created(
    connected_session: FrontendSession,
) -> None:
    """An unauthenticated frontend may create its own player."""
    player_id = connected_session.create_player("guest")

    assert player_id
    assert connected_session.player_ids == (player_id,)
    game_id = connected_session.create_game(unique_name("game"))
    assert connected_session.join_game(game_id, ParticipationRole.OBSERVER) == player_id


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


def test_following_a_group_twice_logs_no_refusal(
    admin_session: FrontendSession,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Opening a group again does not send a subscription the server refuses."""
    group_id = admin_session.create_group(unique_name("group"))
    admin_session.subscribe_group(group_id)

    with caplog.at_level(logging.WARNING, logger="multiplayer_frontend.session"):
        admin_session.subscribe_group(group_id)

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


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
    with pytest.raises(ValueError) as raised:
        connected_session.create_game(unique_name("game"), min_players=-1)
    assert "min_players" in str(raised.value)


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


def test_the_participants_of_a_game_are_listed_to_its_creator(
    connected_session: FrontendSession, running_server: ServerHandle
) -> None:
    """Only the creator of a game reads its participants by default."""
    game_id = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    participants = connected_session.list_game_participants(game_id)

    assert [(player.player_id, role) for player, role in participants] == [
        (player_id, ParticipationRole.OBSERVER.value)
    ]
    visitor = FrontendSession()
    visitor.connect(running_server.host, running_server.port)
    try:
        with pytest.raises(ServerCommunicationError):
            visitor.list_game_participants(game_id)
    finally:
        visitor.disconnect()
    with pytest.raises(ValueError):
        connected_session.list_game_participants("")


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
    assert "No player" in str(raised.value)


def test_a_game_already_joined_cannot_be_joined_again(
    connected_session: FrontendSession,
) -> None:
    """The session does not join twice the same game with two players."""
    game_id = connected_session.create_game(unique_name("game"))
    connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    with pytest.raises(ServerCommunicationError):
        connected_session.join_game(game_id, ParticipationRole.OBSERVER)

    assert len(connected_session.player_ids) == 1


def test_a_banned_participation_releases_its_player(
    admin_session: FrontendSession,
) -> None:
    """A participation forgotten after a ban frees its player for a new game."""
    first = admin_session.create_game(unique_name("game"))
    second = admin_session.create_game(unique_name("game"))
    player_id = admin_session.join_game(first, ParticipationRole.OBSERVER)
    admin_session.kick(first, player_id)

    admin_session.forget_participation(first)

    assert admin_session.join_game(second, ParticipationRole.OBSERVER) == player_id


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


def test_a_finished_game_can_be_deleted(admin_session: FrontendSession) -> None:
    """An administrator may delete a finished game when the server allows it."""
    admin_session.set_server_config(finished_game_deletion_allowed=True)
    game_id = admin_session.create_game(unique_name("game"), max_players=2)
    admin_session.join_game(game_id, ParticipationRole.PLAYER)
    admin_session.control_game(game_id, GameAction.START)
    admin_session.control_game(game_id, GameAction.STOP)

    assert game_id in {game.game_id for game in admin_session.list_games()}
    admin_session.delete_game(game_id)
    assert game_id not in {game.game_id for game in admin_session.list_games()}


def test_a_pending_game_can_be_deleted(admin_session: FrontendSession) -> None:
    """An administrator may delete a game which has not started yet."""
    admin_session.set_server_config(pending_game_deletion_allowed=True)
    game_id = admin_session.create_game(unique_name("game"), max_players=2)
    admin_session.join_game(game_id, ParticipationRole.PLAYER)

    assert game_id in {game.game_id for game in admin_session.list_games()}
    admin_session.delete_pending_game(game_id)
    assert game_id not in {game.game_id for game in admin_session.list_games()}


def test_deleting_a_game_needs_an_identifier(
    admin_session: FrontendSession,
) -> None:
    """An empty identifier is refused before any request."""
    with pytest.raises(ValueError):
        admin_session.delete_game("")
    with pytest.raises(ValueError):
        admin_session.delete_pending_game("")


def test_the_minimum_number_of_players_is_published(
    connected_session: FrontendSession,
) -> None:
    """A created game is published with its minimum number of players."""
    game_id = connected_session.create_game(
        unique_name("game"), min_players=2, max_players=4
    )

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].min_players == 2
    assert games[game_id].has_enough_players is False


def test_a_minimum_above_the_maximum_is_capped_by_the_server(
    connected_session: FrontendSession,
) -> None:
    """The server caps the minimum number of players at the maximum."""
    game_id = connected_session.create_game(
        unique_name("game"), min_players=5, max_players=3
    )

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].min_players == 3


def test_a_game_without_enough_players_cannot_start(
    connected_session: FrontendSession, running_server: ServerHandle
) -> None:
    """The server refuses to start a game below its minimum of players."""
    game_id = connected_session.create_game(
        unique_name("game"), min_players=2, max_players=2
    )
    connected_session.join_game(game_id, ParticipationRole.PLAYER)

    with pytest.raises(ServerCommunicationError) as raised:
        connected_session.control_game(game_id, GameAction.START)
    assert "2 player" in str(raised.value)

    visitor = FrontendSession()
    visitor.connect(running_server.host, running_server.port)
    try:
        visitor.join_game(game_id, ParticipationRole.PLAYER)
        connected_session.control_game(game_id, GameAction.START)
    finally:
        visitor.disconnect()

    games = {game.game_id: game for game in connected_session.list_games()}
    assert games[game_id].state is GameState.IN_PROGRESS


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
    player_id = admin_session.join_game(game_id, ParticipationRole.OBSERVER)

    admin_session.kick(game_id, player_id, reason="Inappropriate behaviour")

    games = {game.game_id: game for game in admin_session.list_games()}
    assert games[game_id].observers_count == 0


def test_banning_a_participant_is_refused_below_the_group_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not remove a participant from a game."""
    game_id = connected_session.create_game(unique_name("game"))
    player_id = connected_session.join_game(game_id, ParticipationRole.PLAYER)

    with pytest.raises(ServerCommunicationError):
        connected_session.kick(game_id, player_id)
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
    assert config.participants_visible_to_all is False
    assert config.finished_game_deletion_allowed is False
    assert config.finished_game_deletion_authority == 0
    assert config.pending_game_deletion_allowed is False
    assert config.pending_game_deletion_authority == 0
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
        participants_visible_to_all=True,
        finished_game_deletion_allowed=True,
        finished_game_deletion_authority=2,
        pending_game_deletion_allowed=True,
        pending_game_deletion_authority=2,
        persistence_enabled=True,
        persistence_periodicity=45,
        persistence_on_change=True,
    )

    assert set(updated) == {
        "user_registration_enabled",
        "orphan_games_allowed",
        "unauthenticated_game_creation_allowed",
        "unauthenticated_player_join_allowed",
        "unauthenticated_observer_join_allowed",
        "participants_visible_to_all",
        "finished_game_deletion_allowed",
        "finished_game_deletion_authority",
        "pending_game_deletion_allowed",
        "pending_game_deletion_authority",
        "persistence_enabled",
        "persistence_periodicity",
        "persistence_on_change",
    }
    config = admin_session.get_server_config()
    assert config.user_registration_enabled is False
    assert config.orphan_games_allowed is False
    assert config.unauthenticated_game_creation_allowed is False
    assert config.unauthenticated_player_join_allowed is False
    assert config.unauthenticated_observer_join_allowed is False
    assert config.participants_visible_to_all is True
    assert config.finished_game_deletion_allowed is True
    assert config.finished_game_deletion_authority == 2
    assert config.pending_game_deletion_allowed is True
    assert config.pending_game_deletion_authority == 2
    assert config.persistence_enabled is True
    assert config.persistence_periodicity == 45
    assert config.persistence_on_change is True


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
    admin_session: FrontendSession,
    restart_completed: threading.Event,
) -> None:
    """The server completes the requested restart."""
    admin_session.control_server(ServerAction.RESTART, delay=0.0)
    assert restart_completed.wait(timeout=10), "The server did not finish restarting"

    with pytest.raises(ValueError):
        admin_session.control_server(ServerAction.RESTART, delay=-1)


def test_stopping_the_server_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not stop the server."""
    with pytest.raises(ServerCommunicationError):
        connected_session.control_server(ServerAction.STOP)


def test_the_server_can_be_asked_to_save_persistence(
    persisting_server: ServerHandle, session: FrontendSession
) -> None:
    """The persistence save request is accepted by the server."""
    session.connect(persisting_server.host, persisting_server.port)
    session.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    session.save_persistence()


def test_saving_persistence_when_disabled_raises_an_error(
    admin_session: FrontendSession,
) -> None:
    """The server returns an error when persistence is disabled."""
    with pytest.raises(ServerCommunicationError):
        admin_session.save_persistence()


def test_saving_persistence_is_refused_below_the_administration_level(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may not ask the server to persist data."""
    with pytest.raises(ServerCommunicationError):
        connected_session.save_persistence()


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


def test_a_full_notification_queue_drops_the_new_messages(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Notifications that nobody reads cannot exhaust the memory."""
    monkeypatch.setattr(session_module, "NOTIFICATION_QUEUE_SIZE", 2)
    session = FrontendSession()

    with caplog.at_level(logging.WARNING, logger=session_module.__name__):
        for index in range(3):
            session._collect_notification({"type": "GROUP_GAME_UPDATED", "index": index})

    assert [message["index"] for message in session.pop_notifications()] == [0, 1]
    assert "full" in caplog.text


# ---------------------------------------------------------------------- #
# Failures of the transport
# ---------------------------------------------------------------------- #
class ScriptedClient:
    """Stand-in for `multiplayer.client.GameClient` following a script.

    A real server cannot be made to drop a connection in the middle of a
    request, or to raise every exception of the multiplayer library, so
    these situations are reproduced by this object.

    Attributes:
        answers (dict[str, object]): The payload returned, or the exception
            raised, for each command. A command missing from the script
            answers an empty payload.
        requests (list[tuple[str, float, dict[str, Any]]]): The command, the
            timeout and the arguments of every request sent.
        is_connected (bool): Whether the client is connected.
        login_outcome (object): The user returned, or the exception raised,
            by `login`.
        disconnect_error (OSError | None): The exception raised by
            `disconnect`, when any.
    """

    def __init__(self) -> None:
        """Initializes a disconnected client without any script."""
        self.answers: dict[str, object] = {}
        self.requests: list[tuple[str, float, dict[str, Any]]] = []
        self.is_connected: bool = False
        self.login_outcome: object = None
        self.disconnect_error: OSError | None = None

    def connect(self) -> None:
        """Opens the simulated connection."""
        self.is_connected = True

    def disconnect(self) -> None:
        """Closes the simulated connection.

        Raises:
            OSError: When `disconnect_error` is set.
        """
        self.is_connected = False
        if self.disconnect_error is not None:
            raise self.disconnect_error

    def on_notification(self, notification_type: str, handler: Any) -> None:
        """Ignores the subscription to a notification.

        Args:
            notification_type (str): The type of the notification.
            handler (Any): The handler of the notification.
        """

    def send_request(
        self, command: str, timeout: float, **arguments: Any
    ) -> dict[str, Any]:
        """Answers a request according to the script.

        Args:
            command (str): The command of the request.
            timeout (float): The maximum waiting time of the request.
            **arguments: The payload of the request.

        Returns:
            dict[str, Any]: The scripted payload.

        Raises:
            Exception: The scripted exception, when there is one.
        """
        self.requests.append((command, timeout, arguments))
        answer = self.answers.get(command, {})
        if isinstance(answer, BaseException):
            raise answer
        return answer  # type: ignore[return-value]

    def login(self, username: str, password: str) -> Any:
        """Authenticates according to the script.

        Args:
            username (str): The name of the account.
            password (str): The password of the account.

        Returns:
            Any: The scripted user.

        Raises:
            Exception: The scripted exception, when there is one.
        """
        if isinstance(self.login_outcome, BaseException):
            raise self.login_outcome
        return self.login_outcome


@pytest.fixture
def scripted() -> ScriptedClient:
    """Provides a scripted protocol client.

    Returns:
        ScriptedClient: The client, not connected yet.
    """
    return ScriptedClient()


@pytest.fixture
def scripted_session(scripted: ScriptedClient) -> FrontendSession:
    """Provides a session connected through the scripted client.

    Args:
        scripted (ScriptedClient): The client used by the session.

    Returns:
        FrontendSession: The session, at the `BASE` access level.
    """
    created = FrontendSession(client_factory=lambda **_: scripted)
    created.connect("192.168.1.20", 65432, name="Scripted server")
    return created


def test_the_client_is_built_with_the_address_of_the_server() -> None:
    """The protocol client receives the address and the security option."""
    built: list[dict[str, Any]] = []

    def factory(**arguments: Any) -> ScriptedClient:
        """Builds a scripted client and remembers its arguments.

        Args:
            **arguments: The arguments given by the session.

        Returns:
            ScriptedClient: The built client.
        """
        built.append(arguments)
        return ScriptedClient()

    session = FrontendSession(client_factory=factory)
    session.connect("192.168.1.20", 65432, use_tls=True, name="Secure")

    assert built == [{"host": "192.168.1.20", "port": 65432, "use_tls": True}]
    assert session.use_tls is True
    assert session.server_name == "Secure"


def test_a_lost_connection_is_reported_with_its_code(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """A request that cannot be sent is tagged as a lost connection."""
    scripted.answers["GROUP_LIST"] = ConnectionResetError("Reset by peer.")

    with pytest.raises(ServerCommunicationError) as raised:
        scripted_session.list_groups()

    assert raised.value.error_code == "CONNECTION_LOST"
    assert "192.168.1.20:65432" in str(raised.value)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (PasswordError("Wrong password."), "INVALID_CREDENTIALS"),
        (PlayerNotFoundError("player-1"), "PLAYER_NOT_FOUND"),
        (UserNotFoundError("someone"), "USER_NOT_FOUND"),
        (MultiplayerError("Refused."), None),
    ],
)
def test_the_errors_of_the_library_keep_their_meaning(
    scripted_session: FrontendSession,
    scripted: ScriptedClient,
    error: Exception,
    code: str | None,
) -> None:
    """Each exception of the multiplayer library maps to an error code.

    Args:
        scripted_session (FrontendSession): The session under test.
        scripted (ScriptedClient): The client used by the session.
        error (Exception): The exception raised by the library.
        code (str | None): The expected error code.
    """
    scripted.answers["GAME_LIST"] = error

    with pytest.raises(ServerCommunicationError) as raised:
        scripted_session.list_games()

    assert raised.value.error_code == code
    assert raised.value.__cause__ is error


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (PasswordError("Wrong password."), "INVALID_CREDENTIALS"),
        (UserNotFoundError("someone"), "USER_NOT_FOUND"),
        (MultiplayerError("Refused."), None),
        (OSError("Network unreachable."), None),
    ],
)
def test_the_errors_of_the_authentication_keep_their_meaning(
    scripted_session: FrontendSession,
    scripted: ScriptedClient,
    error: Exception,
    code: str | None,
) -> None:
    """Each failure of the authentication maps to an error code.

    Args:
        scripted_session (FrontendSession): The session under test.
        scripted (ScriptedClient): The client used by the session.
        error (Exception): The exception raised by the library.
        code (str | None): The expected error code.
    """
    scripted.login_outcome = error

    with pytest.raises(ServerCommunicationError) as raised:
        scripted_session.login("someone", "secret")

    assert raised.value.error_code == code
    assert scripted_session.access_level is AccessLevel.BASE


def test_a_connection_that_cannot_be_closed_is_forgotten_anyway(
    scripted_session: FrontendSession,
    scripted: ScriptedClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failure while closing the connection does not raise."""
    scripted.disconnect_error = OSError("Already closed.")

    with caplog.at_level(logging.WARNING, logger=session_module.__name__):
        scripted_session.disconnect()

    assert scripted_session.is_connected is False
    assert "Already closed." in caplog.text


def test_the_access_level_granted_by_the_server_password_is_kept(
    scripted: ScriptedClient,
) -> None:
    """The level returned by the server password check is not lowered."""
    scripted.answers["SERVER_AUTH"] = {"access_level": "PLAYER"}
    session = FrontendSession(client_factory=lambda **_: scripted)

    session.connect("192.168.1.20", 65432, password="secret")

    assert session.access_level is AccessLevel.PLAYER
    assert scripted.requests[0] == ("SERVER_AUTH", REQUEST_TIMEOUT, {"password": "secret"})


def test_malformed_listings_are_read_as_empty(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """A listing without its list returns nothing instead of failing."""
    scripted.answers.update(
        {
            "USER_LIST": {"users": None},
            "USER_LIST_ALL": {"users": "admin"},
            "PLAYER_LIST_ALL": {},
            "GROUP_LIST": {"groups": {"id": "group-1"}},
            "GAME_LIST": {"games": ["not a game"]},
        }
    )

    assert scripted_session.list_users() == []
    assert scripted_session.list_all_users() == []
    assert scripted_session.list_all_players() == []
    assert scripted_session.list_groups() == []
    assert scripted_session.list_games() == []


def test_a_server_status_without_information_keeps_the_known_name(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """An empty status leaves the name received on connection in place."""
    scripted.answers["SERVER_INFO_GET"] = {"info": None}
    scripted.answers["SERVER_CONFIG_GET"] = {"config": []}

    info = scripted_session.server_info()
    config = scripted_session.get_server_config()

    assert info.name == ""
    assert scripted_session.server_name == "Scripted server"
    assert config.user_registration_enabled is True


def test_a_player_creation_without_identifier_returns_nothing(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """A creation answer without a player identifier creates no player."""
    scripted.answers["PLAYER_CREATE"] = {"player_id": None}

    assert scripted_session.create_player("guest") == ""
    assert scripted_session.player_ids == ()


def test_a_guest_name_is_generated_to_join_a_game(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """An unauthenticated frontend joins under a name built from its session."""
    scripted.answers["PLAYER_CREATE"] = {"player_id": "player-1"}

    scripted_session.join_game("game-1", ParticipationRole.OBSERVER)

    commands = {command: arguments for command, _, arguments in scripted.requests}
    assert commands["PLAYER_CREATE"]["name"] == f"guest-{scripted_session.ID[:8]}"
    assert commands["GAME_JOIN"] == {
        "game_id": "game-1",
        "player_id": "player-1",
        "role": "OBSERVER",
    }


def test_a_free_player_is_reset_before_joining_a_game(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """Reusing a player sends the reset of its state before the join."""
    scripted.answers["PLAYER_CREATE"] = {"player_id": "player-1"}
    scripted_session.create_player("guest")

    scripted_session.join_game("game-1", ParticipationRole.OBSERVER)

    sent = [(command, arguments) for command, _, arguments in scripted.requests]
    assert sent[-2:] == [
        ("PLAYER_UPDATE", {"player_id": "player-1", "reset_state": True}),
        (
            "GAME_JOIN",
            {"game_id": "game-1", "player_id": "player-1", "role": "OBSERVER"},
        ),
    ]


def test_a_player_that_cannot_be_reset_is_replaced(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """A player the server no longer knows is not used to join a game."""
    scripted.answers["PLAYER_CREATE"] = {"player_id": "player-1"}
    scripted_session.create_player("guest")
    scripted.answers["PLAYER_UPDATE"] = MultiplayerError(
        "Player not found in this session."
    )
    scripted.answers["PLAYER_CREATE"] = {"player_id": "player-2"}

    assert scripted_session.join_game("game-1", ParticipationRole.OBSERVER) == "player-2"

    joins = [
        arguments for command, _, arguments in scripted.requests
        if command == "GAME_JOIN"
    ]
    assert [join["player_id"] for join in joins] == ["player-2"]


def test_a_disruptive_setting_waits_briefly_for_its_answer(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """Renaming the server uses the short timeout, other settings do not."""
    scripted.answers["SERVER_CONFIG_SET"] = {"updated_fields": ["name", 42]}

    assert scripted_session.set_server_config(name="Renamed") == ("name",)
    scripted_session.set_server_config(orphan_games_allowed=False)

    timeouts = [
        timeout for command, timeout, _ in scripted.requests
        if command == "SERVER_CONFIG_SET"
    ]
    assert timeouts == [DISRUPTIVE_REQUEST_TIMEOUT, REQUEST_TIMEOUT]


def test_an_answer_without_the_applied_fields_lists_the_sent_ones(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """When the server does not list the applied fields, all are assumed."""
    scripted.answers["SERVER_CONFIG_SET"] = {}

    applied = scripted_session.set_server_config(
        orphan_games_allowed=False, user_registration_enabled=True
    )

    assert set(applied) == {"orphan_games_allowed", "user_registration_enabled"}


def test_a_lost_connection_after_a_disruptive_setting_is_a_success(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """The server drops every client once its password changed."""
    scripted.answers["SERVER_CONFIG_SET"] = TimeoutError("No answer.")

    applied = scripted_session.set_server_config(server_password="new-secret")

    assert applied == ("server_password",)
    assert scripted_session.is_connected is False


def test_a_lost_connection_after_a_normal_setting_is_a_failure(
    scripted_session: FrontendSession, scripted: ScriptedClient
) -> None:
    """Only the disruptive settings explain a lost connection."""
    scripted.answers["SERVER_CONFIG_SET"] = TimeoutError("No answer.")

    with pytest.raises(ServerCommunicationError) as raised:
        scripted_session.set_server_config(orphan_games_allowed=False)

    assert raised.value.error_code == "CONNECTION_LOST"


def test_renaming_a_real_server_disconnects_the_frontend(
    admin_session: FrontendSession, running_server: ServerHandle
) -> None:
    """A real server applies its new name and drops the frontend."""
    applied = admin_session.set_server_config(name="Renamed server")

    assert applied == ("name",)
    assert admin_session.is_connected is False
    admin_session.connect(running_server.host, running_server.port)
    admin_session.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    assert admin_session.server_info().name == "Renamed server"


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
