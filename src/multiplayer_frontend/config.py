"""Persistence of the frontend characteristics in the `frontend.json` file.

The frontend stores in this file everything that must survive a restart and
that the multiplayer server does not manage: the set of available languages,
the language chosen by the user, the last server the frontend was connected
to, and the user interface customisations of each account (language, avatar).
It also keeps the identifier given to each account for the storage of its
uploaded avatar, and the maximum size allowed for such an image.

The file also holds the pieces of information the protocol does not expose but
that the user interface needs, namely the illustration chosen for a group or a
game, the users banned from a group and the games created or joined by each
account.
"""

import json
import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from .constants import (
    CONFIG_VERSION,
    DEFAULT_MAX_AVATAR_FILE_SIZE,
    DEFAULT_SERVER_HOST,
    DEFAULT_SERVER_PORT,
    config_path,
)
from .exceptions import ConfigurationError

logger = logging.getLogger(__name__)

# Language code used when the configuration file does not select one.
DEFAULT_LANGUAGE = "en"

# Languages shipped with the frontend.
DEFAULT_AVAILABLE_LANGUAGES = ("en", "fr")

# Key used to store the customisations of an unauthenticated user.
GUEST_KEY = "guest"

# Number of attempts made to replace the configuration file, and delay, in
# seconds, before the first retry (doubled at each new attempt). Under Windows,
# another process (IDE, indexer, antivirus) may briefly open the file right
# after it changed, which makes its replacement fail with an access denied
# error for a few milliseconds.
REPLACE_ATTEMPTS = 8
REPLACE_RETRY_DELAY = 0.01


