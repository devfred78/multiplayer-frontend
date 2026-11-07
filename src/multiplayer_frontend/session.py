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
    REQUEST_TIMEOUT,
    WATCHED_NOTIFICATIONS,
    AccessLevel,
    Command,
    GameAction,
    ParticipationRole,
    ServerAction,
    UserRole,
)
from .exceptions import ServerCommunicationError
from .models import (
    DiscoveredServer,
    GameSummary,
    GroupSummary,
    PlayerRecord,
    ServerConfig,
    ServerInfo,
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

# Settings whose modification makes the server disconnect every client.
DISRUPTIVE_SETTINGS = frozenset({"name", "server_password"})


class FrontendSession:
    """Holds the dialogue between the frontend and one multiplayer server.

    The session is created disconnected. Calling `connect` opens the
    connection and brings the frontend to the `BASE` access level; calling
    `login` authenticates a user and raises the access level according to the
    role of that user.

    Attributes:
        host (str): The address of the server the session talks to.
        port (int): The TCP port of the server the session talks to.
        use_tls (bool): Whether the connection is secured with TLS 1.3.
        server_name (str): The readable name of the server, when known.
    """

    def __init__(self, client_factory: Callable[..., GameClient] = GameClient):
        """Initializes an empty session.

        Args:
            client_factory (Callable[..., GameClient]): The callable building
                the protocol client. It is called with the `host`, `port` and
                `use_tls` keyword arguments. Defaults to
                `multiplayer.client.GameClient`.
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
        self.__player_id: str | None = None
        self.__server_password: str | None = None
        self.__subscribed_groups: set[str] = set()
        self.host: str = DEFAULT_SERVER_HOST
        self.port: int = DEFAULT_SERVER_PORT
        self.use_tls: bool = False
        self.server_name: str = ""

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
    def player_id(self) -> str | None:
        """The identifier of the player used by the session.

        Returns:
            str | None: The identifier of the active default player, or
            `None` when the session has no player yet.
        """
        return self.__player_id

    @property
    def server_password(self) -> str | None:
        """The password used to reach the `BASE` level, when one was needed.

        Returns:
            str | None: The server password, or `None` when the server does
            not require one.
        """
        return self.__server_password

    # ------------------------------------------------------------------ #
    # Requests
    # ------------------------------------------------------------------ #
    def _request(
        self,
        command: Command,
        _timeout: float = REQUEST_TIMEOUT,
        **arguments: Any,
    ) -> dict[str, Any]:
        """Sends a request to the server and returns its payload.

        Args:
            command (Command): The protocol command to send.
            _timeout (float): Maximum time to wait for the response, in
                seconds. Defaults to ten seconds.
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
            logger.warning("The request '%s' was refused: %s", command.value, exc)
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
        self.__access_level = AccessLevel.OPEN
        self.__user = None
        self.__player_id = None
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
        self.__access_level = AccessLevel.OPEN
        self.__user = None
        self.__player_id = None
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
            )
            self.__user = account
            # The account owns no player of its own: the server attaches the
            # active players of the user to the session instead. The first one
            # plays for the user, so that the games joined during a former
            # connection are still recognized. When the user has no active
            # player, one named after the account is created on the first
            # participation, and the server records it for the next logins.
            self.__player_id = user.players_id[0] if user.players_id else None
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
        self.__user = None
        self.__player_id = None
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
                happens below the `ADMIN` access level.
        """
        payload = self._request(Command.USER_LIST_ALL)
        users = payload.get("users")
        if not isinstance(users, list):
            return []
        return [
            UserAccount.from_payload(item) for item in users if isinstance(item, dict)
        ]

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
        """Creates the player used by the session.

        A player is required to join or watch a game. When a user is
        authenticated, the server records the created player in the active
        players of the account, so that it is attached again to the session at
        the next logins.

        Args:
            name (str): The name of the player to create.

        Returns:
            str: The identifier of the created player.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the creation.
        """
        if not name:
            raise ValueError("A player name is required to create a player.")
        payload = self._request(Command.PLAYER_CREATE, name=name, is_default=True)
        player_id = payload.get("player_id")
        if isinstance(player_id, str):
            self.__player_id = player_id
        return self.__player_id or ""

    def ensure_player(self, name: str) -> str:
        """Returns the session player, creating it when needed.

        Args:
            name (str): The name to give to the player when one must be
                created.

        Returns:
            str: The identifier of the player of the session.

        Raises:
            ServerCommunicationError: If the player must be created and the
                server refuses the creation.
        """
        if self.__player_id:
            return self.__player_id
        return self.create_player(name)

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
    ) -> str:
        """Creates a group of games on the multiplayer server.

        Args:
            name (str): The name of the group to create.
            password (str | None): The password protecting the group.
                Defaults to `None`.
            attributes (dict[str, Any] | None): The custom attributes of the
                group. Defaults to `None`.

        Returns:
            str: The identifier of the created group.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the creation,
                which happens below the `ADMIN` access level.
        """
        if not name:
            raise ValueError("A group name is required to create a group.")
        payload = self._request(
            Command.GROUP_CREATE,
            **self._clean(
                {"name": name, "password": password or None, "attributes": attributes}
            ),
        )
        return payload.get("group_id", "")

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
    ) -> str:
        """Creates a game on the multiplayer server.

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

        Returns:
            str: The identifier of the created game.

        Raises:
            ValueError: If the name is empty, or if the minimum or a maximum
                is negative.
            ServerCommunicationError: If the server refuses the creation, for
                example when orphan games are disabled.
        """
        if not name:
            raise ValueError("A game name is required to create a game.")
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
                }
            ),
        )
        return payload.get("game_id", "")

    def join_game(
        self,
        game_id: str,
        role: ParticipationRole,
        *,
        password: str | None = None,
        group_password: str | None = None,
        player_name: str | None = None,
    ) -> None:
        """Joins a game as a player or as a spectator.

        When the session has no player yet, one is created before the game is
        joined. It is named after the authenticated account, if any.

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

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request, for
                example when the game is full or already started.
        """
        if not game_id:
            raise ValueError("A game identifier is required to join a game.")
        player_id = self.ensure_player(
            player_name or self.username or f"guest-{self.__id[:8]}"
        )
        self._request(
            Command.GAME_JOIN,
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

    def leave_game(self, game_id: str) -> None:
        """Leaves a game previously joined.

        Args:
            game_id (str): The identifier of the game to leave.

        Raises:
            ValueError: If the identifier is empty or if the session owns no
                player.
            ServerCommunicationError: If the server refuses the request.
        """
        if not game_id:
            raise ValueError("A game identifier is required to leave a game.")
        if not self.__player_id:
            raise ValueError(
                f"The session owns no player, so the game '{game_id}' cannot be left."
            )
        self._request(
            Command.GAME_LEAVE, game_id=game_id, player_id=self.__player_id
        )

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
                    "player_id": self.__player_id,
                    "action": action.value,
                }
            ),
        )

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
        persistence_periodicity: int | None = None,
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
            persistence_periodicity (int | None): The periodicity of automatic
                persistence in seconds. Defaults to `None`.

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
                "persistence_periodicity": persistence_periodicity,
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
