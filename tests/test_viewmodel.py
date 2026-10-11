"""Tests of the decisions taken by the user interface."""

import pytest

from multiplayer_frontend.constants import (
    AccessLevel,
    GameState,
    MainAreaMode,
    ParticipationRole,
    UserRole,
)
from multiplayer_frontend.models import GameSummary, GroupSummary, ServerConfig
from multiplayer_frontend.viewmodel import (
    GameActionKind,
    GroupClickBehaviour,
    access_level_label_key,
    administered_groups,
    can_administer_group,
    can_create_account,
    created_games,
    format_capacity,
    game_actions,
    game_state_label_key,
    group_click_behaviour,
    home_sections,
    menu_entries,
    orphan_games,
    participating_games,
    participation_marker_key,
    participation_role_label_key,
    role_label_key,
    show_server_info_area,
    unfinished,
    visible_groups,
)


def game(
    identifier: str = "game-1",
    *,
    state: GameState = GameState.PENDING,
    players: int = 0,
    max_players: int | None = 4,
    observers: int = 0,
    max_observers: int | None = 10,
    requires_password: bool = False,
    group_id: str | None = None,
) -> GameSummary:
    """Builds a game summary for a test.

    Args:
        identifier (str): The identifier of the game.
        state (GameState): The state of the game.
        players (int): The current number of players.
        max_players (int | None): The maximum number of players.
        observers (int): The current number of spectators.
        max_observers (int | None): The maximum number of spectators.
        requires_password (bool): Whether the game is password-protected.
        group_id (str | None): The group owning the game.

    Returns:
        GameSummary: The built game.
    """
    return GameSummary(
        game_id=identifier,
        name=identifier.upper(),
        state=state,
        players_count=players,
        max_players=max_players,
        observers_count=observers,
        max_observers=max_observers,
        requires_password=requires_password,
        group_id=group_id,
    )


def group(
    identifier: str = "group-1", *, protected: bool = False, games: int = 0
) -> GroupSummary:
    """Builds a group summary for a test.

    Args:
        identifier (str): The identifier of the group.
        protected (bool): Whether the group is password-protected.
        games (int): The number of games of the group.

    Returns:
        GroupSummary: The built group.
    """
    return GroupSummary(
        group_id=identifier,
        name=identifier.upper(),
        games_count=games,
        requires_password=protected,
    )


# ---------------------------------------------------------------------- #
# Labels
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (AccessLevel.OPEN, "access_level.open"),
        (AccessLevel.BASE, "access_level.base"),
        (AccessLevel.PLAYER, "access_level.player"),
        (AccessLevel.GROUP_ADMIN, "access_level.group_admin"),
        (AccessLevel.ADMIN, "access_level.admin"),
    ],
)
def test_every_access_level_has_a_label(level: AccessLevel, expected: str) -> None:
    """Each access level is named by its own translation key.

    Args:
        level (AccessLevel): The access level.
        expected (str): The expected translation key.
    """
    assert access_level_label_key(level) == expected


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (UserRole.PLAYER, "role.player"),
        (UserRole.GROUP_ADMIN, "role.group_admin"),
        (UserRole.SERVER_ADMIN, "role.server_admin"),
    ],
)
def test_every_role_has_a_label(role: UserRole, expected: str) -> None:
    """Each user role is named by its own translation key.

    Args:
        role (UserRole): The user role.
        expected (str): The expected translation key.
    """
    assert role_label_key(role) == expected


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (GameState.PENDING, "game.state_pending"),
        (GameState.IN_PROGRESS, "game.state_in_progress"),
        (GameState.PAUSING, "game.state_pausing"),
        (GameState.FINISHED, "game.state_finished"),
    ],
)
def test_every_game_state_has_a_label(state: GameState, expected: str) -> None:
    """Each game state is named by its own translation key.

    Args:
        state (GameState): The game state.
        expected (str): The expected translation key.
    """
    assert game_state_label_key(state) == expected


def test_the_marker_of_a_participation() -> None:
    """A player is marked with a "P" and a spectator with an "O"."""
    assert participation_marker_key(ParticipationRole.PLAYER) == "game.marker_player"
    assert (
        participation_marker_key(ParticipationRole.OBSERVER)
        == "game.marker_spectator"
    )


