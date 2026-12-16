"""Tests of the data objects mirroring the answers of the server."""

import pytest

from multiplayer_frontend.constants import (
    AccessLevel,
    GameColor,
    GameState,
    OptionTarget,
    ParticipationRole,
    UserRole,
)
from multiplayer_frontend.models import (
    DiscoveredServer,
    GameParticipation,
    GameSummary,
    GroupSummary,
    PlayerOption,
    PlayerRecord,
    ServerConfig,
    ServerInfo,
    UserAccount,
)


def test_a_discovery_answer_is_parsed() -> None:
    """Every field of a discovery answer is read."""
    server = DiscoveredServer.from_payload(
        {
            "name": "Local game server",
            "host": "192.168.1.20",
            "port": 65432,
            "unencrypted_port": 65433,
            "use_tls": True,
            "password_required": True,
            "instance_id": "0f8fad5b-d9cb-469f-a165-70867728950e",
        }
    )

    assert server == DiscoveredServer(
        name="Local game server",
        host="192.168.1.20",
        port=65432,
        unencrypted_port=65433,
        use_tls=True,
        password_required=True,
        instance_id="0f8fad5b-d9cb-469f-a165-70867728950e",
    )


def test_a_discovery_answer_without_optional_fields_is_parsed() -> None:
    """Missing fields of a discovery answer fall back to neutral values."""
    server = DiscoveredServer.from_payload({"host": "10.0.0.1", "port": 1234})

    assert server.name == ""
    assert server.unencrypted_port is None
    assert server.use_tls is False
    assert server.password_required is False
    assert server.instance_id is None


def test_the_status_of_a_server_is_parsed() -> None:
    """Every field of the status of a server is read."""
    info = ServerInfo.from_payload(
        {
            "name": "Main Server",
            "uptime": 3600.5,
            "connected_clients": 12,
            "use_tls": True,
            "user_registration_enabled": False,
        }
    )

    assert info.name == "Main Server"
    assert info.uptime == pytest.approx(3600.5)
    assert info.connected_clients == 12
    assert info.use_tls is True
    assert info.user_registration_enabled is False


def test_an_empty_status_keeps_its_default_values() -> None:
    """An empty status object keeps neutral values."""
    info = ServerInfo.from_payload({})

    assert info.name == ""
    assert info.uptime == pytest.approx(0.0)
    assert info.connected_clients == 0


def test_the_configuration_of_a_server_is_parsed() -> None:
    """Every setting of a server configuration is read."""
    config = ServerConfig.from_payload(
        {
            "user_registration_enabled": False,
            "orphan_games_allowed": False,
            "unauthenticated_game_creation_allowed": False,
            "unauthenticated_player_join_allowed": False,
            "unauthenticated_observer_join_allowed": True,
            "participants_visible_to_all": True,
            "finished_game_deletion_allowed": True,
            "finished_game_deletion_authority": 2,
            "pending_game_deletion_allowed": True,
            "pending_game_deletion_authority": 1,
            "hidden": True,
            "persistence_enabled": True,
            "persistence_periodicity": 30,
            "persistence_on_change": True,
            "server_password_set": True,
        }
    )

    assert config.user_registration_enabled is False
    assert config.orphan_games_allowed is False
    assert config.unauthenticated_game_creation_allowed is False
    assert config.unauthenticated_player_join_allowed is False
    assert config.unauthenticated_observer_join_allowed is True
    assert config.participants_visible_to_all is True
    assert config.finished_game_deletion_allowed is True
    assert config.finished_game_deletion_authority == 2
    assert config.pending_game_deletion_allowed is True
    assert config.pending_game_deletion_authority == 1
    assert config.hidden is True
    assert config.persistence_enabled is True
    assert config.persistence_periodicity == 30
    assert config.persistence_on_change is True
    assert config.server_password_set is True


def test_an_empty_configuration_allows_everything() -> None:
    """A configuration without any field keeps the permissive defaults."""
    config = ServerConfig.from_payload({})

    assert config.user_registration_enabled is True
    assert config.orphan_games_allowed is True
    assert config.unauthenticated_game_creation_allowed is True
    assert config.persistence_enabled is False
    assert config.persistence_periodicity == 0
    assert config.persistence_on_change is False
    assert config.finished_game_deletion_allowed is False
    assert config.finished_game_deletion_authority == 0
    assert config.pending_game_deletion_allowed is False
    assert config.pending_game_deletion_authority == 0
    assert config.server_password_set is False


def test_an_unknown_deletion_authority_falls_back_to_the_default() -> None:
    """An authority sent by a newer server cannot break the frontend."""
    config = ServerConfig.from_payload(
        {"finished_game_deletion_allowed": True, "finished_game_deletion_authority": 7}
    )

    assert config.finished_game_deletion_allowed is True
    assert config.finished_game_deletion_authority == 0

    config = ServerConfig.from_payload(
        {"pending_game_deletion_allowed": True, "pending_game_deletion_authority": 7}
    )

    assert config.pending_game_deletion_allowed is True
    assert config.pending_game_deletion_authority == 0


