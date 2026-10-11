"""Decisions taken by the user interface, expressed as pure functions.

The organisation of the interface depends on the access level of the client,
on the role of the authenticated user, on the configuration of the server and
on the state of each game. Those rules are gathered here, away from any
graphical toolkit, so that they can be read and tested on their own.

None of the functions of this module performs any input or output.
"""

from dataclasses import dataclass
from enum import StrEnum

from .constants import (
    AccessLevel,
    GameState,
    MainAreaMode,
    ParticipationRole,
    UserRole,
)
from .models import GameSummary, GroupSummary, ServerConfig

# Symbol displayed instead of a maximum number when it is unlimited.
UNLIMITED_SYMBOL = "∞"

# Roles a server administrator may give to the accounts it creates. The group
# administrator role is not offered: it follows from the administration of a
# group, assigned when the group is created.
CREATABLE_ROLES = (UserRole.PLAYER, UserRole.SERVER_ADMIN)


class GameActionKind(StrEnum):
    """Action offered to the user on the area opened below a game."""

    PLAY = "play"
    SPECTATE = "spectate"
    MANAGE = "manage"
    LEAVE = "leave"


class GroupClickBehaviour(StrEnum):
    """Behaviour of a click on a group square."""

    ASK_PASSWORD = "ask_password"
    OPEN_GAMES = "open_games"
    CHOOSE = "choose"


@dataclass(frozen=True)
class HomeSections:
    """Sections displayed by the main area in "Home" mode.

    Attributes:
        connection_form (bool): Whether the server connection form is shown.
        title (bool): Whether the name of the server is shown as a title.
        new_game_button (bool): Whether the `New game` button is shown.
        new_group_button (bool): Whether the `New group` button is shown.
        groups (bool): Whether the groups of the server are shown.
        administered_groups (bool): Whether the groups administered by the
            user are shown separately.
        created_games (bool): Whether the unfinished games created by the user
            are shown.
        participating_games (bool): Whether the unfinished games the user
            takes part in are shown.
        orphan_games (bool): Whether the games without a group are shown.
    """

    connection_form: bool = False
    title: bool = False
    new_game_button: bool = False
    new_group_button: bool = False
    groups: bool = False
    administered_groups: bool = False
    created_games: bool = False
    participating_games: bool = False
    orphan_games: bool = False


def access_level_label_key(level: AccessLevel) -> str:
    """Returns the translation key naming an access level.

    Args:
        level (AccessLevel): The access level to name.

    Returns:
        str: The translation key of the name of the level.
    """
    return f"access_level.{level.name.lower()}"


def role_label_key(role: UserRole) -> str:
    """Returns the translation key naming a user role.

    Args:
        role (UserRole): The role to name.

    Returns:
        str: The translation key of the name of the role.
    """
    return f"role.{role.value.lower()}"


def game_state_label_key(state: GameState) -> str:
    """Returns the translation key naming a game state.

    Args:
        state (GameState): The state to name.

    Returns:
        str: The translation key of the name of the state.
    """
    return f"game.state_{state.value.lower()}"


def participation_marker_key(role: ParticipationRole) -> str:
    """Returns the translation key of the marker of a participation.

    A game the user takes part in is marked with a "P" when the user is a
    player and with an "O" when the user is a spectator.

    Args:
        role (ParticipationRole): The role held in the game.

    Returns:
        str: The translation key of the marker.
    """
    if role is ParticipationRole.OBSERVER:
        return "game.marker_spectator"
    return "game.marker_player"


def participation_role_label_key(role: ParticipationRole | str) -> str:
    """Returns the translation key naming a participation role in a game.

    Args:
        role (ParticipationRole | str): The role held in the game.

    Returns:
        str: The translation key of the name of the role.
    """
    role_name = role.value if isinstance(role, ParticipationRole) else str(role)
    if role_name.upper() in (
        ParticipationRole.OBSERVER.value,
        "OBSERVER",
        "SPECTATOR",
    ):
        return "game.role_observer"
    return "game.role_player"


def format_capacity(count: int, maximum: int | None) -> str:
    """Formats a number of participants out of its maximum.

    Args:
        count (int): The current number of participants.
        maximum (int | None): The maximum number of participants, or `None`
            when unlimited.

    Returns:
        str: The formatted value, for example `"3/5"` or `"3/∞"`.
    """
    return f"{count}/{maximum if maximum is not None else UNLIMITED_SYMBOL}"