def test_the_label_of_a_participation() -> None:
    """A player is named with "game.role_player" and an observer with "game.role_observer"."""
    assert (
        participation_role_label_key(ParticipationRole.PLAYER)
        == "game.role_player"
    )
    assert (
        participation_role_label_key(ParticipationRole.OBSERVER)
        == "game.role_observer"
    )
    assert participation_role_label_key("PLAYER") == "game.role_player"
    assert participation_role_label_key("OBSERVER") == "game.role_observer"


def test_a_capacity_is_formatted() -> None:
    """A number of participants is displayed out of its maximum."""
    assert format_capacity(3, 5) == "3/5"
    assert format_capacity(3, None) == "3/∞"


# ---------------------------------------------------------------------- #
# Areas
# ---------------------------------------------------------------------- #
def test_the_server_information_area_needs_a_connection() -> None:
    """The server information area is hidden while not connected."""
    assert show_server_info_area(False) is False
    assert show_server_info_area(True) is True


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (AccessLevel.OPEN, (MainAreaMode.HOME,)),
        (AccessLevel.BASE, (MainAreaMode.HOME,)),
        (AccessLevel.PLAYER, (MainAreaMode.HOME,)),
        (AccessLevel.GROUP_ADMIN, (MainAreaMode.HOME,)),
        (
            AccessLevel.ADMIN,
            (
                MainAreaMode.HOME,
                MainAreaMode.USER_MANAGEMENT,
                MainAreaMode.SERVER_SETTINGS,
            ),
        ),
    ],
)
def test_the_menu_offers_the_settings_to_an_administrator_only(
    level: AccessLevel, expected: tuple[MainAreaMode, ...]
) -> None:
    """Only a server administrator may manage the users and the settings.

    Args:
        level (AccessLevel): The access level of the frontend.
        expected (tuple[MainAreaMode, ...]): The expected menu entries.
    """
    assert menu_entries(level) == expected


def test_a_disconnected_frontend_only_shows_the_connection_form() -> None:
    """While not connected, the main area only offers to connect."""
    sections = home_sections(AccessLevel.OPEN, False)

    assert sections.connection_form is True
    assert sections.title is False
    assert sections.groups is False


def test_the_sections_of_a_basic_connection() -> None:
    """A basic connection shows the groups and the orphan games."""
    sections = home_sections(AccessLevel.BASE, True, ServerConfig())

    assert sections.connection_form is False
    assert sections.title is True
    assert sections.groups is True
    assert sections.new_game_button is True
    assert sections.new_group_button is False
    assert sections.administered_groups is False
    assert sections.created_games is False
    assert sections.participating_games is False
    assert sections.orphan_games is True


def test_a_basic_connection_may_lose_the_game_creation_button() -> None:
    """The `New game` button follows the configuration of the server."""
    config = ServerConfig(unauthenticated_game_creation_allowed=False)

    sections = home_sections(AccessLevel.BASE, True, config)

    assert sections.new_game_button is False


def test_an_authenticated_player_keeps_the_game_creation_button() -> None:
    """An authenticated player may create a game whatever the server says."""
    config = ServerConfig(unauthenticated_game_creation_allowed=False)

    sections = home_sections(AccessLevel.PLAYER, True, config)

    assert sections.new_game_button is True
    assert sections.created_games is True
    assert sections.participating_games is True


def test_the_sections_of_a_group_administrator() -> None:
    """A group administrator sees the groups they administer separately."""
    sections = home_sections(AccessLevel.GROUP_ADMIN, True, ServerConfig())

    assert sections.administered_groups is True
    assert sections.new_group_button is False


def test_the_sections_of_a_server_administrator() -> None:
    """A server administrator may create a group and administers them all."""
    sections = home_sections(AccessLevel.ADMIN, True, ServerConfig())

    assert sections.new_group_button is True
    assert sections.administered_groups is False
    assert sections.groups is True


def test_the_orphan_games_follow_the_configuration_of_the_server() -> None:
    """The orphan games are hidden when the server forbids them."""
    config = ServerConfig(orphan_games_allowed=False)

    assert home_sections(AccessLevel.ADMIN, True, config).orphan_games is False