def test_a_group_summary_is_parsed() -> None:
    """Every field of a group summary is read."""
    group = GroupSummary.from_payload(
        {
            "group_id": "uuid-1",
            "name": "Summer tournament",
            "games_count": 5,
            "requires_password": True,
        }
    )

    assert group == GroupSummary(
        group_id="uuid-1",
        name="Summer tournament",
        games_count=5,
        requires_password=True,
    )


def test_a_game_summary_is_parsed() -> None:
    """Every field of a game summary is read, including its group."""
    game = GameSummary.from_payload(
        {
            "game_id": "uuid-1",
            "name": "Game A",
            "state": "IN_PROGRESS",
            "players_count": 2,
            "max_players": 4,
            "observers_count": 3,
            "max_observers": 10,
            "requires_password": True,
        },
        group_id="group-1",
    )

    assert game.game_id == "uuid-1"
    assert game.state is GameState.IN_PROGRESS
    assert game.players_count == 2
    assert game.max_players == 4
    assert game.observers_count == 3
    assert game.max_observers == 10
    assert game.requires_password is True
    assert game.group_id == "group-1"


def test_an_unlimited_game_is_parsed() -> None:
    """A `null` maximum means an unlimited number of participants."""
    game = GameSummary.from_payload(
        {
            "game_id": "uuid-1",
            "name": "Game A",
            "max_players": None,
            "max_observers": None,
        }
    )

    assert game.max_players is None
    assert game.max_observers is None
    assert game.has_player_room is True
    assert game.has_observer_room is True


def test_the_minimum_number_of_players_is_parsed() -> None:
    """The minimum number of players required to start a game is read."""
    game = GameSummary.from_payload(
        {"game_id": "uuid-1", "players_count": 1, "min_players": 2}
    )

    assert game.min_players == 2
    assert game.has_enough_players is False


def test_a_missing_or_invalid_minimum_means_no_minimum() -> None:
    """Without a valid minimum, a game can start without any player."""
    missing = GameSummary.from_payload({"game_id": "uuid-1"})
    negative = GameSummary.from_payload({"game_id": "uuid-1", "min_players": -3})
    malformed = GameSummary.from_payload({"game_id": "uuid-1", "min_players": "two"})

    for game in (missing, negative, malformed):
        assert game.min_players == 0
        assert game.has_enough_players is True


@pytest.mark.parametrize(
    ("players", "minimum", "expected"),
    [(0, 0, True), (1, 2, False), (2, 2, True), (3, 2, True)],
)
def test_a_game_has_enough_players_once_its_minimum_is_reached(
    players: int, minimum: int, expected: bool
) -> None:
    """A game can be started once it gathers its minimum number of players."""
    game = GameSummary(
        game_id="uuid-1", name="Game", players_count=players, min_players=minimum
    )

    assert game.has_enough_players is expected


def test_an_unknown_game_state_falls_back_to_pending() -> None:
    """A state outside the protocol is read as a waiting game."""
    game = GameSummary.from_payload({"game_id": "uuid-1", "state": "UNKNOWN"})

    assert game.state is GameState.PENDING


def test_a_full_game_has_no_room_left() -> None:
    """A game at its maximum accepts nobody else."""
    game = GameSummary(
        game_id="uuid-1",
        name="Full",
        players_count=4,
        max_players=4,
        observers_count=10,
        max_observers=10,
    )

    assert game.has_player_room is False
    assert game.has_observer_room is False


@pytest.mark.parametrize(
    ("state", "observers", "maximum", "expected"),
    [
        (GameState.PENDING, 0, 10, GameColor.GREEN),
        (GameState.PENDING, 10, 10, GameColor.GREEN),
        (GameState.IN_PROGRESS, 3, 10, GameColor.YELLOW),
        (GameState.IN_PROGRESS, 10, 10, GameColor.ORANGE),
        (GameState.IN_PROGRESS, 0, None, GameColor.YELLOW),
        (GameState.IN_PROGRESS, 0, 0, GameColor.ORANGE),
        (GameState.PAUSING, 1, 10, GameColor.YELLOW),
        (GameState.PAUSING, 10, 10, GameColor.ORANGE),
        (GameState.FINISHED, 0, 10, GameColor.RED),
        (GameState.FINISHED, 10, 10, GameColor.RED),
    ],
)
def test_the_colour_of_a_game_follows_its_state(
    state: GameState, observers: int, maximum: int | None, expected: GameColor
) -> None:
    """The colour of a game square follows its state and its free room.

    Args:
        state (GameState): The state of the game.
        observers (int): The current number of spectators.
        maximum (int | None): The maximum number of spectators.
        expected (GameColor): The expected colour.
    """
    game = GameSummary(
        game_id="uuid-1",
        name="Game",
        state=state,
        observers_count=observers,
        max_observers=maximum,
    )

    assert game.color is expected


