"""Data objects mirroring the information provided by the multiplayer server.

Every class of this module is an immutable snapshot of a payload received from
the multiplayer server. The `from_payload` builders are tolerant: a missing or
malformed field falls back to a neutral value instead of raising, because the
protocol allows the server to omit optional fields and to add unknown ones.
"""

from dataclasses import dataclass, field
from typing import Any

from .constants import (
    PLAYER_NAME_ATTRIBUTE,
    AccessLevel,
    FinishedGameDeletionAuthority,
    GameColor,
    GameState,
    OptionKind,
    OptionTarget,
    ParticipationRole,
    PendingGameDeletionAuthority,
    UserRole,
)

# Type of the value of a player customisation option.
OptionValue = bool | int | float | str | None


def _as_str(value: Any, default: str = "") -> str:
    """Converts a payload value into a string.

    Args:
        value (Any): The raw value read from the payload.
        default (str): The value returned when the raw value is not a string.
            Defaults to `""`.

    Returns:
        str: The converted value.
    """
    return value if isinstance(value, str) else default


def _as_optional_str(value: Any) -> str | None:
    """Converts a payload value into a non-empty string or `None`.

    Args:
        value (Any): The raw value read from the payload.

    Returns:
        str | None: The value when it is a non-empty string, `None` otherwise.
    """
    return value if isinstance(value, str) and value else None


def _as_int(value: Any, default: int = 0) -> int:
    """Converts a payload value into an integer.

    Args:
        value (Any): The raw value read from the payload.
        default (int): The value returned when the raw value is not a number.
            Defaults to `0`.

    Returns:
        int: The converted value.
    """
    if isinstance(value, bool):
        return default
    return int(value) if isinstance(value, (int, float)) else default


def _as_optional_int(value: Any) -> int | None:
    """Converts a payload value into an integer or `None`.

    A `None` value is meaningful in the protocol: it denotes an unlimited
    number of players or observers.

    Args:
        value (Any): The raw value read from the payload.

    Returns:
        int | None: The converted value, or `None` when unlimited.
    """
    if isinstance(value, bool) or value is None:
        return None
    return int(value) if isinstance(value, (int, float)) else None


