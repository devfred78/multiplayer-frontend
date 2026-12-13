"""Tests of the decisions taken by the user interface."""

import pytest

from multiplayer_frontend.constants import (
    AccessLevel,
    FinishedGameDeletionAuthority,
    GameAction,
    GameState,
    MainAreaMode,
    OptionTarget,
    ParticipationRole,
    PendingGameDeletionAuthority,
    UserRole,
)
from multiplayer_frontend.models import (
    GameSummary,
    GroupSummary,
    PlayerOption,
    PlayerRecord,
    ServerConfig,
)
from multiplayer_frontend.viewmodel import (
    GameActionKind,
    GroupClickBehaviour,
    access_level_label_key,
    can_administer_group,
    can_create_account,
    can_delete_finished_game,
    can_delete_pending_game,
    displayed_player_options,
    format_capacity,
    game_action_enabled,
    game_actions,
    game_control_enabled,
    game_state_label_key,
    group_click_behaviour,
    home_sections,
    menu_entries,
    orphan_games,
    participation_marker_key,
    participation_role_label_key,
    role_label_key,
    show_finished_games_switch,
    show_server_info_area,
    visible_games,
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
        (AccessLevel.OPEN, False),
        (AccessLevel.BASE, False),
        (AccessLevel.PLAYER, True),
        (AccessLevel.GROUP_ADMIN, True),
        (AccessLevel.ADMIN, True),
    ],
)
def test_the_finished_games_switch_is_for_connected_authenticated_users(
    level: AccessLevel, expected: bool
) -> None:
    """Only authenticated users connected to a server get the switch."""
    assert show_finished_games_switch(False, level) is False
    assert show_finished_games_switch(True, level) is expected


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
                MainAreaMode.PLAYER_TEMPLATES,
                MainAreaMode.SERVER_SETTINGS,
            ),
        ),
    ],
)
def test_the_menu_offers_the_settings_to_an_administrator_only(
    level: AccessLevel, expected: tuple[MainAreaMode, ...]
) -> None:
    """Only a server administrator may manage the users, templates and settings.

    Args:
        level (AccessLevel): The access level of the frontend.
        expected (tuple[MainAreaMode, ...]): The expected menu entries.
    """
    assert menu_entries(level) == expected


def test_the_templates_are_not_offered_by_a_server_without_them() -> None:
    """A server of revision 2.0 does not offer the player creation templates."""
    assert MainAreaMode.PLAYER_TEMPLATES not in menu_entries(
        AccessLevel.ADMIN, player_templates=False
    )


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


def test_the_sections_of_a_group_administrator() -> None:
    """A group administrator sees the groups of the server, without creating any."""
    sections = home_sections(AccessLevel.GROUP_ADMIN, True, ServerConfig())

    assert sections.groups is True
    assert sections.new_group_button is False


def test_the_sections_of_a_server_administrator() -> None:
    """A server administrator may create a group and administers them all."""
    sections = home_sections(AccessLevel.ADMIN, True, ServerConfig())

    assert sections.new_group_button is True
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


# ---------------------------------------------------------------------- #
# Games
# ---------------------------------------------------------------------- #
def test_the_orphan_games_are_the_ones_of_no_group() -> None:
    """A game found in no group listing is an orphan game."""
    games = [game("game-1"), game("game-2"), game("game-3")]

    assert orphan_games(games, ("game-2",)) == [game("game-1"), game("game-3")]


def test_finished_games_are_hidden_unless_the_user_asks_for_them() -> None:
    """Finished games are filtered out while the switch is off."""
    pending = game("game-1")
    finished = game("game-2", state=GameState.FINISHED)
    games = [pending, finished, game("game-3")]

    assert visible_games(games, False) == [pending, games[2]]
    assert visible_games(games, True) is games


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


def test_a_finished_game_can_no_longer_be_managed() -> None:
    """The management button of a finished game is greyed out."""
    assert game_action_enabled(game(), GameActionKind.MANAGE)
    assert game_action_enabled(game(state=GameState.IN_PROGRESS), GameActionKind.MANAGE)
    assert not game_action_enabled(
        game(state=GameState.FINISHED), GameActionKind.MANAGE
    )
    assert game_action_enabled(game(state=GameState.FINISHED), GameActionKind.LEAVE)


@pytest.mark.parametrize(
    ("allowed", "authority", "level", "is_creator", "administers", "expected"),
    [
        (False, 2, AccessLevel.ADMIN, True, True, False),
        (True, 0, AccessLevel.ADMIN, False, False, True),
        (True, 0, AccessLevel.GROUP_ADMIN, False, True, False),
        (True, 0, AccessLevel.BASE, True, False, False),
        (True, 1, AccessLevel.GROUP_ADMIN, False, True, True),
        (True, 1, AccessLevel.GROUP_ADMIN, False, False, False),
        (True, 1, AccessLevel.BASE, True, False, False),
        (True, 2, AccessLevel.BASE, True, False, True),
        (True, 2, AccessLevel.PLAYER, False, False, False),
        (True, 2, AccessLevel.BASE, False, False, False),
    ],
)
def test_who_may_delete_a_finished_game(
    allowed: bool,
    authority: int,
    level: AccessLevel,
    is_creator: bool,
    administers: bool,
    expected: bool,
) -> None:
    """The server setting decides which actors may delete a finished game.

    Args:
        allowed (bool): Whether deletion is enabled on the server.
        authority (int): The authority chosen on the server.
        level (AccessLevel): The access level of the frontend.
        is_creator (bool): Whether the user created the game.
        administers (bool): Whether the user administers the group.
        expected (bool): Whether the user may delete the game.
    """
    config = ServerConfig(
        finished_game_deletion_allowed=allowed,
        finished_game_deletion_authority=authority,
    )

    assert (
        can_delete_finished_game(
            level,
            config,
            is_creator=is_creator,
            administers_group=administers,
        )
        is expected
    )