def test_an_unknown_configuration_is_assumed_permissive() -> None:
    """Without the configuration of the server, everything is offered."""
    sections = home_sections(AccessLevel.BASE, True, None)

    assert sections.new_game_button is True
    assert sections.orphan_games is True
    assert can_create_account(None) is True


def test_the_account_creation_button_follows_the_configuration() -> None:
    """The account creation button follows the configuration of the server."""
    assert can_create_account(ServerConfig(user_registration_enabled=False)) is False
    assert can_create_account(ServerConfig(user_registration_enabled=True)) is True


# ---------------------------------------------------------------------- #
# Groups
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("level", "managed", "expected"),
    [
        (AccessLevel.BASE, (), False),
        (AccessLevel.PLAYER, ("group-1",), False),
        (AccessLevel.GROUP_ADMIN, (), False),
        (AccessLevel.GROUP_ADMIN, ("group-2",), False),
        (AccessLevel.GROUP_ADMIN, ("group-1",), True),
        (AccessLevel.ADMIN, (), True),
    ],
)
def test_who_may_administer_a_group(
    level: AccessLevel, managed: tuple[str, ...], expected: bool
) -> None:
    """A group administrator only administers the groups assigned to them.

    Args:
        level (AccessLevel): The access level of the frontend.
        managed (tuple[str, ...]): The groups assigned to the account.
        expected (bool): Whether the group may be administered.
    """
    assert can_administer_group(level, "group-1", managed) is expected


def test_clicking_an_open_group_lists_its_games() -> None:
    """An unprotected group opens its games directly."""
    behaviour = group_click_behaviour(group(), AccessLevel.BASE)

    assert behaviour is GroupClickBehaviour.OPEN_GAMES


def test_clicking_a_protected_group_asks_for_its_password() -> None:
    """A protected group asks for its password first."""
    behaviour = group_click_behaviour(group(protected=True), AccessLevel.BASE)

    assert behaviour is GroupClickBehaviour.ASK_PASSWORD


def test_a_protected_group_is_opened_once_its_password_was_accepted() -> None:
    """A group whose password was accepted opens its games directly."""
    behaviour = group_click_behaviour(
        group(protected=True), AccessLevel.BASE, authorized=True
    )

    assert behaviour is GroupClickBehaviour.OPEN_GAMES


def test_clicking_an_administered_group_offers_a_choice() -> None:
    """An administered group offers to manage it or to join it."""
    assert (
        group_click_behaviour(
            group(protected=True), AccessLevel.GROUP_ADMIN, ("group-1",)
        )
        is GroupClickBehaviour.CHOOSE
    )
    assert (
        group_click_behaviour(group(protected=True), AccessLevel.ADMIN)
        is GroupClickBehaviour.CHOOSE
    )


def test_a_banned_user_does_not_see_the_group() -> None:
    """A group hides itself from the users banned from it."""
    groups = [group("group-1"), group("group-2")]
    bans = {"group-1": ("bob",)}

    assert visible_groups(groups, "bob", bans) == [group("group-2")]
    assert visible_groups(groups, "alice", bans) == groups
    assert visible_groups(groups, None, bans) == groups


def test_the_administered_groups_are_filtered() -> None:
    """Only the groups assigned to the account are kept."""
    groups = [group("group-1"), group("group-2"), group("group-3")]

    assert administered_groups(groups, ("group-2", "group-9")) == [group("group-2")]


# ---------------------------------------------------------------------- #
# Games
# ---------------------------------------------------------------------- #
def test_the_finished_games_are_filtered_out() -> None:
    """Only the unfinished games are kept."""
    games = [game("game-1"), game("game-2", state=GameState.FINISHED)]

    assert unfinished(games) == [game("game-1")]


def test_the_created_games_are_the_unfinished_remembered_ones() -> None:
    """A remembered game is only shown while the server still publishes it."""
    games = [
        game("game-1"),
        game("game-2", state=GameState.FINISHED),
        game("game-3"),
    ]

    assert created_games(games, ("game-1", "game-2", "deleted")) == [game("game-1")]