def _as_optional_number(value: Any) -> int | float | None:
    """Converts a payload value into a number or `None`, keeping its kind.

    An integer remains an integer, so that an integer option is not turned
    into a decimal one when it is sent back to the server.

    Args:
        value (Any): The raw value read from the payload.

    Returns:
        int | float | None: The number, or `None` when the value is not one.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _as_option_value(value: Any) -> OptionValue:
    """Converts a payload value into the value of an option.

    Args:
        value (Any): The raw value read from the payload.

    Returns:
        OptionValue: The value, or `None` when it is not a simple value.
    """
    return value if isinstance(value, (bool, int, float, str)) else None


@dataclass(frozen=True)
class DiscoveredServer:
    """A multiplayer server found on the local network.

    Attributes:
        name (str): The readable name of the server.
        host (str): The address to use to reach the server.
        port (int): The TCP port to use to reach the server.
        unencrypted_port (int | None): The optional unencrypted TCP port.
        use_tls (bool): Whether the main port is secured with TLS 1.3.
        password_required (bool): Whether a server password is required.
        instance_id (str | None): The permanent identifier of the server,
            `None` when the server does not announce one.
    """

    name: str
    host: str
    port: int
    unencrypted_port: int | None = None
    use_tls: bool = False
    password_required: bool = False
    instance_id: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> DiscoveredServer:
        """Builds a discovered server from a discovery result.

        Args:
            payload (dict[str, Any]): One entry of the list returned by
                `multiplayer.client.GameClient.discover`.

        Returns:
            DiscoveredServer: The built snapshot.
        """
        return cls(
            name=_as_str(payload.get("name")),
            host=_as_str(payload.get("host")),
            port=_as_int(payload.get("port")),
            unencrypted_port=_as_optional_int(payload.get("unencrypted_port")),
            use_tls=bool(payload.get("use_tls", False)),
            password_required=bool(payload.get("password_required", False)),
            instance_id=_as_optional_str(payload.get("instance_id")),
        )


@dataclass(frozen=True)
class ServerInfo:
    """Status information about a multiplayer server.

    This snapshot mirrors the `info` object of a `SERVER_INFO_GET_RESPONSE`
    message, which the server only answers to a client at the `ADMIN` level.

    Attributes:
        name (str): The readable name of the server.
        uptime (float): The time elapsed since the server started, in seconds.
        connected_clients (int): The number of clients currently connected.
        use_tls (bool): Whether TLS is enabled on the server.
        user_registration_enabled (bool): Whether an unauthenticated client
            may create a user account.
    """

    name: str = ""
    uptime: float = 0.0
    connected_clients: int = 0
    use_tls: bool = False
    user_registration_enabled: bool = True

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> ServerInfo:
        """Builds server information from a response payload.

        Args:
            payload (dict[str, Any]): The `info` object of a
                `SERVER_INFO_GET_RESPONSE` message.

        Returns:
            ServerInfo: The built snapshot.
        """
        uptime = payload.get("uptime")
        return cls(
            name=_as_str(payload.get("name")),
            uptime=float(uptime) if isinstance(uptime, (int, float)) else 0.0,
            connected_clients=_as_int(payload.get("connected_clients")),
            use_tls=bool(payload.get("use_tls", False)),
            user_registration_enabled=bool(
                payload.get("user_registration_enabled", True)
            ),
        )


@dataclass(frozen=True)
class ServerConfig:
    """Configuration of a multiplayer server.

    This snapshot mirrors the `config` object of a
    `SERVER_CONFIG_GET_RESPONSE` message. The server password itself is never
    exposed by the protocol: only the fact that one is set.

    Attributes:
        user_registration_enabled (bool): Whether an unauthenticated client
            may create a user account.
        orphan_games_allowed (bool): Whether games may be created without a
            group.
        unauthenticated_game_creation_allowed (bool): Whether a client at the
            `BASE` level may create a game.
        unauthenticated_player_join_allowed (bool): Whether a client at the
            `BASE` level may join a game as a player.
        unauthenticated_observer_join_allowed (bool): Whether a client at the
            `BASE` level may join a game as a spectator.
        participants_visible_to_all (bool): Whether every client may see the
            participants of a game. When `False`, only the server
            administrators, the administrators of the group of a game and its
            creator may see them.
        finished_game_deletion_allowed (bool): Whether finished games may be
            deleted.
        finished_game_deletion_authority (int): Who may delete a finished game
            when deletion is allowed: the server administrator alone, the
            administrators of the group of the game, and its creator.
        pending_game_deletion_allowed (bool): Whether pending games may be
            deleted.
        pending_game_deletion_authority (int): Who may delete a pending game
            when deletion is allowed: the server administrator alone, the
            administrators of the group of the game, and its creator.
        hidden (bool): Whether the server is hidden on the network.
        persistence_enabled (bool): Whether persistence is currently active on
            the server.
        persistence_periodicity (int): The periodicity of automatic
            persistence in seconds.
        persistence_on_change (bool): Whether the server saves its persistent
            data immediately after every change to a serialized object. This
            has no effect when persistence is disabled.
        server_password_set (bool): Whether a server password is set.
    """

    user_registration_enabled: bool = True
    orphan_games_allowed: bool = True
    unauthenticated_game_creation_allowed: bool = True
    unauthenticated_player_join_allowed: bool = True
    unauthenticated_observer_join_allowed: bool = True
    participants_visible_to_all: bool = False
    finished_game_deletion_allowed: bool = False
    finished_game_deletion_authority: int = FinishedGameDeletionAuthority.SERVER_ADMIN
    pending_game_deletion_allowed: bool = False
    pending_game_deletion_authority: int = PendingGameDeletionAuthority.SERVER_ADMIN
    hidden: bool = False
    persistence_enabled: bool = False
    persistence_periodicity: int = 0
    persistence_on_change: bool = False
    server_password_set: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> ServerConfig:
        """Builds a server configuration from a response payload.

        Args:
            payload (dict[str, Any]): The `config` object of a
                `SERVER_CONFIG_GET_RESPONSE` message.

        Returns:
            ServerConfig: The built snapshot.
        """
        defaults = cls()
        return cls(
            user_registration_enabled=bool(
                payload.get(
                    "user_registration_enabled", defaults.user_registration_enabled
                )
            ),
            orphan_games_allowed=bool(
                payload.get("orphan_games_allowed", defaults.orphan_games_allowed)
            ),
            unauthenticated_game_creation_allowed=bool(
                payload.get(
                    "unauthenticated_game_creation_allowed",
                    defaults.unauthenticated_game_creation_allowed,
                )
            ),
            unauthenticated_player_join_allowed=bool(
                payload.get(
                    "unauthenticated_player_join_allowed",
                    defaults.unauthenticated_player_join_allowed,
                )
            ),
            unauthenticated_observer_join_allowed=bool(
                payload.get(
                    "unauthenticated_observer_join_allowed",
                    defaults.unauthenticated_observer_join_allowed,
                )
            ),
            participants_visible_to_all=bool(
                payload.get(
                    "participants_visible_to_all",
                    defaults.participants_visible_to_all,
                )
            ),
            finished_game_deletion_allowed=bool(
                payload.get(
                    "finished_game_deletion_allowed",
                    defaults.finished_game_deletion_allowed,
                )
            ),
            finished_game_deletion_authority=FinishedGameDeletionAuthority.from_value(
                _as_int(
                    payload.get(
                        "finished_game_deletion_authority",
                        defaults.finished_game_deletion_authority,
                    )
                )
            ),
            pending_game_deletion_allowed=bool(
                payload.get(
                    "pending_game_deletion_allowed",
                    defaults.pending_game_deletion_allowed,
                )
            ),
            pending_game_deletion_authority=PendingGameDeletionAuthority.from_value(
                _as_int(
                    payload.get(
                        "pending_game_deletion_authority",
                        defaults.pending_game_deletion_authority,
                    )
                )
            ),
            hidden=bool(payload.get("hidden", defaults.hidden)),
            persistence_enabled=bool(
                payload.get("persistence_enabled", defaults.persistence_enabled)
            ),
            persistence_periodicity=_as_int(
                payload.get(
                    "persistence_periodicity", defaults.persistence_periodicity
                )
            ),
            persistence_on_change=bool(
                payload.get("persistence_on_change", defaults.persistence_on_change)
            ),
            server_password_set=bool(
                payload.get("server_password_set", defaults.server_password_set)
            ),
        )


@dataclass(frozen=True)
class GroupSummary:
    """A group of games published by the multiplayer server.

    Attributes:
        group_id (str): The unique identifier of the group.
        name (str): The name of the group.
        games_count (int): The number of games belonging to the group.
        requires_password (bool): Whether a password is required to access
            the group.
        has_game_factory (bool): Whether the games of the group are created
            through a form built from a game creation template.
        game_factory_template_id (str | None): The identifier of the game
            creation template the form of the group was built from, or `None`
            when the group has no such form or the server does not tell it.
            The template may have been modified or deleted since then.
    """

    group_id: str
    name: str
    games_count: int = 0
    requires_password: bool = False
    has_game_factory: bool = False
    game_factory_template_id: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GroupSummary:
        """Builds a group summary from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `groups` array of a
                `GROUP_LIST_RESPONSE` message.

        Returns:
            GroupSummary: The built snapshot.
        """
        has_game_factory = bool(payload.get("has_game_factory", False))
        return cls(
            group_id=_as_str(payload.get("group_id")),
            name=_as_str(payload.get("name")),
            games_count=_as_int(payload.get("games_count")),
            requires_password=bool(payload.get("requires_password", False)),
            has_game_factory=has_game_factory,
            game_factory_template_id=(
                _as_str(payload.get("game_factory_template_id")) or None
                if has_game_factory
                else None
            ),
        )


@dataclass(frozen=True)
class GameSummary:
    """A game published by the multiplayer server.

    Attributes:
        game_id (str): The unique identifier of the game.
        name (str): The name of the game.
        state (GameState): The current state of the game.
        players_count (int): The current number of players.
        min_players (int): The minimum number of players required to start
            the game, `0` when the game can start without any player. The
            server caps this value at `max_players`.
        max_players (int | None): The maximum number of players, or `None`
            when unlimited.
        observers_count (int): The current number of spectators.
        max_observers (int | None): The maximum number of spectators, or
            `None` when unlimited.
        requires_password (bool): Whether a password is required to join.
        group_id (str | None): The identifier of the group owning the game,
            or `None` when the game is orphan or its group is unknown.
        has_player_factory (bool): Whether the players of the game are
            created through a form built from a player creation template.
        creator (str | None): The username of the user who created the game,
            or `None` when unknown.
    """

    game_id: str
    name: str
    state: GameState = GameState.PENDING
    players_count: int = 0
    min_players: int = 0
    max_players: int | None = None
    observers_count: int = 0
    max_observers: int | None = None
    requires_password: bool = False
    group_id: str | None = None
    has_player_factory: bool = False
    creator: str | None = None

    @classmethod
    def from_payload(
        cls, payload: dict[str, Any], group_id: str | None = None
    ) -> GameSummary:
        """Builds a game summary from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `games` array of a
                `GAME_LIST_RESPONSE` message, or the `game` object of a group
                notification.
            group_id (str | None): The identifier of the group the game was
                listed from, when known. Defaults to `None`.

        Returns:
            GameSummary: The built snapshot.
        """
        creator = payload.get("creator")
        return cls(
            game_id=_as_str(payload.get("game_id")),
            name=_as_str(payload.get("name")),
            state=GameState.from_name(_as_str(payload.get("state"))),
            players_count=_as_int(payload.get("players_count")),
            min_players=max(_as_int(payload.get("min_players")), 0),
            max_players=_as_optional_int(payload.get("max_players")),
            observers_count=_as_int(payload.get("observers_count")),
            max_observers=_as_optional_int(payload.get("max_observers")),
            requires_password=bool(payload.get("requires_password", False)),
            group_id=group_id,
            has_player_factory=bool(payload.get("has_player_factory", False)),
            creator=_as_str(creator) or None if creator is not None else None,
        )

    @property
    def is_finished(self) -> bool:
        """Whether the game is over.

        Returns:
            bool: `True` when the game reached the `FINISHED` state.
        """
        return self.state is GameState.FINISHED

    @property
    def is_running(self) -> bool:
        """Whether the game is started, whether or not it is paused.

        Returns:
            bool: `True` when the game is in progress or paused.
        """
        return self.state in (GameState.IN_PROGRESS, GameState.PAUSING)

    @property
    def has_player_room(self) -> bool:
        """Whether at least one more player may join the game.

        Returns:
            bool: `True` when the maximum number of players is not reached.
        """
        return self.max_players is None or self.players_count < self.max_players

    @property
    def has_enough_players(self) -> bool:
        """Whether the game has enough players to be started.

        Returns:
            bool: `True` when the number of players reaches the minimum
            required to start the game.
        """
        return self.players_count >= self.min_players

    @property
    def has_observer_room(self) -> bool:
        """Whether at least one more spectator may join the game.

        Returns:
            bool: `True` when the maximum number of spectators is not reached.
        """
        return self.max_observers is None or self.observers_count < self.max_observers

    @property
    def color(self) -> GameColor:
        """The colour of the square representing the game.

        The colour depends on the state of the game: green when the game is
        waiting for players, yellow when it is running and spectators may
        still join, orange when it is running and no spectator may join, and
        red when it is over.

        Returns:
            GameColor: The colour to use for the game square.
        """
        if self.is_finished:
            return GameColor.RED
        if self.is_running:
            return GameColor.YELLOW if self.has_observer_room else GameColor.ORANGE
        return GameColor.GREEN


@dataclass(frozen=True)
class UserAccount:
    """A user account registered on the multiplayer server.

    Attributes:
        username (str): The unique name of the account.
        role (UserRole): The role of the account.
        managed_groups (tuple[str, ...]): The identifiers of the groups
            administered by the account.
        email (str): Address returned at login or in the server administrator listing.
    """

    username: str
    role: UserRole = UserRole.PLAYER
    managed_groups: tuple[str, ...] = ()
    email: str = field(default="", repr=False)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> UserAccount:
        """Builds a user account from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `users` array of a
                `USER_LIST_RESPONSE` or `USER_LIST_ALL_RESPONSE` message.

        Returns:
            UserAccount: The built snapshot.
        """
        groups = payload.get("managed_groups")
        return cls(
            username=_as_str(payload.get("username")),
            email=_as_str(payload.get("email")),
            role=UserRole.from_name(_as_str(payload.get("role"))),
            managed_groups=tuple(
                item for item in groups if isinstance(item, str)
            )
            if isinstance(groups, list)
            else (),
        )

    @property
    def access_level(self) -> AccessLevel:
        """The access level granted to a client authenticated as this account.

        Returns:
            AccessLevel: The matching access level.
        """
        return self.role.access_level


@dataclass(frozen=True)
class GameParticipation:
    """The participation of a player in a game.

    Attributes:
        game_id (str): The identifier of the game.
        name (str): The name of the game.
        state (GameState): The state of the game.
        role (ParticipationRole): The role held by the player in the game.
    """

    game_id: str
    name: str
    state: GameState = GameState.PENDING
    role: ParticipationRole = ParticipationRole.PLAYER

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GameParticipation:
        """Builds a participation from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `games` array of a
                player description in a `PLAYER_LIST_ALL_RESPONSE` message.

        Returns:
            GameParticipation: The built snapshot.
        """
        role_name = _as_str(payload.get("role"), ParticipationRole.PLAYER.value)
        try:
            role = ParticipationRole(role_name.upper())
        except ValueError:
            role = ParticipationRole.PLAYER
        return cls(
            game_id=_as_str(payload.get("game_id")),
            name=_as_str(payload.get("name")),
            state=GameState.from_name(_as_str(payload.get("state"))),
            role=role,
        )


@dataclass(frozen=True)
class PlayerOption:
    """A value chosen for an option of a player creation form.

    Attributes:
        option_id (str): The identifier of the option.
        name (str): The name of the option.
        value (OptionValue): The value chosen for the player.
        target (OptionTarget): Where the value is stored in the player.
        attribute (str | None): The attribute of the player receiving the
            value when `target` is `ATTRIBUTE`, `None` otherwise.
        hide (bool): Whether the option is hidden from the player creation
            form of the game.
    """

    option_id: str
    name: str
    value: OptionValue = None
    target: OptionTarget = OptionTarget.STATIC
    attribute: str | None = None
    hide: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> PlayerOption:
        """Builds a player option value from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `options` array of a
                participant of a `GAME_PARTICIPANTS_LIST_RESPONSE` message.

        Returns:
            PlayerOption: The built snapshot.
        """
        target = OptionTarget.from_name(_as_str(payload.get("target")))
        attribute = _as_str(payload.get("attribute"))
        return cls(
            option_id=_as_str(payload.get("option_id")),
            name=_as_str(payload.get("name")),
            value=_as_option_value(payload.get("value")),
            target=target,
            attribute=attribute if target is OptionTarget.ATTRIBUTE else None,
            hide=bool(payload.get("hide", False)),
        )


@dataclass(frozen=True)
class PlayerRecord:
    """A player known by the multiplayer server.

    Attributes:
        player_id (str): The unique identifier of the player.
        name (str): The name of the player.
        connected (bool): Whether the player is attached to an active session.
        is_persistent (bool): Whether the player belongs to a user account.
        games (tuple[GameParticipation, ...]): The games the player takes part
            in.
        options (tuple[PlayerOption, ...]): The values chosen in the player
            creation form of the game, in the order of its options.
    """

    player_id: str
    name: str
    connected: bool = False
    is_persistent: bool = False
    games: tuple[GameParticipation, ...] = field(default_factory=tuple)
    options: tuple[PlayerOption, ...] = field(default_factory=tuple)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> PlayerRecord:
        """Builds a player record from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `players` array of a
                `PLAYER_LIST_ALL_RESPONSE` message, or of the `participants`
                array of a `GAME_PARTICIPANTS_LIST_RESPONSE` message.

        Returns:
            PlayerRecord: The built snapshot.
        """
        games = payload.get("games")
        options = payload.get("options")
        return cls(
            player_id=_as_str(payload.get("player_id")),
            name=_as_str(payload.get("name")),
            connected=bool(payload.get("connected", False)),
            is_persistent=bool(payload.get("is_persistent", False)),
            games=tuple(
                GameParticipation.from_payload(item)
                for item in games
                if isinstance(item, dict)
            )
            if isinstance(games, list)
            else (),
            options=tuple(
                PlayerOption.from_payload(item)
                for item in options
                if isinstance(item, dict)
            )
            if isinstance(options, list)
            else (),
        )



@dataclass(frozen=True)
class OptionDefinition:
    """An option of a player creation template or of a game creation template.

    The options of a template, and the copies of those options held by the
    player factory of a game or by the game factory of a group, share this
    representation. The value chosen for an option when a player (or a game)
    is created is stored in it, at the place given by `target` and
    `attribute`. For a game creation template, `attribute` names an
    attribute of the game (see `GameAttribute`), and `unicity` applies to the
    games of a group.

    Attributes:
        kind (OptionKind): The type of the option.
        name (str): The name of the option, displayed to the user.
        description (str): The description of the option.
        default (OptionValue): The raw default value, which may contain
            runtime constants such as `%%USERNAME%%`. `None` means "first
            available value".
        min_value (int | float | None): The minimum value of a `RANGE`
            option, or `None` when there is no minimum.
        max_value (int | float | None): The maximum value of a `RANGE`
            option, or `None` when there is no maximum.
        step (int | float): The increment between two values of a `RANGE`
            option.
        choices (tuple[str, ...]): The possible values of a `LIST` option.
        unicity (bool): Whether a value may only be held by a single player
            of a game.
        hide (bool): Whether the option is hidden from the player creation
            form of a game created from the template.
        target (OptionTarget): Where the value is stored in the player.
        attribute (str | None): The attribute of the player receiving the
            value when `target` is `ATTRIBUTE`, `None` otherwise.
        option_id (str): The identifier of the option, empty for an option
            not yet sent to the server.
        key (str): The frozen key under which the value is stored in the
            state of the player, empty for an option not yet sent to the
            server.
    """

    kind: OptionKind
    name: str
    description: str = ""
    default: OptionValue = None
    min_value: int | float | None = None
    max_value: int | float | None = None
    step: int | float = 1
    choices: tuple[str, ...] = ()
    unicity: bool = False
    hide: bool = False
    target: OptionTarget = OptionTarget.STATIC
    attribute: str | None = None
    option_id: str = ""
    key: str = ""

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> OptionDefinition:
        """Builds an option from its representation sent by the server.

        Args:
            payload (dict[str, Any]): One entry of the `options` array of a
                `FACTORY_TEMPLATE_GET_RESPONSE` or `GAME_FACTORY_GET_RESPONSE`
                message.

        Returns:
            OptionDefinition: The built snapshot.
        """
        choices = payload.get("choices")
        step = _as_optional_number(payload.get("step"))
        target = OptionTarget.from_name(_as_str(payload.get("target")))
        attribute = _as_str(payload.get("attribute")) or PLAYER_NAME_ATTRIBUTE
        return cls(
            kind=OptionKind.from_name(_as_str(payload.get("type"))),
            name=_as_str(payload.get("name")),
            description=_as_str(payload.get("description")),
            default=_as_option_value(payload.get("default")),
            min_value=_as_optional_number(payload.get("min")),
            max_value=_as_optional_number(payload.get("max")),
            step=step if step is not None and step > 0 else 1,
            choices=tuple(item for item in choices if isinstance(item, str))
            if isinstance(choices, list)
            else (),
            unicity=bool(payload.get("unicity", False)),
            hide=bool(payload.get("hide", False)),
            target=target,
            attribute=attribute if target is OptionTarget.ATTRIBUTE else None,
            option_id=_as_str(payload.get("option_id")),
            key=_as_str(payload.get("key")),
        )

    def to_payload(self) -> dict[str, Any]:
        """Returns the definition of the option sent to create a template.

        The identifier and the frozen key are left out: the server generates
        them for every option it receives. The fields meaningless for the
        type of the option are left out as well.

        Returns:
            dict[str, Any]: The definition, in the format of the `options`
            array of a `FACTORY_TEMPLATE_CREATE` message.
        """
        definition: dict[str, Any] = {
            "type": self.kind.value,
            "name": self.name,
            "description": self.description,
            "default": self.default,
            "unicity": self.unicity,
            "hide": self.hide,
            "target": self.target.value,
        }
        if self.kind is OptionKind.RANGE:
            definition["min"] = self.min_value
            definition["max"] = self.max_value
            definition["step"] = self.step
        if self.kind is OptionKind.LIST:
            definition["choices"] = list(self.choices)
        if self.target is OptionTarget.ATTRIBUTE:
            definition["attribute"] = self.attribute or PLAYER_NAME_ATTRIBUTE
        return definition

    @property
    def is_integer(self) -> bool:
        """Whether the values of a `RANGE` option are integers.

        The multiplayer library considers a `RANGE` option as an integer one
        when its step and its defined bounds and default are all integers.

        Returns:
            bool: `True` when the values of the option are integers.
        """
        numbers: list[Any] = [self.step, self.min_value, self.max_value]
        if not isinstance(self.default, str):
            numbers.append(self.default)
        return all(
            isinstance(number, int) and not isinstance(number, bool)
            for number in numbers
            if number is not None
        )


@dataclass(frozen=True)
class TemplateSummary:
    """A player or game creation template published by the multiplayer server.

    Attributes:
        template_id (str): The unique identifier of the template.
        name (str): The name of the template.
        options_count (int): The number of options of the template.
    """

    template_id: str
    name: str
    options_count: int = 0

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> TemplateSummary:
        """Builds a template summary from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `templates` array of a
                `FACTORY_TEMPLATE_LIST_RESPONSE` message.

        Returns:
            TemplateSummary: The built snapshot.
        """
        return cls(
            template_id=_as_str(payload.get("template_id")),
            name=_as_str(payload.get("name")),
            options_count=_as_int(payload.get("options_count")),
        )


@dataclass(frozen=True)
class PlayerTemplate:
    """The complete definition of a player or game creation template.

    Both kinds of templates share the same representation in the protocol.

    Attributes:
        template_id (str): The unique identifier of the template.
        name (str): The name of the template.
        options (tuple[OptionDefinition, ...]): The options of the template,
            in their order of definition.
    """

    template_id: str
    name: str
    options: tuple[OptionDefinition, ...] = ()

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> PlayerTemplate:
        """Builds a template from a response payload.

        Args:
            payload (dict[str, Any]): The payload of a
                `FACTORY_TEMPLATE_GET_RESPONSE` message.

        Returns:
            PlayerTemplate: The built snapshot.
        """
        options = payload.get("options")
        return cls(
            template_id=_as_str(payload.get("template_id")),
            name=_as_str(payload.get("name")),
            options=tuple(
                OptionDefinition.from_payload(item)
                for item in options
                if isinstance(item, dict)
            )
            if isinstance(options, list)
            else (),
        )


@dataclass(frozen=True)
class FactoryOption:
    """An option of the player factory of a game, ready to fill a form.

    Attributes:
        option (OptionDefinition): The definition of the option.
        exclusions (tuple[OptionValue, ...]): The values already held by the
            players of the game, which a unique option no longer offers.
        proposed_value (OptionValue): The value proposed to the user, or
            `None` when no value is available anymore.
    """

    option: OptionDefinition
    exclusions: tuple[OptionValue, ...] = ()
    proposed_value: OptionValue = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> FactoryOption:
        """Builds a factory option from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `options` array of a
                `GAME_FACTORY_GET_RESPONSE` message.

        Returns:
            FactoryOption: The built snapshot.
        """
        exclusions = payload.get("exclusions")
        return cls(
            option=OptionDefinition.from_payload(payload),
            exclusions=tuple(_as_option_value(item) for item in exclusions)
            if isinstance(exclusions, list)
            else (),
            proposed_value=_as_option_value(payload.get("proposed_value")),
        )


@dataclass(frozen=True)
class GameFactory:
    """The player factory of a game, describing its player creation form.

    Attributes:
        game_id (str): The identifier of the game.
        factory_id (str): The identifier of the factory.
        options (tuple[FactoryOption, ...]): The options of the factory, in
            their order of definition.
    """

    game_id: str
    factory_id: str = ""
    options: tuple[FactoryOption, ...] = ()

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GameFactory:
        """Builds a game factory from a response payload.

        Args:
            payload (dict[str, Any]): The payload of a
                `GAME_FACTORY_GET_RESPONSE` message.

        Returns:
            GameFactory: The built snapshot.
        """
        return cls(
            game_id=_as_str(payload.get("game_id")),
            factory_id=_as_str(payload.get("factory_id")),
            options=_factory_options(payload.get("options")),
        )


@dataclass(frozen=True)
class GroupGameFactory:
    """The game factory of a group, describing its game creation form.

    Attributes:
        group_id (str): The identifier of the group.
        factory_id (str): The identifier of the factory.
        template_id (str | None): The identifier of the game creation
            template the factory was built from, or `None` when the server
            does not tell it. The template may have been modified or deleted
            since then.
        options (tuple[FactoryOption, ...]): The options of the factory, in
            their order of definition.
    """

    group_id: str
    factory_id: str = ""
    template_id: str | None = None
    options: tuple[FactoryOption, ...] = ()

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GroupGameFactory:
        """Builds a group game factory from a response payload.

        Args:
            payload (dict[str, Any]): The payload of a
                `GROUP_FACTORY_GET_RESPONSE` message.

        Returns:
            GroupGameFactory: The built snapshot.
        """
        return cls(
            group_id=_as_str(payload.get("group_id")),
            factory_id=_as_str(payload.get("factory_id")),
            template_id=_as_str(payload.get("template_id")) or None,
            options=_factory_options(payload.get("options")),
        )


def _factory_options(options: Any) -> tuple[FactoryOption, ...]:
    """Converts the options of a factory read from a response payload.

    Args:
        options (Any): The raw `options` array of the payload.

    Returns:
        tuple[FactoryOption, ...]: The options, in their order of definition.
    """
    if not isinstance(options, list):
        return ()
    return tuple(
        FactoryOption.from_payload(item) for item in options if isinstance(item, dict)
    )