def test_deletion_is_refused_without_a_configuration() -> None:
    """A server whose configuration is unknown never offers deletion."""
    assert (
        can_delete_finished_game(
            AccessLevel.ADMIN, None, is_creator=True, administers_group=True
        )
        is False
    )


def test_only_a_finished_game_offers_deletion() -> None:
    """The delete button is only offered on a finished game."""
    config = ServerConfig(
        finished_game_deletion_allowed=True,
        finished_game_deletion_authority=FinishedGameDeletionAuthority.CREATOR,
    )

    for state in (
        GameState.PENDING,
        GameState.IN_PROGRESS,
        GameState.PAUSING,
    ):
        assert GameActionKind.DELETE not in game_actions(
            game(state=state), AccessLevel.ADMIN, config, is_creator=True
        )

    actions = game_actions(
        game(state=GameState.FINISHED),
        AccessLevel.ADMIN,
        config,
        is_creator=True,
    )
    assert GameActionKind.DELETE in actions
    assert GameActionKind.MANAGE in actions
    assert game_action_enabled(game(state=GameState.FINISHED), GameActionKind.DELETE)


@pytest.mark.parametrize(
    ("allowed", "authority", "level", "is_creator", "administers", "expected"),
    [
        (False, 2, AccessLevel.ADMIN, True, True, False),
        (True, 0, AccessLevel.ADMIN, False, False, True),
        (True, 0, AccessLevel.GROUP_ADMIN, False, True, False),
        (True, 0, AccessLevel.BASE, True, False, False),
        (True, 1, AccessLevel.GROUP_ADMIN, False, True, True),
        (True, 1, AccessLevel.GROUP_ADMIN, False, False, False),
        (True, 1, AccessLevel.BASE, True, False, False),
        (True, 2, AccessLevel.BASE, True, False, True),
        (True, 2, AccessLevel.PLAYER, False, False, False),
        (True, 2, AccessLevel.BASE, False, False, False),
    ],
)
def test_who_may_delete_a_pending_game(
    allowed: bool,
    authority: int,
    level: AccessLevel,
    is_creator: bool,
    administers: bool,
    expected: bool,
) -> None:
    """The pending-game setting decides which actors may delete the game."""
    config = ServerConfig(
        pending_game_deletion_allowed=allowed,
        pending_game_deletion_authority=authority,
    )

    assert (
        can_delete_pending_game(
            level,
            config,
            is_creator=is_creator,
            administers_group=administers,
        )
        is expected
    )


def test_pending_deletion_is_refused_without_a_configuration() -> None:
    """A server whose configuration is unknown never offers pending deletion."""
    assert (
        can_delete_pending_game(
            AccessLevel.ADMIN, None, is_creator=True, administers_group=True
        )
        is False
    )


def test_only_a_pending_game_offers_pending_deletion() -> None:
    """The pending setting adds deletion on a game which has not started."""
    config = ServerConfig(
        pending_game_deletion_allowed=True,
        pending_game_deletion_authority=PendingGameDeletionAuthority.CREATOR,
    )

    for state in (
        GameState.IN_PROGRESS,
        GameState.PAUSING,
        GameState.FINISHED,
    ):
        assert GameActionKind.DELETE not in game_actions(
            game(state=state), AccessLevel.ADMIN, config, is_creator=True
        )

    actions = game_actions(
        game(state=GameState.PENDING),
        AccessLevel.ADMIN,
        config,
        is_creator=True,
    )
    assert GameActionKind.DELETE in actions
    assert GameActionKind.PLAY in actions
    assert game_action_enabled(game(state=GameState.PENDING), GameActionKind.DELETE)


@pytest.mark.parametrize(
    ("state", "enabled"),
    [
        (GameState.PENDING, {GameAction.START, GameAction.STOP}),
        (GameState.IN_PROGRESS, {GameAction.PAUSE, GameAction.STOP}),
        (GameState.PAUSING, {GameAction.RESUME, GameAction.STOP}),
        (GameState.FINISHED, set()),
    ],
)
def test_the_game_controls_follow_the_state_of_the_game(
    state: GameState, enabled: set[GameAction]
) -> None:
    """Only the commands that apply to the state of a game are enabled."""
    assert {
        action for action in GameAction if game_control_enabled(state, action)
    } == enabled


def test_a_game_without_enough_players_cannot_be_started() -> None:
    """The `Start` command is disabled until the minimum number of players."""
    assert {
        action
        for action in GameAction
        if game_control_enabled(GameState.PENDING, action, enough_players=False)
    } == {GameAction.STOP}
    assert game_control_enabled(
        GameState.PENDING, GameAction.START, enough_players=True
    )


def test_the_player_name_option_is_left_out_of_the_displayed_values() -> None:
    """The first two options not holding the name of the player are shown."""
    colour = PlayerOption(option_id="option-1", name="Colour", value="black")
    nickname = PlayerOption(
        option_id="option-2",
        name="Nickname",
        value="Ace",
        target=OptionTarget.ATTRIBUTE,
        attribute="name",
    )
    secret = PlayerOption(
        option_id="option-3", name="Secret", value="hidden", hide=True
    )
    character_class = PlayerOption(
        option_id="option-4", name="Class", value="mage"
    )
    guild = PlayerOption(option_id="option-5", name="Guild", value="Owls")
    player = PlayerRecord(
        player_id="player-1",
        name="Ace",
        options=(colour, nickname, secret, character_class, guild),
    )

    assert displayed_player_options(player) == (colour, character_class)