def test_the_participations_are_the_unfinished_joined_games() -> None:
    """Each joined game is returned with the role held in it."""
    games = [
        game("game-1"),
        game("game-2", state=GameState.FINISHED),
        game("game-3"),
    ]
    participations = {
        "game-1": ParticipationRole.PLAYER,
        "game-2": ParticipationRole.PLAYER,
        "game-3": ParticipationRole.OBSERVER,
    }

    assert participating_games(games, participations) == [
        (game("game-1"), ParticipationRole.PLAYER),
        (game("game-3"), ParticipationRole.OBSERVER),
    ]


def test_the_orphan_games_are_the_ones_of_no_group() -> None:
    """A game found in no group listing is an orphan game."""
    games = [game("game-1"), game("game-2"), game("game-3")]

    assert orphan_games(games, ("game-2",)) == [game("game-1"), game("game-3")]


def test_a_waiting_game_offers_to_play_and_to_spectate() -> None:
    """A game waiting for players offers both roles."""
    actions = game_actions(game(), AccessLevel.PLAYER)

    assert actions == (GameActionKind.PLAY, GameActionKind.SPECTATE)


def test_a_running_game_only_offers_to_spectate() -> None:
    """A started game no longer accepts players."""
    actions = game_actions(game(state=GameState.IN_PROGRESS), AccessLevel.PLAYER)

    assert actions == (GameActionKind.SPECTATE,)


def test_a_finished_game_still_offers_to_spectate() -> None:
    """A game that is over may still be watched."""
    actions = game_actions(game(state=GameState.FINISHED), AccessLevel.PLAYER)

    assert actions == (GameActionKind.SPECTATE,)


def test_a_full_game_offers_nothing_to_a_visitor() -> None:
    """A game full of players and spectators offers no way in."""
    actions = game_actions(
        game(players=4, max_players=4, observers=10, max_observers=10),
        AccessLevel.PLAYER,
    )

    assert actions == ()


def test_a_basic_connection_follows_the_configuration_of_the_server() -> None:
    """The server may forbid an unauthenticated client to join a game."""
    config = ServerConfig(
        unauthenticated_player_join_allowed=False,
        unauthenticated_observer_join_allowed=True,
    )

    assert game_actions(game(), AccessLevel.BASE, config) == (
        GameActionKind.SPECTATE,
    )

    config = ServerConfig(
        unauthenticated_player_join_allowed=True,
        unauthenticated_observer_join_allowed=False,
    )
    assert game_actions(game(), AccessLevel.BASE, config) == (GameActionKind.PLAY,)


def test_an_authenticated_player_ignores_the_unauthenticated_rules() -> None:
    """The rules of the basic level do not apply to an authenticated user."""
    config = ServerConfig(
        unauthenticated_player_join_allowed=False,
        unauthenticated_observer_join_allowed=False,
    )

    assert game_actions(game(), AccessLevel.PLAYER, config) == (
        GameActionKind.PLAY,
        GameActionKind.SPECTATE,
    )


def test_a_joined_game_offers_to_leave_it() -> None:
    """A game already joined offers to leave it instead of joining it."""
    actions = game_actions(
        game(), AccessLevel.PLAYER, participation=ParticipationRole.PLAYER
    )

    assert actions == (GameActionKind.LEAVE,)


@pytest.mark.parametrize(
    ("level", "is_creator", "administers", "expected"),
    [
        (AccessLevel.BASE, False, False, False),
        (AccessLevel.BASE, True, False, True),
        (AccessLevel.PLAYER, False, False, False),
        (AccessLevel.GROUP_ADMIN, False, True, True),
        (AccessLevel.GROUP_ADMIN, False, False, False),
        (AccessLevel.ADMIN, False, False, True),
    ],
)
def test_who_may_manage_a_game(
    level: AccessLevel, is_creator: bool, administers: bool, expected: bool
) -> None:
    """Only the creator, a group administrator or an administrator manages.

    Args:
        level (AccessLevel): The access level of the frontend.
        is_creator (bool): Whether the user created the game.
        administers (bool): Whether the user administers the group.
        expected (bool): Whether the `Manage` action is offered.
    """
    actions = game_actions(
        game(),
        level,
        is_creator=is_creator,
        administers_group=administers,
    )

    assert (GameActionKind.MANAGE in actions) is expected
