"""Decisions taken by the user interface, expressed as pure functions.

The organisation of the interface depends on the access level of the client,
on the role of the authenticated user, on the configuration of the server and
on the state of each game. Those rules are gathered here, away from any
graphical toolkit, so that they can be read and tested on their own.

None of the functions of this module performs any input or output.
"""

import math
from dataclasses import dataclass, field
from enum import StrEnum

from .constants import (
    GAME_ATTRIBUTE_KINDS,
    NAME_OPTION_KINDS,
    PLAYER_NAME_ATTRIBUTE,
    AccessLevel,
    FinishedGameDeletionAuthority,
    GameAction,
    GameAttribute,
    GameState,
    MainAreaMode,
    OptionKind,
    OptionTarget,
    ParticipationRole,
    PendingGameDeletionAuthority,
    TemplateKind,
    UserRole,
)
from .models import (
    GameSummary,
    GroupSummary,
    OptionDefinition,
    OptionValue,
    PlayerOption,
    PlayerRecord,
    ServerConfig,
)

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
    DELETE = "delete"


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
        orphan_games (bool): Whether the games without a group are shown.
    """

    connection_form: bool = False
    title: bool = False
    new_game_button: bool = False
    new_group_button: bool = False
    groups: bool = False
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


def displayed_player_options(player: PlayerRecord) -> tuple[PlayerOption, ...]:
    """Returns the option values displayed next to a player.

    The name of the player is already displayed, so an option storing it in
    the player is left out, as well as the hidden options. The two first
    remaining options are returned.

    Args:
        player (PlayerRecord): The player to describe.

    Returns:
        tuple[PlayerOption, ...]: The values of the options to display, in
        their order of definition.
    """
    return tuple(
        option
        for option in player.options
        if not option.hide
        and not (
            option.target is OptionTarget.ATTRIBUTE
            and option.attribute == PLAYER_NAME_ATTRIBUTE
        )
    )[:2]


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


def menu_entries(
    level: AccessLevel,
    *,
    player_templates: bool = True,
    game_templates: bool = False,
) -> tuple[MainAreaMode, ...]:
    """Returns the modes offered by the menu area.

    Args:
        level (AccessLevel): The current access level of the frontend.
        player_templates (bool): Whether the server offers the player
            creation templates. Defaults to `True`.
        game_templates (bool): Whether the server offers the game creation
            templates. Defaults to `False`.

    Returns:
        tuple[MainAreaMode, ...]: The modes the user may select.
    """
    if level >= AccessLevel.ADMIN:
        templates = (
            *((MainAreaMode.PLAYER_TEMPLATES,) if player_templates else ()),
            *((MainAreaMode.GAME_TEMPLATES,) if game_templates else ()),
        )
        return (
            MainAreaMode.HOME,
            MainAreaMode.USER_MANAGEMENT,
            *templates,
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


def show_finished_games_switch(is_connected: bool, level: AccessLevel) -> bool:
    """Whether the switch showing the finished games is displayed.

    The switch is offered to every authenticated user, but never to a guest
    connected at the `BASE` level or to a disconnected frontend.

    Args:
        is_connected (bool): Whether the frontend is connected to a server.
        level (AccessLevel): The current access level of the frontend.

    Returns:
        bool: `True` when the switch must be displayed.
    """
    return is_connected and level >= AccessLevel.PLAYER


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


def can_delete_finished_game(
    level: AccessLevel,
    config: ServerConfig | None = None,
    *,
    is_creator: bool = False,
    administers_group: bool = False,
) -> bool:
    """Whether the user may delete a finished game.

    A server administrator always may, as soon as the server allows the
    deletion of finished games. Depending on the authority chosen on the
    server, administrators of the group holding the game and its creator may
    also do it.

    Args:
        level (AccessLevel): The current access level of the frontend.
        config (ServerConfig | None): The configuration of the server, when
            known. Defaults to `None`.
        is_creator (bool): Whether the user created the game. Defaults to
            `False`.
        administers_group (bool): Whether the user administers the group of
            the game. Defaults to `False`.

    Returns:
        bool: `True` when the user may delete a finished game.
    """
    if config is None or not config.finished_game_deletion_allowed:
        return False
    if level >= AccessLevel.ADMIN:
        return True
    authority = FinishedGameDeletionAuthority.from_value(
        config.finished_game_deletion_authority
    )
    if (
        authority >= FinishedGameDeletionAuthority.GROUP_ADMIN
        and level >= AccessLevel.GROUP_ADMIN
        and administers_group
    ):
        return True
    return (
        authority >= FinishedGameDeletionAuthority.CREATOR
        and level >= AccessLevel.BASE
        and is_creator
    )


def can_delete_pending_game(
    level: AccessLevel,
    config: ServerConfig | None = None,
    *,
    is_creator: bool = False,
    administers_group: bool = False,
) -> bool:
    """Whether the user may delete a pending game.

    A server administrator always may, as soon as the server allows the
    deletion of pending games. Depending on the authority chosen on the
    server, administrators of the group holding the game and its creator may
    also do it.

    Args:
        level (AccessLevel): The current access level of the frontend.
        config (ServerConfig | None): The configuration of the server, when
            known. Defaults to `None`.
        is_creator (bool): Whether the user created the game. Defaults to
            `False`.
        administers_group (bool): Whether the user administers the group of
            the game. Defaults to `False`.

    Returns:
        bool: `True` when the user may delete a pending game.
    """
    if config is None or not config.pending_game_deletion_allowed:
        return False
    if level >= AccessLevel.ADMIN:
        return True
    authority = PendingGameDeletionAuthority.from_value(
        config.pending_game_deletion_authority
    )
    if (
        authority >= PendingGameDeletionAuthority.GROUP_ADMIN
        and level >= AccessLevel.GROUP_ADMIN
        and administers_group
    ):
        return True
    return (
        authority >= PendingGameDeletionAuthority.CREATOR
        and level >= AccessLevel.BASE
        and is_creator
    )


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
        # The server reserves the player creation form to an authenticated
        # user, whatever its configuration.
        may_play = authenticated or (
            settings.unauthenticated_player_join_allowed
            and not game.has_player_factory
        )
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
    if (
        game.state is GameState.FINISHED
        and can_delete_finished_game(
            level,
            config,
            is_creator=is_creator,
            administers_group=administers_group,
        )
    ) or (
        game.state is GameState.PENDING
        and can_delete_pending_game(
            level,
            config,
            is_creator=is_creator,
            administers_group=administers_group,
        )
    ):
        actions.append(GameActionKind.DELETE)
    return tuple(actions)


def game_action_enabled(game: GameSummary, action: GameActionKind) -> bool:
    """Tells whether an action offered below a game may be clicked.

    A finished game can no longer be managed, so its `MANAGE` button is
    displayed greyed out.

    Args:
        game (GameSummary): The game the action applies to.
        action (GameActionKind): The offered action.

    Returns:
        bool: `False` when the button of the action must be disabled.
    """
    return not (action is GameActionKind.MANAGE and game.state is GameState.FINISHED)


def game_control_enabled(
    state: GameState, action: GameAction, *, enough_players: bool = True
) -> bool:
    """Tells whether a command of the management window of a game applies.

    A pending game can only be started or stopped, and it can only be started
    once it gathers the minimum number of players it requires. A game in
    progress can no longer be started nor resumed, a paused game can no
    longer be started nor paused, and a finished game accepts no command.

    Args:
        state (GameState): The current state of the game.
        action (GameAction): The command of the management window.
        enough_players (bool): Whether the game gathers the minimum number of
            players required to start it. Defaults to `True`.

    Returns:
        bool: `False` when the button of the command must be disabled.
    """
    if action is GameAction.START and not enough_players:
        return False
    if state is GameState.FINISHED:
        return False
    if state is GameState.IN_PROGRESS:
        return action not in (GameAction.START, GameAction.RESUME)
    if state is GameState.PAUSING:
        return action not in (GameAction.START, GameAction.PAUSE)
    return action not in (GameAction.PAUSE, GameAction.RESUME)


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


def visible_games(games: list[GameSummary], show_finished: bool) -> list[GameSummary]:
    """Filters out the finished games unless the user asked to see them.

    Args:
        games (list[GameSummary]): The games to display.
        show_finished (bool): Whether finished games must be kept.

    Returns:
        list[GameSummary]: The games to display, in their original order.
    """
    if show_finished:
        return games
    return [game for game in games if not game.is_finished]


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


# ---------------------------------------------------------------------- #
# Player creation templates
# ---------------------------------------------------------------------- #
# Texts of the default value of a `CHECK` option in the template editor.
CHECK_DEFAULT_TRUE = "true"
CHECK_DEFAULT_FALSE = "false"


class OptionDraftError(ValueError):
    """Raised when an option typed in the template editor is not valid.

    Attributes:
        key (str): The translation key of the message describing the error.
        index (int | None): The position of the option in the template,
            starting at 1, when known.
    """

    def __init__(self, key: str, index: int | None = None):
        """Initializes the exception.

        Args:
            key (str): The translation key of the message describing the
                error.
            index (int | None): The position of the option in the template,
                starting at 1, when known. Defaults to `None`.
        """
        super().__init__(f"Invalid option definition ({key}, index {index}).")
        self.key: str = key
        self.index: int | None = index


@dataclass
class OptionDraft:
    """An option of a template, as typed in the template editor.

    Every field holds the text typed by the administrator, converted into an
    `OptionDefinition` by `build_option` when the template is saved.

    Attributes:
        kind (OptionKind): The type of the option.
        name (str): The name of the option.
        description (str): The description of the option.
        target (OptionTarget): Where the value is stored in the player (or
            in the game, for a game creation template).
        attribute (str): The attribute receiving the value when `target` is
            `ATTRIBUTE`: always the name of the player for a player creation
            template, one of the `GameAttribute` values for a game creation
            template.
        unicity (bool): Whether a value may only be held by a single player
            of a game (or by a single game of a group).
        hide (bool): Whether the option is hidden from the creation form.
        default (str): The default value, `""` for the first available
            value. For a `CHECK` option, `"true"` or `"false"`.
        minimum (str): The minimum of a `RANGE` option, `""` for none.
        maximum (str): The maximum of a `RANGE` option, `""` for none.
        step (str): The increment of a `RANGE` option, `""` for `1`.
        choices (list[str]): The choices of a `LIST` option.
    """

    kind: OptionKind = OptionKind.TEXT
    name: str = ""
    description: str = ""
    target: OptionTarget = OptionTarget.STATIC
    attribute: str = PLAYER_NAME_ATTRIBUTE
    unicity: bool = False
    hide: bool = False
    default: str = ""
    minimum: str = ""
    maximum: str = ""
    step: str = ""
    choices: list[str] = field(default_factory=list)


def option_targets(
    kind: OptionKind, template: TemplateKind = TemplateKind.PLAYER
) -> tuple[OptionTarget, ...]:
    """Returns the places where the value of an option may be stored.

    The name of a player is a string, so only a text or a list option may
    give its value to the name of the player. Every type of option may give
    its value to an attribute of a game, each attribute accepting its own
    types.

    Args:
        kind (OptionKind): The type of the option.
        template (TemplateKind): The kind of the template holding the option.
            Defaults to a player creation template.

    Returns:
        tuple[OptionTarget, ...]: The possible targets, in display order.
    """
    if template is TemplateKind.GAME and game_attributes(kind):
        return (OptionTarget.ATTRIBUTE, OptionTarget.STATIC, OptionTarget.DYNAMIC)
    if template is TemplateKind.PLAYER and kind in NAME_OPTION_KINDS:
        return (OptionTarget.ATTRIBUTE, OptionTarget.STATIC, OptionTarget.DYNAMIC)
    return (OptionTarget.STATIC, OptionTarget.DYNAMIC)


def game_attributes(kind: OptionKind) -> tuple[GameAttribute, ...]:
    """Returns the attributes of a game an option of a given type may target.

    Args:
        kind (OptionKind): The type of the option.

    Returns:
        tuple[GameAttribute, ...]: The accepted attributes, in display order.
    """
    return tuple(
        attribute for attribute, kinds in GAME_ATTRIBUTE_KINDS.items() if kind in kinds
    )


def kind_for_attribute(attribute: GameAttribute | str, kind: OptionKind) -> OptionKind:
    """Returns the type an option must have to give its value to an attribute.

    The editor offers every attribute of a game, whatever the type already
    chosen for the option: choosing an attribute that does not accept that
    type switches the option to the first type the attribute accepts, for
    example a number for the maximum number of players.

    Args:
        attribute (GameAttribute | str): The chosen attribute of the game.
        kind (OptionKind): The current type of the option.

    Returns:
        OptionKind: The current type when the attribute accepts it, the first
        type accepted by the attribute otherwise.
    """
    accepted = GAME_ATTRIBUTE_KINDS.get(GameAttribute(attribute), ())
    if not accepted or kind in accepted:
        return kind
    return accepted[0]


def game_attribute_label_key(attribute: GameAttribute | str) -> str:
    """Returns the translation key naming an attribute of a game.

    Args:
        attribute (GameAttribute | str): The attribute to name.

    Returns:
        str: The translation key of the name of the attribute.
    """
    value = attribute.value if isinstance(attribute, GameAttribute) else attribute
    return f"game_option.attribute_{value}"


def option_kind_label_key(kind: OptionKind) -> str:
    """Returns the translation key naming an option type.

    Args:
        kind (OptionKind): The type to name.

    Returns:
        str: The translation key of the name of the type.
    """
    return f"option.kind_{kind.value.lower()}"


def option_target_label_key(
    target: OptionTarget, template: TemplateKind = TemplateKind.PLAYER
) -> str:
    """Returns the translation key naming the target of an option.

    Args:
        target (OptionTarget): The target to name.
        template (TemplateKind): The kind of the template holding the option.
            Defaults to a player creation template.

    Returns:
        str: The translation key of the name of the target.
    """
    if template is TemplateKind.GAME:
        return f"game_option.target_{target.value.lower()}"
    return f"option.target_{target.value.lower()}"


def parse_number(text: str) -> int | float | None:
    """Converts a number typed by the user.

    A decimal comma is accepted as well as a decimal point. An integer stays
    an integer, so that an integer option is not turned into a decimal one.

    Args:
        text (str): The typed text.

    Returns:
        int | float | None: The number, or `None` when the text is empty.

    Raises:
        ValueError: If the text is not a finite number.
    """
    cleaned = text.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        return int(cleaned)
    except ValueError:
        number = float(cleaned)
    if not math.isfinite(number):
        raise ValueError(f"Not a finite number: {text!r}.")
    return number


def format_number(number: float | None) -> str:
    """Formats a number for a text field of the template editor.

    Args:
        number (float | None): The number to format, integer or decimal.

    Returns:
        str: The formatted number, `""` when there is none.
    """
    return "" if number is None else str(number)


def parse_choices(text: str) -> list[str]:
    """Splits the choices of a list option typed one per line.

    Args:
        text (str): The typed text.

    Returns:
        list[str]: The non-empty choices, without surrounding spaces.
    """
    return [line.strip() for line in text.splitlines() if line.strip()]


def build_option(
    draft: OptionDraft,
    index: int | None = None,
    *,
    template: TemplateKind = TemplateKind.PLAYER,
) -> OptionDefinition:
    """Converts an option typed in the template editor into a definition.

    Only the consistency of the fields is checked here. The rules depending
    on the multiplayer library, such as the use of the runtime constants or a
    default value outside the possible values, are checked by the server.

    For a game creation template, the type of an option giving its value to
    an attribute of the game must suit that attribute, and the numbers of
    players and of spectators must be integers. Such an option may be
    hidden: the attribute of every game of the group then receives the value
    proposed by the server, which the creator of the game cannot change.

    Args:
        draft (OptionDraft): The typed option.
        index (int | None): The position of the option in the template,
            starting at 1, reported in the error. Defaults to `None`.
        template (TemplateKind): The kind of the template holding the option.
            Defaults to a player creation template.

    Returns:
        OptionDefinition: The definition to send to the server.

    Raises:
        OptionDraftError: If the option is not valid. Its `key` attribute
            gives the translation key of the message to display.
    """
    name = draft.name.strip()
    if not name:
        raise OptionDraftError("templates.error_name_required", index)
    if draft.target not in option_targets(draft.kind, template):
        raise OptionDraftError(
            "game_templates.error_attribute"
            if template is TemplateKind.GAME
            else "templates.error_target",
            index,
        )
    attribute: str | None = None
    if draft.target is OptionTarget.ATTRIBUTE:
        if template is TemplateKind.GAME:
            if draft.attribute not in game_attributes(draft.kind):
                raise OptionDraftError("game_templates.error_attribute", index)
            attribute = draft.attribute
        else:
            attribute = PLAYER_NAME_ATTRIBUTE

    default: OptionValue = draft.default.strip() or None
    minimum: int | float | None = None
    maximum: int | float | None = None
    step: int | float = 1
    choices: tuple[str, ...] = ()

    if draft.kind is OptionKind.CHECK:
        if default not in (None, CHECK_DEFAULT_TRUE, CHECK_DEFAULT_FALSE):
            raise OptionDraftError("templates.error_check_default", index)
        default = None if default is None else default == CHECK_DEFAULT_TRUE
    elif draft.kind is OptionKind.RANGE:
        try:
            minimum = parse_number(draft.minimum)
            maximum = parse_number(draft.maximum)
            parsed_step = parse_number(draft.step)
        except ValueError:
            raise OptionDraftError("templates.error_number", index) from None
        if parsed_step is not None:
            if parsed_step <= 0:
                raise OptionDraftError("templates.error_step", index)
            step = parsed_step
        if minimum is not None and maximum is not None and minimum > maximum:
            raise OptionDraftError("templates.error_bounds", index)
        if isinstance(default, str) and "%%" not in default:
            try:
                default = parse_number(default)
            except ValueError:
                raise OptionDraftError("templates.error_number", index) from None
    elif draft.kind is OptionKind.LIST:
        choices = tuple(choice.strip() for choice in draft.choices if choice.strip())
        if not choices:
            raise OptionDraftError("templates.error_choices", index)
        if len(set(choices)) != len(choices):
            raise OptionDraftError("templates.error_duplicate_choice", index)
    elif draft.kind is OptionKind.TEXT:
        # A text default keeps its spaces: they belong to the value.
        default = draft.default or None

    option = OptionDefinition(
        kind=draft.kind,
        name=name,
        description=draft.description.strip(),
        default=default,
        min_value=minimum,
        max_value=maximum,
        step=step,
        choices=choices,
        unicity=draft.unicity,
        hide=draft.hide,
        target=draft.target,
        attribute=attribute,
    )
    if attribute in _INTEGER_GAME_ATTRIBUTES and not option.is_integer:
        raise OptionDraftError("game_templates.error_integer", index)
    return option


# Attributes of a game receiving a number of players or of spectators, which
# the multiplayer library only accepts from an integer option.
_INTEGER_GAME_ATTRIBUTES = frozenset(
    {
        GameAttribute.MIN_PLAYERS.value,
        GameAttribute.MAX_PLAYERS.value,
        GameAttribute.MAX_OBSERVERS.value,
    }
)


def build_options(
    drafts: list[OptionDraft], *, template: TemplateKind = TemplateKind.PLAYER
) -> list[OptionDefinition]:
    """Converts every option typed in the template editor into a definition.

    Args:
        drafts (list[OptionDraft]): The typed options, in their order.
        template (TemplateKind): The kind of the edited template. Defaults to
            a player creation template.

    Returns:
        list[OptionDefinition]: The definitions to send to the server.

    Raises:
        OptionDraftError: If an option is not valid, if two options share
            the same name, which the server refuses since the name of an
            option becomes its key in the state of the player (or of the
            game), or if two options of a game creation template give their
            value to the same attribute of the game, which the server would
            silently resolve by keeping the last one only.
    """
    options: list[OptionDefinition] = []
    names: set[str] = set()
    attributes: set[str] = set()
    for index, draft in enumerate(drafts, start=1):
        option = build_option(draft, index, template=template)
        if option.name in names:
            raise OptionDraftError("templates.error_duplicate_name", index)
        names.add(option.name)
        if template is TemplateKind.GAME and option.attribute is not None:
            if option.attribute in attributes:
                raise OptionDraftError("game_templates.error_duplicate_attribute", index)
            attributes.add(option.attribute)
        options.append(option)
    return options


def draft_from_option(option: OptionDefinition) -> OptionDraft:
    """Converts an option read from the server into an editable option.

    Args:
        option (OptionDefinition): The option of the template.

    Returns:
        OptionDraft: The option, as displayed by the template editor.
    """
    if isinstance(option.default, bool):
        default = CHECK_DEFAULT_TRUE if option.default else CHECK_DEFAULT_FALSE
    elif isinstance(option.default, (int, float)):
        default = format_number(option.default)
    else:
        default = option.default or ""
    is_range = option.kind is OptionKind.RANGE
    return OptionDraft(
        kind=option.kind,
        name=option.name,
        description=option.description,
        target=option.target,
        attribute=option.attribute or PLAYER_NAME_ATTRIBUTE,
        unicity=option.unicity,
        hide=option.hide,
        default=default,
        minimum=format_number(option.min_value) if is_range else "",
        maximum=format_number(option.max_value) if is_range else "",
        step=format_number(option.step) if is_range and option.step != 1 else "",
        choices=list(option.choices),
    )


# ---------------------------------------------------------------------- #
# Player creation forms
# ---------------------------------------------------------------------- #
def same_option_value(first: OptionValue, second: OptionValue) -> bool:
    """Tells whether two values of an option are the same.

    Decimal values are compared with a tolerance, like the multiplayer
    library does, and a boolean never equals a number.

    Args:
        first (OptionValue): The first value.
        second (OptionValue): The second value.

    Returns:
        bool: `True` when the two values are the same.
    """
    if isinstance(first, bool) or isinstance(second, bool):
        return isinstance(first, bool) and isinstance(second, bool) and first == second
    if isinstance(first, (int, float)) and isinstance(second, (int, float)):
        return math.isclose(first, second, rel_tol=1e-9, abs_tol=1e-9)
    return first == second


def is_excluded(value: OptionValue, exclusions: tuple[OptionValue, ...]) -> bool:
    """Tells whether a value is already held by a player of the game.

    Args:
        value (OptionValue): The value to check.
        exclusions (tuple[OptionValue, ...]): The values already held.

    Returns:
        bool: `True` when the value is among the exclusions.
    """
    return any(same_option_value(value, excluded) for excluded in exclusions)


def available_choices(
    option: OptionDefinition, exclusions: tuple[OptionValue, ...]
) -> list[str]:
    """Returns the choices of a list option still available to a new player.

    Args:
        option (OptionDefinition): The list option.
        exclusions (tuple[OptionValue, ...]): The values already held by the
            players of the game.

    Returns:
        list[str]: The available choices, in their order of definition.
    """
    if not option.unicity:
        return list(option.choices)
    return [choice for choice in option.choices if not is_excluded(choice, exclusions)]


def form_value(option: OptionDefinition, raw: object) -> OptionValue:
    """Converts the value of a field of the player creation form.

    Args:
        option (OptionDefinition): The option the field belongs to.
        raw (object): The value of the field.

    Returns:
        OptionValue: The value to send to the server, or `None` when the
        field is empty.
    """
    if option.kind is OptionKind.CHECK:
        return bool(raw)
    if option.kind is OptionKind.RANGE:
        if raw is None or raw == "" or isinstance(raw, bool):
            return None
        try:
            number = float(raw) if isinstance(raw, str) else raw
        except ValueError:
            return None
        if not isinstance(number, (int, float)):
            return None
        if option.is_integer and float(number).is_integer():
            return int(number)
        return float(number)
    if raw is None:
        return None if option.kind is OptionKind.LIST else ""
    return str(raw)


def form_value_problem(
    option: OptionDefinition, value: OptionValue, exclusions: tuple[OptionValue, ...]
) -> str | None:
    """Checks a value of the player creation form before it is sent.

    Args:
        option (OptionDefinition): The option the value belongs to.
        value (OptionValue): The value converted by `form_value`.
        exclusions (tuple[OptionValue, ...]): The values already held by the
            players of the game.

    Returns:
        str | None: The translation key of the message describing the
        problem, or `None` when the value may be sent.
    """
    if value is None:
        return "player_form.error_required"
    if option.unicity and is_excluded(value, exclusions):
        return "player_form.error_taken"
    if option.kind is OptionKind.LIST and value not in option.choices:
        return "player_form.error_required"
    if option.kind is OptionKind.RANGE and isinstance(value, (int, float)):
        if option.min_value is not None and value < option.min_value - 1e-9:
            return "player_form.error_range"
        if option.max_value is not None and value > option.max_value + 1e-9:
            return "player_form.error_range"
        if option.is_integer and not float(value).is_integer():
            return "player_form.error_step"
        reference = option.min_value if option.min_value is not None else 0
        steps = (value - reference) / option.step
        if not math.isclose(steps, round(steps), rel_tol=1e-9, abs_tol=1e-6):
            return "player_form.error_step"
    return None


# ---------------------------------------------------------------------- #
# Game creation forms
# ---------------------------------------------------------------------- #
def game_form_value_problem(
    option: OptionDefinition, value: OptionValue, exclusions: tuple[OptionValue, ...]
) -> str | None:
    """Checks a value of the game creation form of a group before it is sent.

    The rules are the ones of the player creation form, the values already
    taken being held by the other games of the group.

    Args:
        option (OptionDefinition): The option the value belongs to.
        value (OptionValue): The value converted by `form_value`.
        exclusions (tuple[OptionValue, ...]): The values already held by the
            games of the group.

    Returns:
        str | None: The translation key of the message describing the
        problem, or `None` when the value may be sent.
    """
    problem = form_value_problem(option, value, exclusions)
    if problem == "player_form.error_taken":
        return "game_form.error_taken"
    return problem


def is_player_template_option(option: OptionDefinition) -> bool:
    """Tells whether an option of a game form chooses a player creation template.

    The value of such an option is the identifier of a player creation
    template, which the forms present under the name of the template.

    Args:
        option (OptionDefinition): The option of the game creation template.

    Returns:
        bool: `True` when the option gives its value to the player creation
        template of the game.
    """
    return (
        option.target is OptionTarget.ATTRIBUTE
        and option.attribute == GameAttribute.PLAYER_FACTORY_TEMPLATE.value
    )


def template_choice_labels(
    identifiers: tuple[str, ...] | list[str],
    names: dict[str, str],
    unknown_label: str,
) -> dict[str, str]:
    """Names the player creation templates offered by a list of identifiers.

    Args:
        identifiers (tuple[str, ...] | list[str]): The identifiers of the
            templates, in display order.
        names (dict[str, str]): The names of the known templates, indexed by
            identifier.
        unknown_label (str): The label of a template no longer known, with a
            `{id}` placeholder receiving its identifier.

    Returns:
        dict[str, str]: The label of each identifier, indexed by identifier.
    """
    return {
        identifier: names.get(identifier) or unknown_label.format(id=identifier)
        for identifier in identifiers
    }