class FrontendConfig:
    """Reads, updates and saves the characteristics of the frontend.

    The configuration is loaded when the object is instantiated: the file is
    read when it exists, and created with default values otherwise. Every
    modification is written back to the file immediately, so that the state on
    disk always matches the state of the running frontend.

    Attributes:
        path (Path): The path of the `frontend.json` file.
    """

    def __init__(self, path: Path | None = None, *, autosave: bool = True):
        """Initializes the configuration and loads the file.

        Args:
            path (Path | None): The path of the configuration file. When
                `None`, the path returned by
                `multiplayer_frontend.constants.config_path` is used.
                Defaults to `None`.
            autosave (bool): Whether every modification is written to the file
                immediately. Defaults to `True`.

        Raises:
            ConfigurationError: If the file exists but cannot be read or
                parsed, or if the file cannot be created.
        """
        self.path: Path = path if path is not None else config_path()
        self.__autosave: bool = autosave
        self.__data: dict[str, Any] = self._default_data()
        self._load()

    # ------------------------------------------------------------------ #
    # Loading and saving
    # ------------------------------------------------------------------ #
    @staticmethod
    def _default_data() -> dict[str, Any]:
        """Builds the content of a brand new configuration.

        Returns:
            dict[str, Any]: The default configuration content.
        """
        return {
            "version": CONFIG_VERSION,
            "available_languages": list(DEFAULT_AVAILABLE_LANGUAGES),
            "language": DEFAULT_LANGUAGE,
            "max_avatar_file_size": DEFAULT_MAX_AVATAR_FILE_SIZE,
            "server": {
                "host": DEFAULT_SERVER_HOST,
                "port": DEFAULT_SERVER_PORT,
                "use_tls": False,
                "name": "",
                "password": None,
            },
            "accounts": {},
            "groups": {},
            "games": {},
        }

    def _load(self) -> None:
        """Loads the configuration file, creating it when it does not exist.

        Raises:
            ConfigurationError: If the file cannot be read, parsed or created.
        """
        if not self.path.exists():
            self.save()
            return

        try:
            raw = self.path.read_text(encoding="utf-8")
            content = json.loads(raw)
        except OSError as exc:
            logger.exception("Cannot read the configuration file.")
            raise ConfigurationError(
                f"Cannot read the configuration file '{self.path}': {exc}"
            ) from exc
        except json.JSONDecodeError as exc:
            logger.exception("Cannot parse the configuration file.")
            raise ConfigurationError(
                f"The configuration file '{self.path}' is not valid JSON: {exc}"
            ) from exc
        else:
            if not isinstance(content, dict):
                raise ConfigurationError(
                    f"The configuration file '{self.path}' must contain a JSON "
                    f"object, got {type(content).__name__}."
                )
            self.__data = self._merged(self._default_data(), content)
            self._drop_obsolete_entries()

    def _drop_obsolete_entries(self) -> None:
        """Removes the entries written by former versions of the frontend.

        The games joined by each account used to be stored, although the
        server ends every participation when the connection closes: those
        entries are ignored, and removed from the file on its next save.
        Former versions also created an empty section for every name whose
        customisations were merely read, such as the guest players listed as
        participants of a game: those sections are removed as well.
        """
        accounts = self.__data.get("accounts")
        if not isinstance(accounts, dict):
            return
        for section in accounts.values():
            if isinstance(section, dict):
                section.pop("participations", None)
        for name in [name for name, section in accounts.items() if not section]:
            del accounts[name]

    @classmethod
    def _merged(
        cls, defaults: dict[str, Any], content: dict[str, Any]
    ) -> dict[str, Any]:
        """Merges a loaded content over the default configuration.

        Only the keys of the default configuration are considered, so that an
        obsolete or hand-edited file cannot break the frontend. Nested objects
        are merged recursively; free-form sections (accounts, groups, games)
        are taken as they are when they hold a JSON object.

        Args:
            defaults (dict[str, Any]): The default configuration content.
            content (dict[str, Any]): The content read from the file.

        Returns:
            dict[str, Any]: The merged configuration content.
        """
        merged: dict[str, Any] = dict(defaults)
        for key, default_value in defaults.items():
            if key not in content:
                continue
            value = content[key]
            if isinstance(default_value, dict) and isinstance(value, dict):
                merged[key] = (
                    cls._merged(default_value, value) if default_value else dict(value)
                )
            elif isinstance(default_value, list) and isinstance(value, list):
                merged[key] = list(value)
            elif not isinstance(default_value, (dict, list)) and not isinstance(
                value, (dict, list)
            ):
                merged[key] = value
        return merged

    def save(self) -> None:
        """Writes the configuration to the file.

        The file is written atomically, through a temporary file replacing the
        previous version once complete, so that an interrupted write cannot
        leave a truncated configuration behind.

        Raises:
            ConfigurationError: If the file cannot be written.
        """
        temporary_path: str | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary_path = tempfile.mkstemp(
                dir=str(self.path.parent), prefix=".frontend-", suffix=".json"
            )
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(self.__data, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
            self._replace(temporary_path)
        except OSError as exc:
            logger.exception("Cannot write the configuration file.")
            raise ConfigurationError(
                f"Cannot write the configuration file '{self.path}': {exc}"
            ) from exc
        else:
            temporary_path = None
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                try:
                    os.remove(temporary_path)
                except OSError:
                    logger.warning(
                        "Cannot remove the temporary file '%s'.", temporary_path
                    )

    def _replace(self, temporary_path: str) -> None:
        """Replaces the configuration file by a completely written one.

        An access denied error is retried a few times, since it is usually
        caused by another process holding the file open for a short while.

        Args:
            temporary_path (str): The path of the new version of the file.

        Raises:
            OSError: If the file still cannot be replaced after the last
                attempt.
        """
        delay = REPLACE_RETRY_DELAY
        for attempt in range(1, REPLACE_ATTEMPTS + 1):
            try:
                os.replace(temporary_path, self.path)
                return
            except PermissionError:
                if attempt == REPLACE_ATTEMPTS:
                    raise
                logger.debug("The configuration file is busy, retrying in %s s.", delay)
                time.sleep(delay)
                delay *= 2

    def _touch(self) -> None:
        """Saves the configuration when the automatic saving is enabled."""
        if self.__autosave:
            self.save()

    @property
    def data(self) -> dict[str, Any]:
        """A copy of the whole configuration content.

        Returns:
            dict[str, Any]: A deep copy of the configuration, safe to inspect
            without altering the stored state.
        """
        return json.loads(json.dumps(self.__data))

    # ------------------------------------------------------------------ #
    # Languages
    # ------------------------------------------------------------------ #
    @property
    def available_languages(self) -> tuple[str, ...]:
        """The codes of the languages offered by the user interface.

        Returns:
            tuple[str, ...]: The available language codes.
        """
        languages = self.__data.get("available_languages")
        if not isinstance(languages, list):
            return DEFAULT_AVAILABLE_LANGUAGES
        codes = tuple(item for item in languages if isinstance(item, str) and item)
        return codes or DEFAULT_AVAILABLE_LANGUAGES

    @available_languages.setter
    def available_languages(self, languages: tuple[str, ...] | list[str]) -> None:
        """Replaces the set of languages offered by the user interface.

        Args:
            languages (tuple[str, ...] | list[str]): The language codes.

        Raises:
            ValueError: If the provided set of languages is empty.
        """
        codes = [code for code in languages if isinstance(code, str) and code]
        if not codes:
            raise ValueError(f"At least one language is required, got {languages!r}.")
        self.__data["available_languages"] = codes
        self._touch()

    @property
    def language(self) -> str:
        """The language currently selected for the user interface.

        Returns:
            str: The selected language code.
        """
        language = self.__data.get("language")
        if isinstance(language, str) and language in self.available_languages:
            return language
        return DEFAULT_LANGUAGE

    @language.setter
    def language(self, code: str) -> None:
        """Selects the language of the user interface.

        Args:
            code (str): The language code to select.

        Raises:
            ValueError: If the language is not one of the available languages.
        """
        if code not in self.available_languages:
            raise ValueError(
                f"Unknown language '{code}': available languages are "
                f"{', '.join(self.available_languages)}."
            )
        self.__data["language"] = code
        self._touch()

    # ------------------------------------------------------------------ #
    # Uploaded avatars
    # ------------------------------------------------------------------ #
    @property
    def max_avatar_file_size(self) -> int:
        """The maximum size, in bytes, of an image uploaded as an avatar.

        Returns:
            int: The configured limit, or the default of 10 MiB when the stored
            value is missing or invalid.
        """
        size = self.__data.get("max_avatar_file_size")
        if isinstance(size, int) and not isinstance(size, bool) and size > 0:
            return size
        return DEFAULT_MAX_AVATAR_FILE_SIZE

    @max_avatar_file_size.setter
    def max_avatar_file_size(self, size: int) -> None:
        """Changes the maximum size allowed for an uploaded avatar.

        Args:
            size (int): The new limit, in bytes.

        Raises:
            ValueError: If the limit is not a positive integer.
        """
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise ValueError(f"Invalid maximum avatar size: {size!r}.")
        self.__data["max_avatar_file_size"] = size
        self._touch()

    def account_uuid(self, username: str | None) -> str:
        """Returns the identifier used to store the avatar of an account.

        The multiplayer protocol does not expose such an identifier, so the
        frontend assigns one to each account when it needs it and keeps it in
        the configuration. The identifier is stable across restarts and never
        changes for an account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            str: The UUID of the account, as a canonical string.
        """
        section = self._account(username)
        identifier = section.get("uuid")
        if isinstance(identifier, str):
            try:
                return str(uuid.UUID(identifier))
            except ValueError:
                logger.warning("Ignoring the invalid UUID %r of an account.", identifier)
        created = str(uuid.uuid4())
        section["uuid"] = created
        self._touch()
        return created

    # ------------------------------------------------------------------ #
    # Server connection
    # ------------------------------------------------------------------ #
    @property
    def server(self) -> dict[str, Any]:
        """The characteristics of the last server the frontend connected to.

        Returns:
            dict[str, Any]: A copy of the stored server characteristics, with
            the `host`, `port`, `use_tls`, `name` and `password` keys.
        """
        server = self.__data.get("server")
        return dict(server) if isinstance(server, dict) else {}

    def remember_server(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool = False,
        name: str = "",
        password: str | None = None,
    ) -> None:
        """Stores the characteristics of a successful connection.

        These characteristics are reused on the next start of the frontend to
        reconnect directly to the same multiplayer server.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether the connection is secured with TLS 1.3.
                Defaults to `False`.
            name (str): The readable name of the server, when known. Defaults
                to `""`.
            password (str | None): The server password, when one is required.
                Defaults to `None`.

        Raises:
            ValueError: If the TCP port is not a valid port number.
        """
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"Invalid TCP port: {port}.")
        self.__data["server"] = {
            "host": host,
            "port": port,
            "use_tls": bool(use_tls),
            "name": name,
            "password": password,
        }
        self._touch()

    def update_server_name(self, name: str) -> None:
        """Updates the stored name of the last server used.

        Args:
            name (str): The readable name of the server.
        """
        server = self.__data.setdefault("server", {})
        server["name"] = name
        self._touch()

    # ------------------------------------------------------------------ #
    # Per-account customisations
    # ------------------------------------------------------------------ #
    def _account_view(self, username: str | None) -> dict[str, Any]:
        """Returns the customisation section of an account, for reading only.

        Unlike `_account`, no section is created for an account that has none,
        so reading the customisations of any name (a guest player for
        instance) leaves the configuration unchanged.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            dict[str, Any]: The section of the account, or an empty dictionary
            when the account has no customisation. It must not be modified.
        """
        accounts = self.__data.get("accounts")
        if not isinstance(accounts, dict):
            return {}
        section = accounts.get(username or GUEST_KEY)
        return section if isinstance(section, dict) else {}

    def _account(self, username: str | None) -> dict[str, Any]:
        """Returns the customisation section of an account, creating it.

        This method is meant for writing: use `_account_view` to read.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            dict[str, Any]: The mutable customisation section.
        """
        accounts = self.__data.setdefault("accounts", {})
        key = username or GUEST_KEY
        section = accounts.get(key)
        if not isinstance(section, dict):
            section = {}
            accounts[key] = section
        return section

    def forget_account(self, username: str) -> None:
        """Removes every customisation stored for an account.

        Args:
            username (str): The name of the account, typically just deleted
                from the server.
        """
        accounts = self.__data.setdefault("accounts", {})
        if username in accounts:
            del accounts[username]
            self._touch()

    def account_language(self, username: str | None) -> str | None:
        """Returns the language chosen by an account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            str | None: The chosen language code, or `None` when the account
            never chose one.
        """
        language = self._account_view(username).get("language")
        if isinstance(language, str) and language in self.available_languages:
            return language
        return None

    def set_account_language(
        self, username: str | None, code: str, *, select: bool = True
    ) -> None:
        """Stores the language chosen by an account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.
            code (str): The language code to store.
            select (bool): Whether the language also becomes the language of
                the interface. `False` when the account is not the one using
                the frontend, for example an account just created for someone
                else. Defaults to `True`.

        Raises:
            ValueError: If the language is not one of the available languages.
        """
        if code not in self.available_languages:
            raise ValueError(
                f"Unknown language '{code}': available languages are "
                f"{', '.join(self.available_languages)}."
            )
        self._account(username)["language"] = code
        if select:
            self.__data["language"] = code
        self._touch()

    def account_avatar(self, username: str | None) -> str | None:
        """Returns the avatar chosen by an account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            str | None: The file name of the chosen avatar, or `None` when the
            account never chose one.
        """
        avatar = self._account_view(username).get("avatar")
        return avatar if isinstance(avatar, str) and avatar else None

    def set_account_avatar(self, username: str | None, avatar: str) -> None:
        """Stores the avatar chosen by an account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.
            avatar (str): The file name of the chosen avatar.
        """
        self._account(username)["avatar"] = avatar
        self._touch()

    def account_show_finished_games(self, username: str | None) -> bool:
        """Whether an account chose to display the finished games.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            bool: `True` when the account enabled the display of finished
            games, `False` by default.
        """
        return self._account_view(username).get("show_finished_games") is True

    def set_account_show_finished_games(self, username: str | None, show: bool) -> None:
        """Stores the choice of an account about displaying finished games.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.
            show (bool): Whether finished games must be displayed.
        """
        self._account(username)["show_finished_games"] = show
        self._touch()

    def created_games(self, username: str | None) -> tuple[str, ...]:
        """Returns the identifiers of the games created by an account.

        The protocol does not report the creator of a game, so the frontend
        remembers the games it created on behalf of each account.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.

        Returns:
            tuple[str, ...]: The identifiers of the created games.
        """
        games = self._account_view(username).get("created_games")
        if not isinstance(games, list):
            return ()
        return tuple(item for item in games if isinstance(item, str))

    def add_created_game(self, username: str | None, game_id: str) -> None:
        """Remembers that an account created a game.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.
            game_id (str): The identifier of the created game.
        """
        section = self._account(username)
        games = section.get("created_games")
        if not isinstance(games, list):
            games = []
            section["created_games"] = games
        if game_id not in games:
            games.append(game_id)
            self._touch()

    # ------------------------------------------------------------------ #
    # Group and game metadata
    # ------------------------------------------------------------------ #
    def _group(self, group_id: str) -> dict[str, Any]:
        """Returns the metadata section of a group, creating it.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            dict[str, Any]: The mutable metadata section.
        """
        groups = self.__data.setdefault("groups", {})
        section = groups.get(group_id)
        if not isinstance(section, dict):
            section = {}
            groups[group_id] = section
        return section

    def group_illustration(self, group_id: str) -> str | None:
        """Returns the illustration chosen for a group.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            str | None: The file name of the illustration, or `None` when no
            illustration was chosen.
        """
        illustration = self._group(group_id).get("illustration")
        return illustration if isinstance(illustration, str) and illustration else None

    def set_group_illustration(self, group_id: str, illustration: str) -> None:
        """Stores the illustration chosen for a group.

        Args:
            group_id (str): The identifier of the group.
            illustration (str): The file name of the illustration.
        """
        self._group(group_id)["illustration"] = illustration
        self._touch()

    def banned_users(self, group_id: str) -> tuple[str, ...]:
        """Returns the users banned from a group.

        The protocol offers no group ban mechanism, so this list is enforced
        by the frontend only.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            tuple[str, ...]: The names of the banned users.
        """
        banned = self._group(group_id).get("banned_users")
        if not isinstance(banned, list):
            return ()
        return tuple(item for item in banned if isinstance(item, str))

    def ban_user(self, group_id: str, username: str) -> None:
        """Adds a user to the ban list of a group.

        Args:
            group_id (str): The identifier of the group.
            username (str): The name of the user to ban.
        """
        section = self._group(group_id)
        banned = section.get("banned_users")
        if not isinstance(banned, list):
            banned = []
            section["banned_users"] = banned
        if username not in banned:
            banned.append(username)
            self._touch()

    def unban_user(self, group_id: str, username: str) -> None:
        """Removes a user from the ban list of a group.

        Args:
            group_id (str): The identifier of the group.
            username (str): The name of the user to unban.
        """
        banned = self._group(group_id).get("banned_users")
        if isinstance(banned, list) and username in banned:
            banned.remove(username)
            self._touch()

    def forget_group(self, group_id: str) -> None:
        """Removes every local metadata attached to a group.

        Args:
            group_id (str): The identifier of the group.
        """
        groups = self.__data.setdefault("groups", {})
        if group_id in groups:
            del groups[group_id]
            self._touch()

    def game_illustration(self, game_id: str) -> str | None:
        """Returns the illustration chosen for a game.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            str | None: The file name of the illustration, or `None` when no
            illustration was chosen.
        """
        games = self.__data.setdefault("games", {})
        section = games.get(game_id)
        if not isinstance(section, dict):
            return None
        illustration = section.get("illustration")
        return illustration if isinstance(illustration, str) and illustration else None

    def set_game_illustration(self, game_id: str, illustration: str) -> None:
        """Stores the illustration chosen for a game.

        Args:
            game_id (str): The identifier of the game.
            illustration (str): The file name of the illustration.
        """
        games = self.__data.setdefault("games", {})
        section = games.get(game_id)
        if not isinstance(section, dict):
            section = {}
            games[game_id] = section
        section["illustration"] = illustration
        self._touch()