def menu_entries(level: AccessLevel) -> tuple[MainAreaMode, ...]:
    """Returns the modes offered by the menu area.

    Args:
        level (AccessLevel): The current access level of the frontend.

    Returns:
        tuple[MainAreaMode, ...]: The modes the user may select.
    """
    if level >= AccessLevel.ADMIN:
        return (
            MainAreaMode.HOME,
            MainAreaMode.USER_MANAGEMENT,
            MainAreaMode.SERVER_SETTINGS,
        )
    return (MainAreaMode.HOME,)


def show_server_info_area(is_connected: bool) -> bool:
    """Whether the server information area is displayed.

    Args:
        is_connected (bool): Whether the frontend is connected to a server.

    Returns:
        bool: `True` when the area must be displayed.
    """
    return is_connected


def home_sections(
    level: AccessLevel,
    is_connected: bool,
    config: ServerConfig | None = None,
) -> HomeSections:
    """Returns the sections displayed by the main area in "Home" mode.

    Args:
        level (AccessLevel): The current access level of the frontend.
        is_connected (bool): Whether the frontend is connected to a server.
        config (ServerConfig | None): The configuration of the server, when
            known. It decides whether orphan games and game creation are
            offered. When `None`, both are assumed to be allowed. Defaults to
            `None`.

    Returns:
        HomeSections: The sections to display.
    """
    if not is_connected:
        return HomeSections(connection_form=True)

    settings = config if config is not None else ServerConfig()
    authenticated = level >= AccessLevel.PLAYER
    can_create = authenticated or settings.unauthenticated_game_creation_allowed
    return HomeSections(
        title=True,
        new_game_button=can_create,
        new_group_button=level >= AccessLevel.ADMIN,
        groups=True,
        administered_groups=level == AccessLevel.GROUP_ADMIN,
        created_games=authenticated,
        participating_games=authenticated,
        orphan_games=settings.orphan_games_allowed,
    )


def can_create_account(config: ServerConfig | None) -> bool:
    """Whether the account creation button is offered.

    Args:
        config (ServerConfig | None): The configuration of the server, when
            known. When `None`, account creation is assumed to be allowed.

    Returns:
        bool: `True` when the button must be displayed.
    """
    return True if config is None else config.user_registration_enabled


def can_administer_group(
    level: AccessLevel, group_id: str, managed_groups: tuple[str, ...] = ()
) -> bool:
    """Whether the frontend may administer a given group.

    A server administrator administers every group. A group administrator
    only administers the groups assigned to their account.

    Args:
        level (AccessLevel): The current access level of the frontend.
        group_id (str): The identifier of the group.
        managed_groups (tuple[str, ...]): The identifiers of the groups
            assigned to the authenticated user. Defaults to `()`.

    Returns:
        bool: `True` when the group may be administered.
    """
    if level >= AccessLevel.ADMIN:
        return True
    if level >= AccessLevel.GROUP_ADMIN:
        return group_id in managed_groups
    return False


def group_click_behaviour(
    group: GroupSummary,
    level: AccessLevel,
    managed_groups: tuple[str, ...] = (),
    *,
    authorized: bool = False,
) -> GroupClickBehaviour:
    """Returns what a click on a group square must trigger.

    Args:
        group (GroupSummary): The clicked group.
        level (AccessLevel): The current access level of the frontend.
        managed_groups (tuple[str, ...]): The identifiers of the groups
            assigned to the authenticated user. Defaults to `()`.
        authorized (bool): Whether the password of the group has already been
            accepted during this session. Defaults to `False`.

    Returns:
        GroupClickBehaviour: `CHOOSE` when the user administers the group and
        must choose between managing and joining it, `ASK_PASSWORD` when the
        password of the group is still required, and `OPEN_GAMES` otherwise.
    """
    if can_administer_group(level, group.group_id, managed_groups):
        return GroupClickBehaviour.CHOOSE
    if group.requires_password and not authorized:
        return GroupClickBehaviour.ASK_PASSWORD
    return GroupClickBehaviour.OPEN_GAMES