def test_the_state_shortcuts_of_a_game() -> None:
    """The shortcuts describing the state of a game agree with it."""
    pending = GameSummary(game_id="1", name="A", state=GameState.PENDING)
    running = GameSummary(game_id="2", name="B", state=GameState.IN_PROGRESS)
    paused = GameSummary(game_id="3", name="C", state=GameState.PAUSING)
    over = GameSummary(game_id="4", name="D", state=GameState.FINISHED)

    assert (pending.is_running, pending.is_finished) == (False, False)
    assert (running.is_running, running.is_finished) == (True, False)
    assert (paused.is_running, paused.is_finished) == (True, False)
    assert (over.is_running, over.is_finished) == (False, True)


def test_a_user_account_is_parsed() -> None:
    """Every field of a user account is read."""
    account = UserAccount.from_payload(
        {
            "username": "bob",
            "role": "GROUP_ADMIN",
            "managed_groups": ["group-1", "group-2", 7],
        }
    )

    assert account.username == "bob"
    assert account.role is UserRole.GROUP_ADMIN
    assert account.managed_groups == ("group-1", "group-2")


def test_the_access_level_of_an_account_follows_its_role() -> None:
    """Each role grants its own access level."""
    assert (
        UserAccount(username="a", role=UserRole.PLAYER).access_level
        is AccessLevel.PLAYER
    )
    assert (
        UserAccount(username="b", role=UserRole.GROUP_ADMIN).access_level
        is AccessLevel.GROUP_ADMIN
    )
    assert (
        UserAccount(username="c", role=UserRole.SERVER_ADMIN).access_level
        is AccessLevel.ADMIN
    )


def test_an_unknown_role_falls_back_to_player() -> None:
    """A role outside the protocol is read as a plain player."""
    account = UserAccount.from_payload({"username": "bob", "role": "REFEREE"})

    assert account.role is UserRole.PLAYER


def test_a_player_and_its_games_are_parsed() -> None:
    """A player description holds the games the player takes part in."""
    player = PlayerRecord.from_payload(
        {
            "player_id": "uuid-1",
            "name": "Alice",
            "connected": True,
            "is_persistent": True,
            "games": [
                {
                    "game_id": "game-1",
                    "name": "Chess game",
                    "state": "IN_PROGRESS",
                    "role": "PLAYER",
                },
                {"game_id": "game-2", "name": "Poker", "role": "OBSERVER"},
            ],
        }
    )

    assert player.player_id == "uuid-1"
    assert player.connected is True
    assert player.is_persistent is True
    assert player.games == (
        GameParticipation(
            game_id="game-1",
            name="Chess game",
            state=GameState.IN_PROGRESS,
            role=ParticipationRole.PLAYER,
        ),
        GameParticipation(
            game_id="game-2",
            name="Poker",
            state=GameState.PENDING,
            role=ParticipationRole.OBSERVER,
        ),
    )


def test_a_player_without_game_is_parsed() -> None:
    """A player taking part in no game holds an empty list of games."""
    player = PlayerRecord.from_payload({"player_id": "uuid-1", "name": "Alice"})

    assert player.games == ()


def test_a_player_holds_the_values_of_its_creation_form() -> None:
    """A participant carries the values chosen for the options of the form."""
    player = PlayerRecord.from_payload(
        {
            "player_id": "uuid-1",
            "name": "Alice",
            "role": "PLAYER",
            "options": [
                {"option_id": "option-1", "name": "Colour", "value": "white"},
                {
                    "option_id": "option-2",
                    "name": "Nickname",
                    "value": "Ace",
                    "target": "ATTRIBUTE",
                    "attribute": "name",
                },
            ],
        }
    )

    assert player.options == (
        PlayerOption(option_id="option-1", name="Colour", value="white"),
        PlayerOption(
            option_id="option-2",
            name="Nickname",
            value="Ace",
            target=OptionTarget.ATTRIBUTE,
            attribute="name",
        ),
    )


def test_an_unknown_participation_role_falls_back_to_player() -> None:
    """A participation role outside the protocol is read as a player."""
    participation = GameParticipation.from_payload(
        {"game_id": "game-1", "role": "REFEREE"}
    )

    assert participation.role is ParticipationRole.PLAYER


def test_malformed_fields_are_ignored() -> None:
    """A field of an unexpected type falls back to a neutral value."""
    game = GameSummary.from_payload(
        {
            "game_id": 42,
            "name": None,
            "players_count": "many",
            "max_players": True,
            "observers_count": 2.0,
        }
    )

    assert game.game_id == ""
    assert game.name == ""
    assert game.players_count == 0
    assert game.max_players is None
    assert game.observers_count == 2
