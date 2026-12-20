"""Exchanges between the frontend and a multiplayer server.

This module wraps `multiplayer.client.GameClient` into a single object holding
the whole state of the dialogue with one multiplayer server: the connection
itself, the current access level, the authenticated user and the spontaneous
notifications sent by the server.

Every method of `FrontendSession` is blocking, because the underlying client
uses blocking sockets. The user interface therefore calls them from a worker
thread, which keeps the interface responsive while a request is in flight.
"""

import logging
import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from multiplayer.client import GameClient
from multiplayer.exceptions import (
    MultiplayerError,
    PasswordError,
    PlayerNotFoundError,
    UserNotFoundError,
)

from .constants import (
    DEFAULT_DISCOVERY_GROUP,
    DEFAULT_DISCOVERY_PORT,
    DEFAULT_SERVER_HOST,
    DEFAULT_SERVER_PORT,
    DISCOVERY_STEP_TIMEOUT,
    DISCOVERY_TIMEOUT,
    DISRUPTIVE_REQUEST_TIMEOUT,
    FEATURE_GAME_FACTORY,
    FEATURE_PLAYER_FACTORY,
    REQUEST_TIMEOUT,
    WATCHED_NOTIFICATIONS,
    AccessLevel,
    Command,
    GameAction,
    ParticipationRole,
    ServerAction,
    TemplateKind,
    UserRole,
)
from .exceptions import ServerCommunicationError
from .models import (
    DiscoveredServer,
    GameFactory,
    GameSummary,
    GroupGameFactory,
    GroupSummary,
    OptionDefinition,
    OptionValue,
    PlayerRecord,
    PlayerTemplate,
    ServerConfig,
    ServerInfo,
    TemplateSummary,
    UserAccount,
)

logger = logging.getLogger(__name__)

# Maximum number of notifications kept while the interface does not read them.
NOTIFICATION_QUEUE_SIZE = 500

# Error codes associated with the typed exceptions of the multiplayer library.
_PASSWORD_ERROR_CODE = "INVALID_CREDENTIALS"
_PLAYER_ERROR_CODE = "PLAYER_NOT_FOUND"
_USER_ERROR_CODE = "USER_NOT_FOUND"

# Error code used when the server could not be reached or did not answer.
_CONNECTION_ERROR_CODE = "CONNECTION_LOST"

# Error code used when the server does not offer a protocol feature.
UNSUPPORTED_FEATURE_CODE = "UNSUPPORTED_FEATURE"

# Settings whose modification makes the server disconnect every client.
DISRUPTIVE_SETTINGS = frozenset({"name", "server_password"})

# Fragments of the messages of the server refusing a player already taking
# part in a game (error code `ALREADY_IN_GAME`), which the client library does
# not expose: the first one when the game is the requested one, the second one
# when it is another game.
_ALREADY_IN_THIS_GAME = "already in this game"
_ALREADY_IN_ANOTHER_GAME = "another game"

# Fragment of the message of the server refusing to reset the state of a
# player taking part in a game (error code `ALREADY_IN_GAME`).
_RESET_IN_A_GAME = "takes part in a game"


class _FrontendClient(GameClient):
    """Bridge clients whose login helper drops the optional AUTH_RESPONSE email."""

    login_email: str | None = None

    def _exchange(
        self, command: str, payload: dict[str, Any], timeout: float = 10.0
    ) -> dict[str, Any]:
        response = super()._exchange(command, payload, timeout)
        if command == Command.USER_LOGIN.value and response.get("success") is True:
            email = response.get("email")
            self.login_email = email if isinstance(email, str) else None
        return response


