"""Data objects mirroring the information provided by the multiplayer server.

Every class of this module is an immutable snapshot of a payload received from
the multiplayer server. The `from_payload` builders are tolerant: a missing or
malformed field falls back to a neutral value instead of raising, because the
protocol allows the server to omit optional fields and to add unknown ones.
"""

from dataclasses import dataclass, field
from typing import Any

from .constants import (
    AccessLevel,
    GameColor,
    GameState,
    ParticipationRole,
    UserRole,
)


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
    """

    name: str
    host: str
    port: int
    unencrypted_port: int | None = None
    use_tls: bool = False
    password_required: bool = False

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
        hidden (bool): Whether the server is hidden on the network.
        persistence_periodicity (int): The periodicity of automatic
            persistence in seconds.
        server_password_set (bool): Whether a server password is set.
    """

    user_registration_enabled: bool = True
    orphan_games_allowed: bool = True
    unauthenticated_game_creation_allowed: bool = True
    unauthenticated_player_join_allowed: bool = True
    unauthenticated_observer_join_allowed: bool = True
    participants_visible_to_all: bool = False
    hidden: bool = False
    persistence_periodicity: int = 0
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
            hidden=bool(payload.get("hidden", defaults.hidden)),
            persistence_periodicity=_as_int(
                payload.get(
                    "persistence_periodicity", defaults.persistence_periodicity
                )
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
    """

    group_id: str
    name: str
    games_count: int = 0
    requires_password: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GroupSummary:
        """Builds a group summary from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `groups` array of a
                `GROUP_LIST_RESPONSE` message.

        Returns:
            GroupSummary: The built snapshot.
        """
        return cls(
            group_id=_as_str(payload.get("group_id")),
            name=_as_str(payload.get("name")),
            games_count=_as_int(payload.get("games_count")),
            requires_password=bool(payload.get("requires_password", False)),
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
    """

    username: str
    role: UserRole = UserRole.PLAYER
    managed_groups: tuple[str, ...] = ()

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
class PlayerRecord:
    """A player known by the multiplayer server.

    Attributes:
        player_id (str): The unique identifier of the player.
        name (str): The name of the player.
        connected (bool): Whether the player is attached to an active session.
        is_persistent (bool): Whether the player belongs to a user account.
        games (tuple[GameParticipation, ...]): The games the player takes part
            in.
    """

    player_id: str
    name: str
    connected: bool = False
    is_persistent: bool = False
    games: tuple[GameParticipation, ...] = field(default_factory=tuple)

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> PlayerRecord:
        """Builds a player record from a response payload.

        Args:
            payload (dict[str, Any]): One entry of the `players` array of a
                `PLAYER_LIST_ALL_RESPONSE` message.

        Returns:
            PlayerRecord: The built snapshot.
        """
        games = payload.get("games")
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
        )