def game_actions(
    game: GameSummary,
    level: AccessLevel,
    config: ServerConfig | None = None,
    *,
    is_creator: bool = False,
    administers_group: bool = False,
    participation: ParticipationRole | None = None,
) -> tuple[GameActionKind, ...]:
    """Returns the actions offered on the area opened below a game.

    Args:
        game (GameSummary): The clicked game.
        level (AccessLevel): The current access level of the frontend.
        config (ServerConfig | None): The configuration of the server, when
            known. It decides whether an unauthenticated client may join a
            game. When `None`, both roles are assumed to be allowed. Defaults
            to `None`.
        is_creator (bool): Whether the user created the game. Defaults to
            `False`.
        administers_group (bool): Whether the user administers the group of
            the game. Defaults to `False`.
        participation (ParticipationRole | None): The role already held by the
            user in the game, when any. Defaults to `None`.

    Returns:
        tuple[GameActionKind, ...]: The available actions, in display order.
    """
    settings = config if config is not None else ServerConfig()
    authenticated = level >= AccessLevel.PLAYER
    actions: list[GameActionKind] = []

    if participation is None:
        may_play = authenticated or settings.unauthenticated_player_join_allowed
        if may_play and game.state is GameState.PENDING and game.has_player_room:
            actions.append(GameActionKind.PLAY)
        may_spectate = (
            authenticated or settings.unauthenticated_observer_join_allowed
        )
        if may_spectate and game.has_observer_room:
            actions.append(GameActionKind.SPECTATE)
    else:
        actions.append(GameActionKind.LEAVE)

    if is_creator or administers_group or level >= AccessLevel.ADMIN:
        actions.append(GameActionKind.MANAGE)
    return tuple(actions)


def unfinished(games: list[GameSummary]) -> list[GameSummary]:
    """Filters out the games that are over.

    Args:
        games (list[GameSummary]): The games to filter.

    Returns:
        list[GameSummary]: The games that are not over.
    """
    return [game for game in games if not game.is_finished]


def created_games(
    games: list[GameSummary], created_ids: tuple[str, ...] | set[str]
) -> list[GameSummary]:
    """Returns the unfinished games created by the user.

    The protocol does not report the creator of a game, so the identifiers of
    the created games are the ones remembered by the frontend. Intersecting
    them with the games currently published by the server keeps the displayed
    states authoritative and drops the games that no longer exist.

    Args:
        games (list[GameSummary]): The games published by the server.
        created_ids (tuple[str, ...] | set[str]): The identifiers of the games
            created by the user.

    Returns:
        list[GameSummary]: The matching unfinished games.
    """
    identifiers = set(created_ids)
    return [game for game in unfinished(games) if game.game_id in identifiers]


def participating_games(
    games: list[GameSummary], participations: dict[str, ParticipationRole]
) -> list[tuple[GameSummary, ParticipationRole]]:
    """Returns the unfinished games the user takes part in.

    Args:
        games (list[GameSummary]): The games published by the server.
        participations (dict[str, ParticipationRole]): The role held in each
            joined game, indexed by game identifier.

    Returns:
        list[tuple[GameSummary, ParticipationRole]]: The matching unfinished
        games, each with the role held by the user.
    """
    return [
        (game, participations[game.game_id])
        for game in unfinished(games)
        if game.game_id in participations
    ]


def orphan_games(
    games: list[GameSummary], grouped_ids: tuple[str, ...] | set[str]
) -> list[GameSummary]:
    """Returns the games that belong to no group.

    A `GAME_LIST` request without a group returns every game of the server,
    and no field of the answer tells which group owns a game. The orphan games
    are therefore the games that do not appear in any group listing the
    frontend was able to read.

    Args:
        games (list[GameSummary]): Every game published by the server.
        grouped_ids (tuple[str, ...] | set[str]): The identifiers of the games
            found in the groups.

    Returns:
        list[GameSummary]: The games that belong to no known group.
    """
    identifiers = set(grouped_ids)
    return [game for game in games if game.game_id not in identifiers]


def visible_groups(
    groups: list[GroupSummary], username: str | None, bans: dict[str, tuple[str, ...]]
) -> list[GroupSummary]:
    """Filters out the groups the authenticated user is banned from.

    The multiplayer protocol offers no group ban request, so the bans are
    stored by the frontend and applied here.

    Args:
        groups (list[GroupSummary]): The groups published by the server.
        username (str | None): The name of the authenticated user, or `None`
            when no user is authenticated.
        bans (dict[str, tuple[str, ...]]): The names of the banned users,
            indexed by group identifier.

    Returns:
        list[GroupSummary]: The groups the user may see.
    """
    if username is None:
        return list(groups)
    return [
        group
        for group in groups
        if username not in bans.get(group.group_id, ())
    ]


def administered_groups(
    groups: list[GroupSummary], managed_groups: tuple[str, ...]
) -> list[GroupSummary]:
    """Returns the groups assigned to the authenticated user.

    Args:
        groups (list[GroupSummary]): The groups published by the server.
        managed_groups (tuple[str, ...]): The identifiers of the groups
            assigned to the authenticated user.

    Returns:
        list[GroupSummary]: The matching groups.
    """
    identifiers = set(managed_groups)
    return [group for group in groups if group.group_id in identifiers]