class FrontendSession:
    """Holds the dialogue between the frontend and one multiplayer server.

    The session is created disconnected. Calling `connect` opens the
    connection and brings the frontend to the `BASE` access level; calling
    `login` authenticates a user and raises the access level according to the
    role of that user.

    A player of the multiplayer server takes part in a single game, as a
    player or as a spectator. The session therefore owns one player per
    participation: joining a game uses a player of the session taking part in
    no game, whose `static_state` and `dynamic_state` are emptied first so
    that a former game does not disturb the new one, and creates a new player
    when there is none. The players of an
    authenticated user are recorded by the server in the `players_id` of the
    account, and attached again to the session at the next logins.

    Attributes:
        host (str): The address of the server the session talks to.
        port (int): The TCP port of the server the session talks to.
        use_tls (bool): Whether the connection is secured with TLS 1.3.
        server_name (str): The readable name of the server, when known.
        server_instance_id (str | None): The permanent identifier of the
            server, announced before any authentication. It is `None` while
            disconnected, or when the server is too old to announce one.
        server_library_version (str | None): The version of the `multiplayer`
            library used by the server, announced before any authentication.
            It is `None` while disconnected, or when the server does not
            provide this information.
    """

    def __init__(self, client_factory: Callable[..., GameClient] = _FrontendClient):
        """Initializes an empty session.

        Args:
            client_factory (Callable[..., GameClient]): The callable building
                the protocol client. It is called with the `host`, `port` and
                `use_tls` keyword arguments. Defaults to
                the email-aware multiplayer client.
        """
        self.__id: str = str(uuid.uuid4())
        self.__client_factory: Callable[..., GameClient] = client_factory
        self.__client: GameClient | None = None
        self.__connection_id: str | None = None
        self.__lock: threading.RLock = threading.RLock()
        self.__notifications: queue.Queue[dict[str, Any]] = queue.Queue(
            maxsize=NOTIFICATION_QUEUE_SIZE
        )
        self.__access_level: AccessLevel = AccessLevel.OPEN
        self.__user: UserAccount | None = None
        # Every player of the session, in the order it was obtained.
        self.__players: list[str] = []
        # The players of the authenticated account, detached at the logout.
        self.__account_players: set[str] = set()
        # The players known to take part in no game, reusable for a new game.
        self.__free_players: list[str] = []
        # The players attached at the login, whose games are not known yet.
        self.__unverified_players: list[str] = []
        # The player and the role of each game known to be joined.
        self.__game_players: dict[str, tuple[str, ParticipationRole]] = {}
        self.__server_password: str | None = None
        self.__subscribed_groups: set[str] = set()
        self.host: str = DEFAULT_SERVER_HOST
        self.port: int = DEFAULT_SERVER_PORT
        self.use_tls: bool = False
        self.server_name: str = ""
        self.server_instance_id: str | None = None
        self.server_library_version: str | None = None

    # ------------------------------------------------------------------ #
    # Read-only properties
    # ------------------------------------------------------------------ #
    @property
    def ID(self) -> str:
        """The unique identifier of the session.

        Returns:
            str: The identifier generated when the session was created.
        """
        return self.__id

    @property
    def connection_id(self) -> str | None:
        """The unique identifier of the current connection to the server.

        The server ends every participation of a session in the games when
        its connection closes, so this identifier tells whether a game joined
        earlier was joined through the current connection.

        Returns:
            str | None: The identifier generated when the connection was
            opened, or `None` when the frontend is not connected.
        """
        return self.__connection_id

    @property
    def is_connected(self) -> bool:
        """Whether the frontend is connected to a multiplayer server.

        Returns:
            bool: `True` when a connection is currently open.
        """
        client = self.__client
        return client is not None and client.is_connected

    @property
    def access_level(self) -> AccessLevel:
        """The current access level of the frontend.

        Returns:
            AccessLevel: `AccessLevel.OPEN` when the frontend is not
            connected, and the level granted by the server otherwise.
        """
        if not self.is_connected:
            return AccessLevel.OPEN
        return self.__access_level

    @property
    def user(self) -> UserAccount | None:
        """The authenticated user, when the frontend is authenticated.

        Returns:
            UserAccount | None: The authenticated account, or `None` when no
            user is authenticated.
        """
        return self.__user

    @property
    def username(self) -> str | None:
        """The name of the authenticated user.

        Returns:
            str | None: The account name, or `None` when no user is
            authenticated.
        """
        return self.__user.username if self.__user is not None else None

    @property
    def role(self) -> UserRole | None:
        """The role of the authenticated user.

        Returns:
            UserRole | None: The role of the account, or `None` when no user
            is authenticated.
        """
        return self.__user.role if self.__user is not None else None

    @property
    def player_ids(self) -> tuple[str, ...]:
        """The identifiers of the players of the session.

        A player takes part in a single game, so the session owns one player
        per game joined, plus the players taking part in no game yet. When a
        user is authenticated, they include the players of the account
        attached by the server at the login.

        Returns:
            tuple[str, ...]: The identifiers, in the order the players were
            obtained.
        """
        return tuple(self.__players)

    def player_of_game(self, game_id: str) -> str | None:
        """Returns the player of the session taking part in a game.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            str | None: The identifier of the player, or `None` when the
            session is not known to take part in the game.
        """
        known = self.__game_players.get(game_id)
        return known[0] if known is not None else None

    def participations(self) -> dict[str, ParticipationRole]:
        """Returns the games the players of the session are known to take part in.

        Returns:
            dict[str, ParticipationRole]: The role held in each game, indexed
            by game identifier.
        """
        return {game_id: role for game_id, (_, role) in self.__game_players.items()}

    def remember_participation(
        self, game_id: str, player_id: str, role: ParticipationRole
    ) -> None:
        """Records that a player of the session takes part in a game.

        The interface calls this method when the participants published by
        the server reveal the game of a player attached at the login, so that
        the game can be left and the player is not used for another game.

        Args:
            game_id (str): The identifier of the game.
            player_id (str): The identifier of the player of the session.
            role (ParticipationRole): The role held by the player.
        """
        if not game_id or player_id not in self.__players:
            return
        self._mark_busy(player_id)
        self.__game_players[game_id] = (player_id, role)

    def forget_participation(self, game_id: str) -> None:
        """Records that the session no longer takes part in a game.

        The interface calls this method when the participants published by
        the server no longer list the player of the session, for example
        after a ban. The player takes part in no game anymore, so it may be
        used for another game.

        Args:
            game_id (str): The identifier of the game.
        """
        known = self.__game_players.pop(game_id, None)
        if known is not None:
            self._release(known[0])

    def _mark_busy(self, player_id: str) -> None:
        """Records that a player takes part in a game.

        Args:
            player_id (str): The identifier of the player.
        """
        if player_id in self.__free_players:
            self.__free_players.remove(player_id)
        if player_id in self.__unverified_players:
            self.__unverified_players.remove(player_id)

    def _release(self, player_id: str) -> None:
        """Records that a player of the session takes part in no game.

        Args:
            player_id (str): The identifier of the player.
        """
        if player_id not in self.__players:
            return
        if player_id in self.__unverified_players:
            self.__unverified_players.remove(player_id)
        if player_id not in self.__free_players:
            self.__free_players.append(player_id)

    def _forget_players(self, player_ids: set[str] | None = None) -> None:
        """Forgets players of the session, or every one of them.

        Args:
            player_ids (set[str] | None): The players to forget. When `None`,
                every player of the session is forgotten. Defaults to `None`.
        """
        if player_ids is None:
            player_ids = set(self.__players)
        self.__players = [pid for pid in self.__players if pid not in player_ids]
        self.__free_players = [
            pid for pid in self.__free_players if pid not in player_ids
        ]
        self.__unverified_players = [
            pid for pid in self.__unverified_players if pid not in player_ids
        ]
        self.__account_players -= player_ids
        self.__game_players = {
            game_id: known
            for game_id, known in self.__game_players.items()
            if known[0] not in player_ids
        }

    @property
    def server_password(self) -> str | None:
        """The password used to reach the `BASE` level, when one was needed.

        Returns:
            str | None: The server password, or `None` when the server does
            not require one.
        """
        return self.__server_password

    @property
    def supports_player_factory(self) -> bool:
        """Whether the server offers the player creation templates.

        The templates and the player creation forms belong to the revision
        2.1 of the protocol, announced by the server when the connection
        opens.

        Returns:
            bool: `True` when the server announced the `player_factory`
            feature.
        """
        client = self.__client
        if client is None or not client.is_connected:
            return False
        features = getattr(client, "server_features", ())
        return FEATURE_PLAYER_FACTORY in features

    def _require_player_factory(self) -> None:
        """Checks that the server offers the player creation templates.

        Raises:
            ServerCommunicationError: If the server does not offer them, so
                that the request is not sent.
        """
        if not self.supports_player_factory:
            raise ServerCommunicationError(
                f"The server {self.host}:{self.port} does not offer the player "
                f"creation templates (protocol feature "
                f"'{FEATURE_PLAYER_FACTORY}').",
                UNSUPPORTED_FEATURE_CODE,
            )

    @property
    def supports_game_factory(self) -> bool:
        """Whether the server offers the game creation templates.

        The game creation templates and the game creation forms of the groups
        belong to the revision 2.1 of the protocol, announced by the server
        when the connection opens.

        Returns:
            bool: `True` when the server announced the `game_factory`
            feature.
        """
        client = self.__client
        if client is None or not client.is_connected:
            return False
        features = getattr(client, "server_features", ())
        return FEATURE_GAME_FACTORY in features

    def _require_game_factory(self) -> None:
        """Checks that the server offers the game creation templates.

        Raises:
            ServerCommunicationError: If the server does not offer them, so
                that the request is not sent.
        """
        if not self.supports_game_factory:
            raise ServerCommunicationError(
                f"The server {self.host}:{self.port} does not offer the game "
                f"creation templates (protocol feature "
                f"'{FEATURE_GAME_FACTORY}').",
                UNSUPPORTED_FEATURE_CODE,
            )

    def _require_templates(self, kind: TemplateKind) -> dict[str, Any]:
        """Checks that the server offers a kind of templates.

        Args:
            kind (TemplateKind): The kind of templates requested.

        Returns:
            dict[str, Any]: The arguments selecting that kind in a
            `FACTORY_TEMPLATE_*` request. The player creation templates are
            the default kind of the protocol, so no argument is sent for
            them, which keeps the requests understood by any server of the
            revision 2.1.

        Raises:
            ServerCommunicationError: If the server does not offer that kind
                of templates, so that the request is not sent.
        """
        if kind is TemplateKind.GAME:
            self._require_game_factory()
            return {"factory_type": kind.value}
        self._require_player_factory()
        return {}

    # ------------------------------------------------------------------ #
    # Requests
    # ------------------------------------------------------------------ #
    def _request(
        self,
        command: Command,
        _timeout: float = REQUEST_TIMEOUT,
        _refusal_level: int = logging.WARNING,
        **arguments: Any,
    ) -> dict[str, Any]:
        """Sends a request to the server and returns its payload.

        Args:
            command (Command): The protocol command to send.
            _timeout (float): Maximum time to wait for the response, in
                seconds. Defaults to ten seconds.
            _refusal_level (int): The logging level of a refusal of the
                server, lowered when the refusal is an expected answer.
                Defaults to `logging.WARNING`.
            **arguments: The payload of the request. Arguments whose value is
                `None` are dropped, except when the command documents `None`
                as a meaningful value.

        Returns:
            dict[str, Any]: The payload of the response.

        Raises:
            ServerCommunicationError: If the frontend is not connected, if
                the request cannot be sent, or if the server reports the
                request as unsuccessful. The `error_code` attribute is set to
                `"CONNECTION_LOST"` when no answer could be read at all.
        """
        client = self.__client
        if client is None or not client.is_connected:
            raise ServerCommunicationError(
                f"The frontend is not connected to a multiplayer server, so the "
                f"request '{command.value}' cannot be sent.",
                _CONNECTION_ERROR_CODE,
            )
        try:
            with self.__lock:
                payload = client.send_request(
                    command.value, timeout=_timeout, **arguments
                )
        # A refusal is an expected answer of the server, reported to the user:
        # it is logged without its traceback, kept for the network failures.
        except PasswordError as exc:
            logger.warning("The request '%s' was refused: %s", command.value, exc)
            raise ServerCommunicationError(str(exc), _PASSWORD_ERROR_CODE) from exc
        except PlayerNotFoundError as exc:
            logger.warning("The request '%s' was refused: %s", command.value, exc)
            raise ServerCommunicationError(str(exc), _PLAYER_ERROR_CODE) from exc
        except UserNotFoundError as exc:
            logger.warning("The request '%s' was refused: %s", command.value, exc)
            raise ServerCommunicationError(str(exc), _USER_ERROR_CODE) from exc
        except MultiplayerError as exc:
            logger.log(
                _refusal_level, "The request '%s' was refused: %s", command.value, exc
            )
            raise ServerCommunicationError(str(exc)) from exc
        except (ConnectionError, OSError) as exc:
            logger.exception("The request '%s' could not be sent.", command.value)
            raise ServerCommunicationError(
                f"The request '{command.value}' could not be sent to "
                f"{self.host}:{self.port}: {exc}",
                _CONNECTION_ERROR_CODE,
            ) from exc
        else:
            return payload

    @staticmethod
    def _clean(arguments: dict[str, Any]) -> dict[str, Any]:
        """Removes the arguments left unset by the caller.

        Args:
            arguments (dict[str, Any]): The candidate request payload.

        Returns:
            dict[str, Any]: The payload without its `None` values.
        """
        return {key: value for key, value in arguments.items() if value is not None}

    # ------------------------------------------------------------------ #
    # Discovery
    # ------------------------------------------------------------------ #
    @staticmethod
    def discover(
        timeout: float = DISCOVERY_TIMEOUT,
        step_timeout: float = DISCOVERY_STEP_TIMEOUT,
        multicast_group: str = DEFAULT_DISCOVERY_GROUP,
        multicast_port: int = DEFAULT_DISCOVERY_PORT,
    ) -> list[DiscoveredServer]:
        """Searches for multiplayer servers on the local network.

        The search sends discovery datagrams repeatedly until at least one
        server answers or until the timeout expires, so that a server started
        after the beginning of the search is still found.

        Args:
            timeout (float): Maximum duration of the whole search, in seconds.
                Defaults to one minute.
            step_timeout (float): Duration of a single discovery attempt, in
                seconds. Defaults to two seconds.
            multicast_group (str): The multicast address to query.
            multicast_port (int): The multicast UDP port to query.

        Returns:
            list[DiscoveredServer]: The servers found, in the order the
            answers were received. The list is empty when no server answered.
        """
        deadline = time.monotonic() + max(timeout, step_timeout)
        found: list[DiscoveredServer] = []
        while True:
            try:
                answers = GameClient.discover(
                    timeout=step_timeout,
                    multicast_group=multicast_group,
                    multicast_port=multicast_port,
                )
            except OSError as exc:
                logger.warning("The discovery request could not be sent: %s", exc)
                answers = []
            found = [
                DiscoveredServer.from_payload(answer)
                for answer in answers
                if answer.get("port")
            ]
            if found or time.monotonic() >= deadline:
                return found

    # ------------------------------------------------------------------ #
    # Connection
    # ------------------------------------------------------------------ #
    def connect(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool = False,
        password: str | None = None,
        name: str = "",
    ) -> None:
        """Connects the frontend to a multiplayer server.

        The server password is presented when one is provided. The access
        level reached by a successful connection is at least `BASE`.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether to secure the connection with TLS 1.3.
                Defaults to `False`.
            password (str | None): The server password, when the server
                requires one. Defaults to `None`.
            name (str): The readable name of the server, when already known
                (for example from a discovery answer). Defaults to `""`.

        Raises:
            ValueError: If the address is empty or the port is out of range.
            ServerCommunicationError: If the connection cannot be established,
                if the server password is refused, or if the server refuses
                the requests of the `BASE` level.
        """
        if not host:
            raise ValueError("A server address is required to connect.")
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"Invalid TCP port: {port}.")

        self.disconnect()
        client = self.__client_factory(host=host, port=port, use_tls=use_tls)
        try:
            client.connect()
        except (ConnectionError, OSError) as exc:
            logger.exception("The connection to the server failed.")
            raise ServerCommunicationError(
                f"Cannot connect to {host}:{port}: {exc}"
            ) from exc

        self.__client = client
        self.__connection_id = str(uuid.uuid4())
        self.host = host
        self.port = port
        self.use_tls = use_tls
        self.server_name = name
        # A server older than revision 2.4 does not announce any identifier.
        instance_id = getattr(client, "server_instance_id", None)
        self.server_instance_id = instance_id if isinstance(instance_id, str) else None
        library_version = getattr(client, "server_library_version", None)
        self.server_library_version = (
            library_version if isinstance(library_version, str) and library_version else None
        )
        self.__access_level = AccessLevel.OPEN
        self.__user = None
        self._forget_players()
        self.__server_password = None
        self.__subscribed_groups.clear()
        self._register_notifications(client)

        try:
            if password:
                payload = self._request(Command.SERVER_AUTH, password=password)
                self.__access_level = AccessLevel.from_name(
                    payload.get("access_level")
                )
                self.__server_password = password
            else:
                self.__access_level = AccessLevel.BASE
            self._check_base_access()
        except ServerCommunicationError:
            self.disconnect()
            raise

    def _check_base_access(self) -> None:
        """Verifies that the frontend actually reached the `BASE` level.

        A server protected by a password leaves an unauthenticated client at
        the `OPEN` level, which refuses every listing request. Listing the
        groups is the cheapest way to detect that situation right after the
        connection instead of failing later.

        Raises:
            ServerCommunicationError: If the request of the `BASE` level is
                refused by the server.
        """
        self._request(Command.GROUP_LIST)
        self.__access_level = max(self.__access_level, AccessLevel.BASE)

    def disconnect(self) -> None:
        """Disconnects the frontend from the multiplayer server.

        Calling this method when the frontend is not connected has no effect.
        """
        client = self.__client
        self.__client = None
        self.__connection_id = None
        self.server_instance_id = None
        self.server_library_version = None
        self.__access_level = AccessLevel.OPEN
        self.__user = None
        self._forget_players()
        self.__server_password = None
        self.__subscribed_groups.clear()
        if client is None:
            return
        try:
            client.disconnect()
        except OSError as exc:
            logger.warning("The connection could not be closed cleanly: %s", exc)

    # ------------------------------------------------------------------ #
    # Notifications
    # ------------------------------------------------------------------ #
    def _register_notifications(self, client: GameClient) -> None:
        """Subscribes the session to the notifications of the server.

        Args:
            client (GameClient): The client to subscribe.
        """
        for notification_type in WATCHED_NOTIFICATIONS:
            client.on_notification(notification_type, self._collect_notification)

    def _collect_notification(self, message: dict[str, Any]) -> None:
        """Stores a notification received from the server.

        This method is called from the receiving thread of the protocol
        client, so it only queues the message: the user interface reads the
        queue from its own thread.

        Args:
            message (dict[str, Any]): The notification message.
        """
        try:
            self.__notifications.put_nowait(message)
        except queue.Full:
            logger.warning("The notification queue is full: a message is dropped.")

    def pop_notifications(self) -> list[dict[str, Any]]:
        """Returns the notifications received since the last call.

        Returns:
            list[dict[str, Any]]: The pending notification messages, in the
            order they were received.
        """
        messages: list[dict[str, Any]] = []
        while True:
            try:
                messages.append(self.__notifications.get_nowait())
            except queue.Empty:
                return messages

    # ------------------------------------------------------------------ #
    # Authentication and accounts
    # ------------------------------------------------------------------ #
    def login(self, username: str, password: str) -> UserAccount:
        """Authenticates a user against the multiplayer server.

        Args:
            username (str): The name of the account.
            password (str): The password of the account.

        Returns:
            UserAccount: The authenticated account.

        Raises:
            ValueError: If the name or the password is empty.
            ServerCommunicationError: If the frontend is not connected or if
                the server refuses the credentials.
        """
        if not username or not password:
            raise ValueError("A user name and a password are required to log in.")
        client = self.__client
        if client is None or not client.is_connected:
            raise ServerCommunicationError(
                "The frontend is not connected to a multiplayer server, so no "
                "user can be authenticated."
            )
        try:
            with self.__lock:
                user = client.login(username, password)
                email = getattr(user, "email", "") or ""
                if isinstance(client, _FrontendClient):
                    email = client.login_email or email
                    client.login_email = None
        # Refused credentials are an expected answer of the server, reported to
        # the user: they are logged without their traceback.
        except PasswordError as exc:
            logger.warning("The authentication of '%s' failed: %s", username, exc)
            raise ServerCommunicationError(str(exc), _PASSWORD_ERROR_CODE) from exc
        except UserNotFoundError as exc:
            logger.warning("The authentication of '%s' failed: %s", username, exc)
            raise ServerCommunicationError(str(exc), _USER_ERROR_CODE) from exc
        except MultiplayerError as exc:
            logger.warning("The authentication of '%s' failed: %s", username, exc)
            raise ServerCommunicationError(str(exc)) from exc
        except (ConnectionError, OSError) as exc:
            logger.exception("The authentication of '%s' failed.", username)
            raise ServerCommunicationError(
                f"The authentication request could not be sent to "
                f"{self.host}:{self.port}: {exc}"
            ) from exc
        else:
            role = UserRole.from_name(user.role.name)
            account = UserAccount(
                username=user.username,
                role=role,
                managed_groups=tuple(user.groups_id),
                email=email,
            )
            self.__user = account
            # The server attaches the active players of the account to the
            # session, next to the players created before the login. Each one
            # may take part in a game joined during a former connection, which
            # is only known once the participants of that game are read, so
            # they are only used for a new game after the others.
            for player_id in user.players_id:
                if player_id in self.__players:
                    continue
                self.__players.append(player_id)
                self.__unverified_players.append(player_id)
            self.__account_players.update(user.players_id)
            self.__access_level = role.access_level
            return account

    def logout(self) -> None:
        """Ends the authenticated session, keeping the connection open.

        The frontend goes back to the `BASE` access level.

        Raises:
            ServerCommunicationError: If the frontend is not connected or if
                the server refuses the request.
        """
        self._request(Command.USER_LOGOUT)
        # The server detaches the players of the account from the session,
        # leaving them in their games, and keeps the players created before
        # the login.
        self._forget_players(set(self.__account_players))
        self.__user = None
        self.__access_level = AccessLevel.BASE

    def create_account(
        self,
        username: str,
        password: str,
        *,
        email: str | None = None,
        role: UserRole | None = None,
    ) -> str:
        """Creates a user account on the multiplayer server.

        A frontend at the `BASE` level may only create an account with the
        `PLAYER` role, and only when the server allows account creation. A
        frontend at the `ADMIN` level may create an account with any role.

        Args:
            username (str): The name of the account to create.
            password (str): The password of the account to create.
            email (str | None): The email address of the account. Defaults to
                `None`.
            role (UserRole | None): The role of the account. When `None`, the
                server applies the `PLAYER` role. Defaults to `None`.

        Returns:
            str: The name of the created account.

        Raises:
            ValueError: If the name or the password is empty.
            ServerCommunicationError: If the server refuses the creation, for
                example when the name is already taken or when account
                creation is disabled.
        """
        if not username or not password:
            raise ValueError(
                "A user name and a password are required to create an account."
            )
        payload = self._request(
            Command.USER_CREATE,
            **self._clean(
                {
                    "username": username,
                    "password": password,
                    "email": email,
                    "role": role.value if role is not None else None,
                }
            ),
        )
        return payload.get("username", username)

    def update_profile(
        self,
        *,
        password: str | None = None,
        email: str | None = None,
        username: str | None = None,
        role: UserRole | None = None,
    ) -> None:
        """Updates a user account on the multiplayer server.

        An account other than the authenticated one, as well as the role of
        any account, may only be updated by a server administrator. The
        protocol offers no way to rename an account.

        Args:
            password (str | None): The new password. Defaults to `None`.
            email (str | None): The new email address. Defaults to `None`.
            username (str | None): The account to update. When `None`, the
                authenticated account is updated. Defaults to `None`.
            role (UserRole | None): The new role of the account. Defaults to
                `None`, which leaves the role unchanged.

        Raises:
            ValueError: If no account can be determined, or if neither a
                password, an email address nor a role is provided.
            ServerCommunicationError: If the server refuses the update.
        """
        target = username or self.username
        if not target:
            raise ValueError(
                "No account to update: no user is authenticated and no user "
                "name was provided."
            )
        if password is None and email is None and role is None:
            raise ValueError(
                "Nothing to update: neither a password, an email address nor "
                "a role was provided."
            )
        self._request(
            Command.USER_UPDATE,
            **self._clean(
                {
                    "username": target,
                    "password": password,
                    "email": email,
                    "role": role.value if role is not None else None,
                }
            ),
        )
        if email is not None and self.__user is not None and target == self.__user.username:
            self.__user = replace(self.__user, email=email)

    def delete_account(self, username: str) -> None:
        """Deletes a user account from the multiplayer server.

        Only a server administrator may issue this request, and the server
        refuses to delete the account of the administrator issuing it.

        Args:
            username (str): The account to delete.

        Raises:
            ValueError: If the account name is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        if not username:
            raise ValueError("An account name is required to delete an account.")
        self._request(Command.USER_DELETE, username=username)

    def set_group_administration(
        self,
        username: str,
        group_ids: tuple[str, ...],
        role: UserRole | None = None,
    ) -> None:
        """Assigns the groups administered by a user account.

        The whole set of administered groups is replaced, as the protocol
        offers no request adding a single group to an account. Only a server
        administrator may issue this request.

        Args:
            username (str): The account to update.
            group_ids (tuple[str, ...]): The identifiers of every group the
                account administers afterwards.
            role (UserRole | None): The role to assign to the account, needed
                when the account does not administer groups yet. Defaults to
                `None`, which leaves the role unchanged.

        Raises:
            ValueError: If the account name is empty.
            ServerCommunicationError: If the server refuses the update, which
                happens below the `ADMIN` access level.
        """
        if not username:
            raise ValueError(
                "An account name is required to assign the administered groups."
            )
        self._request(
            Command.USER_UPDATE,
            **self._clean(
                {
                    "username": username,
                    "managed_groups": list(group_ids),
                    "role": role.value if role is not None else None,
                }
            ),
        )

    def list_users(self) -> list[UserAccount]:
        """Lists the users currently connected to the multiplayer server.

        Returns:
            list[UserAccount]: The connected accounts.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens when the access level of the frontend is too low.
        """
        payload = self._request(Command.USER_LIST)
        users = payload.get("users")
        if not isinstance(users, list):
            return []
        return [
            UserAccount.from_payload(item) for item in users if isinstance(item, dict)
        ]

    def list_all_users(self) -> list[UserAccount]:
        """Lists every user account registered on the multiplayer server.

        Returns:
            list[UserAccount]: The registered accounts.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens before the client passes the server password.
        """
        payload = self._request(Command.USER_LIST_ALL)
        users = payload.get("users")
        if not isinstance(users, list):
            return []
        accounts = []
        for item in users:
            if not isinstance(item, dict):
                continue
            account = UserAccount.from_payload(item)
            if self.__user is not None and account.username == self.__user.username:
                # Public listings omit email. An explicit empty address clears it.
                self.__user = (
                    account if "email" in item else replace(account, email=self.__user.email)
                )
                self.__access_level = account.access_level
            accounts.append(account)
        return accounts

    def list_all_players(self) -> list[PlayerRecord]:
        """Lists every player known by the multiplayer server.

        Returns:
            list[PlayerRecord]: The players, with the games they take part in.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens below the `ADMIN` access level.
        """
        payload = self._request(Command.PLAYER_LIST_ALL)
        players = payload.get("players")
        if not isinstance(players, list):
            return []
        return [
            PlayerRecord.from_payload(item)
            for item in players
            if isinstance(item, dict)
        ]

    def create_player(self, name: str) -> str:
        """Creates a player in the session.

        A player is required to join or watch a game, and takes part in a
        single game. When a user is authenticated, the server records the
        created player in the active players of the account, so that it is
        attached again to the session at the next logins.

        Args:
            name (str): The name of the player to create.

        Returns:
            str: The identifier of the created player, or `""` when the server
            did not return one.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the creation.
        """
        if not name:
            raise ValueError("A player name is required to create a player.")
        payload = self._request(Command.PLAYER_CREATE, name=name)
        player_id = payload.get("player_id")
        if not isinstance(player_id, str) or not player_id:
            return ""
        if player_id not in self.__players:
            self.__players.append(player_id)
        if self.__user is not None:
            self.__account_players.add(player_id)
        self._release(player_id)
        return player_id

    # ------------------------------------------------------------------ #
    # Groups
    # ------------------------------------------------------------------ #
    def list_groups(self) -> list[GroupSummary]:
        """Lists the groups available on the multiplayer server.

        Returns:
            list[GroupSummary]: The groups published by the server.

        Raises:
            ServerCommunicationError: If the server refuses the request.
        """
        payload = self._request(Command.GROUP_LIST)
        groups = payload.get("groups")
        if not isinstance(groups, list):
            return []
        return [
            GroupSummary.from_payload(item)
            for item in groups
            if isinstance(item, dict)
        ]

    def create_group(
        self,
        name: str,
        *,
        password: str | None = None,
        attributes: dict[str, Any] | None = None,
        game_factory_template_id: str | None = None,
    ) -> str:
        """Creates a group of games on the multiplayer server.

        Args:
            name (str): The name of the group to create.
            password (str | None): The password protecting the group.
                Defaults to `None`.
            attributes (dict[str, Any] | None): The custom attributes of the
                group. Defaults to `None`.
            game_factory_template_id (str | None): The game creation template
                whose options build the form filled to create each game of
                the group. When `None`, the group has no such form. Defaults
                to `None`.

        Returns:
            str: The identifier of the created group.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the creation,
                which happens below the `ADMIN` access level or when the
                template does not exist, or if a template is requested from
                a server that does not offer them.
        """
        if not name:
            raise ValueError("A group name is required to create a group.")
        if game_factory_template_id:
            self._require_game_factory()
        payload = self._request(
            Command.GROUP_CREATE,
            **self._clean(
                {
                    "name": name,
                    "password": password or None,
                    "attributes": attributes,
                    "game_factory_template_id": game_factory_template_id or None,
                }
            ),
        )
        return payload.get("group_id", "")

    def get_group_game_factory(
        self, group_id: str, *, group_password: str | None = None
    ) -> GroupGameFactory:
        """Reads the game creation form of a group.

        The server computes, for each option, the values already held by the
        games of the group and the value proposed to this session. A
        successful request also subscribes the session to the
        `GAME_CREATION_FACTORY_UPDATED` notifications of the group, which
        announce the values taken or freed by the other games meanwhile. A
        session follows the form of a single group at a time.

        Args:
            group_id (str): The identifier of the group.
            group_password (str | None): The password of the group. Defaults
                to `None`.

        Returns:
            GroupGameFactory: The options of the form.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server does not offer the game
                creation templates, or refuses the request, for example when
                the password is wrong or the group has no game factory.
        """
        if not group_id:
            raise ValueError("A group identifier is required to read its factory.")
        self._require_game_factory()
        payload = self._request(
            Command.GROUP_FACTORY_GET,
            **self._clean(
                {"group_id": group_id, "group_password": group_password or None}
            ),
        )
        factory = GroupGameFactory.from_payload(payload)
        if not factory.group_id:
            factory = GroupGameFactory(
                group_id, factory.factory_id, factory.template_id, factory.options
            )
        return factory

    def set_group_game_factory(
        self,
        group_id: str,
        template_id: str | None,
        *,
        group_password: str | None = None,
    ) -> bool:
        """Replaces or removes the game creation template of a group.

        The group receives a copy of the options of the template. The server
        only accepts a template while the group holds no game, but removing
        it remains possible afterwards.

        Args:
            group_id (str): The identifier of the group.
            template_id (str | None): The game creation template to apply, or
                `None` to remove the template of the group.
            group_password (str | None): The password of the group. Defaults
                to `None`.

        Returns:
            bool: `True` when the group has a game creation form afterwards.

        Raises:
            ValueError: If the group identifier is empty.
            ServerCommunicationError: If the server does not offer the game
                creation templates, or refuses the change, for example when
                the group already holds games or below the administration
                level of the group.
        """
        if not group_id:
            raise ValueError("A group identifier is required to set its factory.")
        self._require_game_factory()
        arguments: dict[str, Any] = {
            "group_id": group_id,
            # `None` is meaningful here: it removes the template of the group.
            "template_id": template_id or None,
        }
        if group_password:
            arguments["group_password"] = group_password
        payload = self._request(Command.GROUP_FACTORY_SET, **arguments)
        return bool(payload.get("has_game_factory", bool(template_id)))

    def delete_group(self, group_id: str) -> None:
        """Deletes a group from the multiplayer server.

        The games of the group are kept on the server.

        Args:
            group_id (str): The identifier of the group to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion,
                which happens below the `ADMIN` access level.
        """
        if not group_id:
            raise ValueError("A group identifier is required to delete a group.")
        self._request(Command.GROUP_DELETE, group_id=group_id)
        self.__subscribed_groups.discard(group_id)

    def set_group_password(self, group_id: str, password: str | None) -> bool:
        """Sets, changes or removes the password protecting a group.

        Args:
            group_id (str): The identifier of the group.
            password (str | None): The new password, or `None` to remove the
                password protection.

        Returns:
            bool: `True` when the group is password-protected afterwards.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the change.
        """
        if not group_id:
            raise ValueError(
                "A group identifier is required to change a group password."
            )
        payload = self._request(
            Command.GROUP_PASSWORD_SET, group_id=group_id, password=password or None
        )
        return bool(payload.get("requires_password", bool(password)))

    def subscribe_group(self, group_id: str, password: str | None = None) -> None:
        """Subscribes the session to the notifications of a group.

        Args:
            group_id (str): The identifier of the group to follow.
            password (str | None): The group password, when the group is
                protected. Defaults to `None`.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the subscription
                for a reason other than an already existing subscription.
        """
        if not group_id:
            raise ValueError("A group identifier is required to follow a group.")
        # The subscriptions of the current connection are remembered, so that
        # opening a group again does not send a request the server refuses.
        if group_id in self.__subscribed_groups:
            logger.debug("The session already follows the group '%s'.", group_id)
            return
        try:
            self._request(
                Command.GROUP_SUBSCRIBE,
                **self._clean({"group_id": group_id, "password": password or None}),
            )
        except ServerCommunicationError as exc:
            if "already subscribed" in str(exc).lower():
                logger.debug("The session already follows the group '%s'.", group_id)
                self.__subscribed_groups.add(group_id)
                return
            raise
        self.__subscribed_groups.add(group_id)

    def unsubscribe_group(self, group_id: str) -> None:
        """Unsubscribes the session from the notifications of a group.

        Args:
            group_id (str): The identifier of the group to stop following.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request for a
                reason other than a missing subscription.
        """
        if not group_id:
            raise ValueError(
                "A group identifier is required to stop following a group."
            )
        try:
            self._request(Command.GROUP_UNSUBSCRIBE, group_id=group_id)
        except ServerCommunicationError as exc:
            if "not subscribed" in str(exc).lower():
                logger.debug("The session does not follow the group '%s'.", group_id)
                self.__subscribed_groups.discard(group_id)
                return
            raise
        self.__subscribed_groups.discard(group_id)

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def list_games(
        self, group_id: str | None = None, group_password: str | None = None
    ) -> list[GameSummary]:
        """Lists the games available on the multiplayer server.

        Args:
            group_id (str | None): The identifier of a group, to restrict the
                list to the games of that group. When `None`, every game of
                the server is listed. Defaults to `None`.
            group_password (str | None): The password of the group, required
                for a protected group unless the frontend administers it.
                Defaults to `None`.

        Returns:
            list[GameSummary]: The games published by the server.

        Raises:
            ServerCommunicationError: If the server refuses the request, for
                example when the group password is missing or incorrect.
        """
        payload = self._request(
            Command.GAME_LIST,
            **self._clean(
                {"group_id": group_id, "group_password": group_password or None}
            ),
        )
        games = payload.get("games")
        if not isinstance(games, list):
            return []
        return [
            GameSummary.from_payload(item, group_id=group_id)
            for item in games
            if isinstance(item, dict)
        ]

    def list_game_participants(self, game_id: str) -> list[tuple[PlayerRecord, str]]:
        """Lists the players and the spectators of a game.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            list[tuple[PlayerRecord, str]]: Each participant with the role it
            holds in the game (`PLAYER` or `OBSERVER`).

        Raises:
            ValueError: If the game identifier is empty.
            ServerCommunicationError: If the server refuses the request, which
                happens when the participants are not visible to every client
                and the frontend is neither a server administrator, nor an
                administrator of the group of the game, nor its creator.
        """
        if not game_id:
            raise ValueError("A game identifier is required to list its participants.")
        payload = self._request(Command.GAME_PARTICIPANTS_LIST, game_id=game_id)
        participants = payload.get("participants")
        if not isinstance(participants, list):
            return []
        return [
            (PlayerRecord.from_payload(item), str(item.get("role") or "PLAYER").upper())
            for item in participants
            if isinstance(item, dict)
        ]

    def create_game(
        self,
        name: str,
        *,
        group_id: str | None = None,
        group_password: str | None = None,
        password: str | None = None,
        min_players: int = 0,
        max_players: int | None = None,
        max_observers: int | None = None,
        turn_based: bool = False,
        attributes: dict[str, Any] | None = None,
        factory_template_id: str | None = None,
        game_factory_values: dict[str, OptionValue] | None = None,
    ) -> str:
        """Creates a game on the multiplayer server.

        When the game is created in a group holding a game creation form,
        the values chosen in that form are sent in `game_factory_values`: the
        server then creates the game from the form and adds it to the group
        in a single operation, and only keeps the custom attributes among the
        other arguments.

        Args:
            name (str): The name of the game to create.
            group_id (str | None): The identifier of the group owning the
                game. When `None`, an orphan game is created, which the
                server may refuse. Defaults to `None`.
            group_password (str | None): The password of the group. Defaults
                to `None`.
            password (str | None): The password protecting the game. Defaults
                to `None`.
            min_players (int): The minimum number of players required to
                start the game, `0` for no minimum. The server caps it at
                `max_players` when greater. Defaults to `0`.
            max_players (int | None): The maximum number of players, or
                `None` for an unlimited number. Defaults to `None`.
            max_observers (int | None): The maximum number of spectators, or
                `None` for an unlimited number. Defaults to `None`.
            turn_based (bool): Whether the game is turn-based. Defaults to
                `False`.
            attributes (dict[str, Any] | None): The custom attributes of the
                game. Defaults to `None`.
            factory_template_id (str | None): The player creation template
                whose options build the form filled by each player joining
                the game. When `None`, the game has no such form. Defaults to
                `None`.
            game_factory_values (dict[str, OptionValue] | None): The values
                chosen in the game creation form of the group, indexed by the
                identifiers of its options. Defaults to `None`, for a group
                without such a form.

        Returns:
            str: The identifier of the created game.

        Raises:
            ValueError: If the name is empty, if the minimum or a maximum is
                negative, or if form values are given without a group.
            ServerCommunicationError: If the server refuses the creation, for
                example when orphan games are disabled or when a value of the
                form is already taken, or if a template or a form is used
                with a server that does not offer them.
        """
        if not name:
            raise ValueError("A game name is required to create a game.")
        if factory_template_id:
            self._require_player_factory()
        if game_factory_values is not None:
            if not group_id:
                raise ValueError(
                    "The values of a game creation form require the group "
                    "holding that form."
                )
            self._require_game_factory()
        for label, maximum in (
            ("min_players", min_players),
            ("max_players", max_players),
            ("max_observers", max_observers),
        ):
            if maximum is not None and maximum < 0:
                raise ValueError(f"The argument '{label}' cannot be negative: {maximum}.")
        payload = self._request(
            Command.GAME_CREATE,
            **self._clean(
                {
                    "name": name,
                    "group_id": group_id,
                    "group_password": group_password or None,
                    "password": password or None,
                    "min_players": min_players or None,
                    "max_players": max_players,
                    "max_observers": max_observers,
                    "turn_based": turn_based,
                    "attributes": attributes,
                    "factory_template_id": factory_template_id or None,
                    "game_factory_values": dict(game_factory_values)
                    if game_factory_values is not None
                    else None,
                }
            ),
        )
        return payload.get("game_id", "")

    # ------------------------------------------------------------------ #
    # Player creation templates and player creation forms
    # ------------------------------------------------------------------ #
    def list_factory_templates(
        self, *, kind: TemplateKind = TemplateKind.PLAYER
    ) -> list[TemplateSummary]:
        """Lists the player or game creation templates of the server.

        Args:
            kind (TemplateKind): The kind of templates to list. Defaults to
                the player creation templates.

        Returns:
            list[TemplateSummary]: The templates published by the server.

        Raises:
            ServerCommunicationError: If the server does not offer the
                templates or refuses the request.
        """
        selector = self._require_templates(kind)
        payload = self._request(Command.FACTORY_TEMPLATE_LIST, **selector)
        templates = payload.get("templates")
        if not isinstance(templates, list):
            return []
        return [
            TemplateSummary.from_payload(item)
            for item in templates
            if isinstance(item, dict)
        ]

    def get_factory_template(
        self, template_id: str, *, kind: TemplateKind = TemplateKind.PLAYER
    ) -> PlayerTemplate:
        """Reads the complete definition of a player or game creation template.

        Args:
            template_id (str): The identifier of the template.
            kind (TemplateKind): The kind of the template. Defaults to the
                player creation templates.

        Returns:
            PlayerTemplate: The template, with its options.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server does not offer the
                templates, or if the template does not exist.
        """
        if not template_id:
            raise ValueError("A template identifier is required to read a template.")
        selector = self._require_templates(kind)
        payload = self._request(
            Command.FACTORY_TEMPLATE_GET, template_id=template_id, **selector
        )
        return PlayerTemplate.from_payload(payload)

    def create_factory_template(
        self,
        name: str,
        options: list[OptionDefinition] | tuple[OptionDefinition, ...],
        *,
        kind: TemplateKind = TemplateKind.PLAYER,
    ) -> str:
        """Creates a player or game creation template on the server.

        Only a server administrator may issue this request. The creation is
        atomic: when one option is refused, no template is created.

        Args:
            name (str): The name of the template.
            options (list[OptionDefinition] | tuple[OptionDefinition, ...]):
                The options of the template, in their order of definition.
            kind (TemplateKind): The kind of the template. Defaults to the
                player creation templates.

        Returns:
            str: The identifier of the created template.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server does not offer the
                templates, or refuses the creation, for example when an
                option is invalid or below the `ADMIN` access level.
        """
        if not name:
            raise ValueError("A template name is required to create a template.")
        selector = self._require_templates(kind)
        payload = self._request(
            Command.FACTORY_TEMPLATE_CREATE,
            name=name,
            options=[option.to_payload() for option in options],
            **selector,
        )
        return payload.get("template_id", "")

    def update_factory_template(
        self,
        template_id: str,
        *,
        name: str | None = None,
        options: list[OptionDefinition] | tuple[OptionDefinition, ...] | None = None,
        kind: TemplateKind = TemplateKind.PLAYER,
    ) -> None:
        """Renames a player or game creation template and/or replaces its options.

        Only a server administrator may issue this request. The update is
        atomic, and has no effect on the games (or the groups) already created
        from the template.

        Args:
            template_id (str): The identifier of the template.
            name (str | None): The new name. Defaults to `None`, which keeps
                the current one.
            options (list[OptionDefinition] | tuple[OptionDefinition, ...] |
                None): The complete new list of options. Defaults to `None`,
                which keeps the current ones.
            kind (TemplateKind): The kind of the template. Defaults to the
                player creation templates.

        Raises:
            ValueError: If the identifier is empty, or if neither a name nor
                options are provided.
            ServerCommunicationError: If the server does not offer the
                templates, or refuses the update.
        """
        if not template_id:
            raise ValueError(
                "A template identifier is required to update a template."
            )
        if not name and options is None:
            raise ValueError(
                "Nothing to update: neither a name nor options were provided."
            )
        selector = self._require_templates(kind)
        self._request(
            Command.FACTORY_TEMPLATE_UPDATE,
            **self._clean(
                {
                    "template_id": template_id,
                    "name": name or None,
                    "options": [option.to_payload() for option in options]
                    if options is not None
                    else None,
                    **selector,
                }
            ),
        )

    def delete_factory_template(
        self, template_id: str, *, kind: TemplateKind = TemplateKind.PLAYER
    ) -> None:
        """Deletes a player or game creation template from the server.

        Only a server administrator may issue this request. The games (or the
        groups) already created from the template keep their creation form.

        Args:
            template_id (str): The identifier of the template.
            kind (TemplateKind): The kind of the template. Defaults to the
                player creation templates.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server does not offer the
                templates, or refuses the deletion.
        """
        if not template_id:
            raise ValueError(
                "A template identifier is required to delete a template."
            )
        selector = self._require_templates(kind)
        self._request(
            Command.FACTORY_TEMPLATE_DELETE, template_id=template_id, **selector
        )

    def get_game_factory(
        self,
        game_id: str,
        *,
        password: str | None = None,
        group_password: str | None = None,
    ) -> GameFactory:
        """Reads the player creation form of a game.

        The server computes, for each option, the values already held by the
        players of the game and the value proposed to this session. A
        successful request also subscribes the session to the
        `GAME_FACTORY_UPDATED` notifications of the game, which announce the
        values taken or freed by the other players meanwhile.

        Args:
            game_id (str): The identifier of the game.
            password (str | None): The password of the game. Defaults to
                `None`.
            group_password (str | None): The password of the group owning the
                game. Defaults to `None`.

        Returns:
            GameFactory: The options of the form.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server does not offer the
                templates, or refuses the request, for example when the
                password is wrong or the game has no player factory.
        """
        if not game_id:
            raise ValueError("A game identifier is required to read its factory.")
        self._require_player_factory()
        payload = self._request(
            Command.GAME_FACTORY_GET,
            **self._clean(
                {
                    "game_id": game_id,
                    "password": password or None,
                    "group_password": group_password or None,
                }
            ),
        )
        factory = GameFactory.from_payload(payload)
        if not factory.game_id:
            factory = GameFactory(game_id, factory.factory_id, factory.options)
        return factory

    def join_game_with_factory(
        self,
        game_id: str,
        values: dict[str, OptionValue],
        *,
        password: str | None = None,
        group_password: str | None = None,
    ) -> str:
        """Creates a player from the form of a game and makes it join the game.

        The server creates a new player carrying the chosen values, attaches
        it to the session, and to the authenticated account if any, then adds
        it to the players of the game, in a single operation: when the game
        refuses the player, no player is created. Once the player leaves the
        game, it may be reused for another game like any other player of the
        session.

        Args:
            game_id (str): The identifier of the game to join.
            values (dict[str, OptionValue]): The chosen values, indexed by the
                identifiers of the options of the form.
            password (str | None): The password of the game. Defaults to
                `None`.
            group_password (str | None): The password of the group owning the
                game. Defaults to `None`.

        Returns:
            str: The identifier of the created player, or `""` when the
            server did not return one.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server does not offer the
                templates, or refuses the player, for example when a unique
                value was taken by another player meanwhile, or when the
                game is full or already started.
        """
        if not game_id:
            raise ValueError("A game identifier is required to join a game.")
        known = self.player_of_game(game_id)
        if known is not None:
            raise ServerCommunicationError(
                f"The player '{known}' of the session already takes part in the "
                f"game '{game_id}'."
            )
        self._require_player_factory()
        payload = self._request(
            Command.GAME_FACTORY_JOIN,
            **self._clean(
                {
                    "game_id": game_id,
                    "values": dict(values),
                    "password": password or None,
                    "group_password": group_password or None,
                }
            ),
        )
        player_id = payload.get("player_id")
        if not isinstance(player_id, str) or not player_id:
            return ""
        if player_id not in self.__players:
            self.__players.append(player_id)
        if self.__user is not None:
            self.__account_players.add(player_id)
        self.remember_participation(game_id, player_id, ParticipationRole.PLAYER)
        return player_id

    def join_game(
        self,
        game_id: str,
        role: ParticipationRole,
        *,
        password: str | None = None,
        group_password: str | None = None,
        player_name: str | None = None,
    ) -> str:
        """Joins a game as a player or as a spectator.

        A player takes part in a single game, so the game is joined through a
        player of the session taking part in no game. The players attached at
        the login whose games are unknown are tried after the players known
        to be free; a new player, named after the authenticated account if
        any, is created when none of them is available.

        A reused player first gets its `static_state` and `dynamic_state`
        emptied, so that the attributes of its former game cannot disturb the
        new one. The server refuses that reset while the player takes part in
        a game, which also reveals the players attached at the login that are
        still busy.

        Args:
            game_id (str): The identifier of the game to join.
            role (ParticipationRole): The role to hold in the game.
            password (str | None): The password of the game. Defaults to
                `None`.
            group_password (str | None): The password of the group owning the
                game. Defaults to `None`.
            player_name (str | None): The name to give to the player when one
                must be created. When `None`, the name of the authenticated
                account is used, or a generated guest name when no user is
                authenticated. Defaults to `None`.

        Returns:
            str: The identifier of the player taking part in the game.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request, for
                example when the game is full or already started, or when a
                player of the session already takes part in the game.
        """
        if not game_id:
            raise ValueError("A game identifier is required to join a game.")
        known = self.player_of_game(game_id)
        if known is not None:
            raise ServerCommunicationError(
                f"The player '{known}' of the session already takes part in the "
                f"game '{game_id}'."
            )
        # The players known to be free come first. A reused player may still
        # turn out to take part in a game the frontend did not know about.
        for player_id in self.__free_players + self.__unverified_players:
            reset = self._reset_player(player_id)
            if reset is not True:
                self._mark_busy(player_id)
                if reset is None:
                    # The player cannot be used at all: another one is tried.
                    continue
                if self._probe_busy_player(
                    game_id, player_id, role, password, group_password
                ):
                    return player_id
                continue
            # The player is free and its state is empty: a refusal now comes
            # from the game itself (password, capacity...) and is reported.
            self._send_join(game_id, player_id, role, password, group_password)
            self.remember_participation(game_id, player_id, role)
            return player_id

        # A new player has an empty state: no reset is needed.
        player_id = self.create_player(
            player_name or self.username or f"guest-{self.__id[:8]}"
        )
        self._send_join(game_id, player_id, role, password, group_password)
        if player_id:
            self.remember_participation(game_id, player_id, role)
        return player_id

    def _reset_player(self, player_id: str) -> bool | None:
        """Empties the `static_state` and `dynamic_state` of a player.

        Args:
            player_id (str): The identifier of the player of the session.

        Returns:
            bool | None: `True` when the state was reset, so that the player
            may join a game; `False` when the server refused the reset because
            the player takes part in a game; `None` when the player cannot be
            used for another reason, for instance when the server no longer
            knows it.

        Raises:
            ServerCommunicationError: If the connection is lost.
        """
        try:
            self._request(
                Command.PLAYER_UPDATE,
                _refusal_level=logging.DEBUG,
                player_id=player_id,
                reset_state=True,
            )
        except ServerCommunicationError as exc:
            if exc.error_code == _CONNECTION_ERROR_CODE:
                raise
            if _RESET_IN_A_GAME in str(exc).lower():
                return False
            logger.info("The player '%s' cannot be reused: %s", player_id, exc)
            return None
        return True

    def _probe_busy_player(
        self,
        game_id: str,
        player_id: str,
        role: ParticipationRole,
        password: str | None,
        group_password: str | None,
    ) -> bool:
        """Checks that a busy player does not already take part in a game.

        A player attached at the login may have joined the requested game
        during a former connection, which the frontend cannot know when the
        participants of the game are not visible to it. Joining the game
        through that busy player is always refused without changing anything,
        and the reason of the refusal tells whether the player takes part in
        the requested game or in another one.

        Args:
            game_id (str): The identifier of the requested game.
            player_id (str): The identifier of the busy player.
            role (ParticipationRole): The requested role.
            password (str | None): The password of the game.
            group_password (str | None): The password of the group owning the
                game.

        Returns:
            bool: `True` in the unexpected case where the server accepts the
            player in the game, which it then takes part in; `False` when the
            player takes part in another game.

        Raises:
            ServerCommunicationError: If the player already takes part in the
                requested game, or if the server refuses the game for another
                reason, such as a wrong password.
        """
        try:
            self._send_join(
                game_id, player_id, role, password, group_password, quiet=True
            )
        except ServerCommunicationError as exc:
            message = str(exc).lower()
            if _ALREADY_IN_ANOTHER_GAME in message:
                return False
            if _ALREADY_IN_THIS_GAME in message:
                # The player joined the game during a former connection: the
                # game is now known, so that it can be left.
                self.remember_participation(game_id, player_id, role)
            logger.warning("The request 'GAME_JOIN' was refused: %s", exc)
            raise
        logger.warning(
            "The player '%s' joined the game '%s' although its state could not "
            "be reset.",
            player_id,
            game_id,
        )
        self.remember_participation(game_id, player_id, role)
        return True

    def _send_join(
        self,
        game_id: str,
        player_id: str,
        role: ParticipationRole,
        password: str | None,
        group_password: str | None,
        *,
        quiet: bool = False,
    ) -> None:
        """Sends the request joining a game through a given player.

        Args:
            game_id (str): The identifier of the game to join.
            player_id (str): The identifier of the player joining the game.
                When empty, the server uses the default player of the session.
            role (ParticipationRole): The role to hold in the game.
            password (str | None): The password of the game.
            group_password (str | None): The password of the group owning the
                game.
            quiet (bool): Whether a refusal is an expected answer, logged
                without warning. Defaults to `False`.

        Raises:
            ServerCommunicationError: If the server refuses the request.
        """
        self._request(
            Command.GAME_JOIN,
            _refusal_level=logging.DEBUG if quiet else logging.WARNING,
            **self._clean(
                {
                    "game_id": game_id,
                    "player_id": player_id or None,
                    "role": role.value,
                    "password": password or None,
                    "group_password": group_password or None,
                }
            ),
        )

    def leave_game(self, game_id: str, player_id: str | None = None) -> None:
        """Leaves a game previously joined.

        The player leaving the game takes part in no game afterwards, so it
        is reused for the next game joined.

        Args:
            game_id (str): The identifier of the game to leave.
            player_id (str | None): The player of the session taking part in
                the game. When `None`, the player recorded for the game is
                used. Defaults to `None`.

        Raises:
            ValueError: If the identifier is empty or if no player of the
                session is known to take part in the game.
            ServerCommunicationError: If the server refuses the request.
        """
        if not game_id:
            raise ValueError("A game identifier is required to leave a game.")
        player_id = player_id or self.player_of_game(game_id)
        if not player_id:
            raise ValueError(
                f"No player of the session is known to take part in the game "
                f"'{game_id}', so it cannot be left."
            )
        self._request(Command.GAME_LEAVE, game_id=game_id, player_id=player_id)
        known = self.__game_players.get(game_id)
        if known is not None and known[0] == player_id:
            del self.__game_players[game_id]
        self._release(player_id)

    def control_game(self, game_id: str, action: GameAction) -> None:
        """Starts, pauses, resumes or stops a game.

        Args:
            game_id (str): The identifier of the game to control.
            action (GameAction): The action to perform.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the action, for
                example when the state of the game does not allow it.
        """
        if not game_id:
            raise ValueError("A game identifier is required to control a game.")
        self._request(
            Command.GAME_CONTROL,
            **self._clean(
                {
                    "game_id": game_id,
                    "player_id": self.player_of_game(game_id),
                    "action": action.value,
                }
            ),
        )

    def delete_game(self, game_id: str) -> None:
        """Deletes a finished game from the server.

        The server only accepts the request when the deletion of finished games
        is enabled and the connected actor is authorized to do it.

        Args:
            game_id (str): The identifier of the finished game to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        if not game_id:
            raise ValueError("A game identifier is required to delete a game.")
        self._request(Command.GAME_DELETE, game_id=game_id)

    def delete_pending_game(self, game_id: str) -> None:
        """Deletes a game that has not started yet from the server.

        The server only accepts the request when the deletion of pending games
        is enabled and the connected actor is authorized to do it.

        Args:
            game_id (str): The identifier of the pending game to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        if not game_id:
            raise ValueError("A game identifier is required to delete a game.")
        self._request(Command.GAME_DELETE_PENDING, game_id=game_id)

    def kick(self, game_id: str, target_id: str, reason: str | None = None) -> None:
        """Bans a player or a spectator from a game.

        Args:
            game_id (str): The identifier of the game.
            target_id (str): The identifier of the player or spectator to
                remove from the game.
            reason (str | None): The reason of the exclusion. Defaults to
                `None`.

        Raises:
            ValueError: If an identifier is empty.
            ServerCommunicationError: If the server refuses the exclusion,
                which happens below the `GROUP_ADMIN` access level.
        """
        if not game_id or not target_id:
            raise ValueError(
                f"A game identifier and a target identifier are required to ban "
                f"a participant, got game_id={game_id!r} and "
                f"target_id={target_id!r}."
            )
        self._request(
            Command.GAME_KICK,
            **self._clean(
                {"game_id": game_id, "target_id": target_id, "reason": reason or None}
            ),
        )

    # ------------------------------------------------------------------ #
    # Server administration
    # ------------------------------------------------------------------ #
    def server_info(self) -> ServerInfo:
        """Reads the status information of the multiplayer server.

        Returns:
            ServerInfo: The status of the server. The readable name found in
            the answer is also stored in `server_name`.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens below the `ADMIN` access level.
        """
        payload = self._request(Command.SERVER_INFO_GET)
        info = payload.get("info")
        result = ServerInfo.from_payload(info if isinstance(info, dict) else {})
        if result.name:
            self.server_name = result.name
        return result

    def get_server_config(self) -> ServerConfig:
        """Reads the configuration of the multiplayer server.

        Returns:
            ServerConfig: The current configuration of the server.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens below the `ADMIN` access level.
        """
        payload = self._request(Command.SERVER_CONFIG_GET)
        config = payload.get("config")
        return ServerConfig.from_payload(config if isinstance(config, dict) else {})

    def set_server_config(
        self,
        *,
        name: str | None = None,
        server_password: str | None = None,
        user_registration_enabled: bool | None = None,
        orphan_games_allowed: bool | None = None,
        unauthenticated_game_creation_allowed: bool | None = None,
        unauthenticated_player_join_allowed: bool | None = None,
        unauthenticated_observer_join_allowed: bool | None = None,
        participants_visible_to_all: bool | None = None,
        finished_game_deletion_allowed: bool | None = None,
        finished_game_deletion_authority: int | None = None,
        pending_game_deletion_allowed: bool | None = None,
        pending_game_deletion_authority: int | None = None,
        persistence_enabled: bool | None = None,
        persistence_periodicity: int | None = None,
        persistence_on_change: bool | None = None,
    ) -> tuple[str, ...]:
        """Updates the configuration of the multiplayer server.

        Changing the name or the password of the server immediately
        disconnects every client, including this frontend, so the server
        never answers those two requests: the loss of the connection is then
        treated as a success and the session is closed cleanly.

        Args:
            name (str | None): The new name of the server. Defaults to `None`.
            server_password (str | None): The new server password. Defaults to
                `None`.
            user_registration_enabled (bool | None): Whether account creation
                is allowed. Defaults to `None`.
            orphan_games_allowed (bool | None): Whether games without a group
                are allowed. Defaults to `None`.
            unauthenticated_game_creation_allowed (bool | None): Whether a
                client at the `BASE` level may create a game. Defaults to
                `None`.
            unauthenticated_player_join_allowed (bool | None): Whether a
                client at the `BASE` level may join a game as a player.
                Defaults to `None`.
            unauthenticated_observer_join_allowed (bool | None): Whether a
                client at the `BASE` level may join a game as a spectator.
                Defaults to `None`.
            participants_visible_to_all (bool | None): Whether every client
                may see the participants of a game. Defaults to `None`.
            finished_game_deletion_allowed (bool | None): Whether finished
                games may be deleted. Defaults to `None`.
            finished_game_deletion_authority (int | None): Who may delete a
                finished game when deletion is allowed. Defaults to `None`.
            pending_game_deletion_allowed (bool | None): Whether pending games
                may be deleted. Defaults to `None`.
            pending_game_deletion_authority (int | None): Who may delete a
                pending game when deletion is allowed. Defaults to `None`.
            persistence_enabled (bool | None): Whether the server persists its
                data. Defaults to `None`.
            persistence_periodicity (int | None): The periodicity of automatic
                persistence in seconds. Defaults to `None`.
            persistence_on_change (bool | None): Whether the server saves its
                persistent data immediately after every change. Defaults to
                `None`.

        Returns:
            tuple[str, ...]: The names of the fields actually applied by the
            server.

        Raises:
            ValueError: If no setting is provided.
            ServerCommunicationError: If the server refuses the update, which
                happens below the `ADMIN` access level.
        """
        arguments = self._clean(
            {
                "name": name,
                "server_password": server_password,
                "user_registration_enabled": user_registration_enabled,
                "orphan_games_allowed": orphan_games_allowed,
                "unauthenticated_game_creation_allowed": (
                    unauthenticated_game_creation_allowed
                ),
                "unauthenticated_player_join_allowed": (
                    unauthenticated_player_join_allowed
                ),
                "unauthenticated_observer_join_allowed": (
                    unauthenticated_observer_join_allowed
                ),
                "participants_visible_to_all": participants_visible_to_all,
                "finished_game_deletion_allowed": finished_game_deletion_allowed,
                "finished_game_deletion_authority": finished_game_deletion_authority,
                "pending_game_deletion_allowed": pending_game_deletion_allowed,
                "pending_game_deletion_authority": pending_game_deletion_authority,
                "persistence_enabled": persistence_enabled,
                "persistence_periodicity": persistence_periodicity,
                "persistence_on_change": persistence_on_change,
            }
        )
        if not arguments:
            raise ValueError("At least one setting is required to update the server.")
        disruptive = bool(DISRUPTIVE_SETTINGS & set(arguments))
        try:
            payload = self._request(
                Command.SERVER_CONFIG_SET,
                DISRUPTIVE_REQUEST_TIMEOUT if disruptive else REQUEST_TIMEOUT,
                **arguments,
            )
        except ServerCommunicationError as exc:
            # Setting the name or the password of the server disconnects every
            # client, so the answer to those two settings usually never
            # arrives: losing the connection means the change was applied.
            if disruptive and exc.error_code == _CONNECTION_ERROR_CODE:
                logger.info(
                    "The server applied %s and closed the connection.",
                    ", ".join(sorted(arguments)),
                )
                self.disconnect()
                return tuple(arguments)
            raise
        else:
            updated = payload.get("updated_fields")
            if not isinstance(updated, list):
                return tuple(arguments)
            return tuple(item for item in updated if isinstance(item, str))

    def control_server(self, action: ServerAction, delay: float = 0.0) -> None:
        """Stops or restarts the multiplayer server.

        Args:
            action (ServerAction): The action to perform.
            delay (float): The delay before the action is performed, in
                seconds. Defaults to `0.0`.

        Raises:
            ValueError: If the delay is negative.
            ServerCommunicationError: If the server refuses the action, which
                happens below the `ADMIN` access level.
        """
        if delay < 0:
            raise ValueError(f"The delay cannot be negative: {delay}.")
        self._request(Command.SERVER_CONTROL, action=action.value, delay=delay)

    def save_persistence(self) -> None:
        """Asks the multiplayer server to immediately persist its data.

        Raises:
            ServerCommunicationError: If the server refuses the request, which
                happens below the `ADMIN` access level, or if persistence is
                disabled on the server.
        """
        self._request(Command.SERVER_PERSISTENCE_SAVE)
