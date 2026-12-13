"""Persistence of the frontend characteristics in three JSON files.

The frontend stores everything that must survive a restart and that the
multiplayer server does not manage. The information is split by nature:

* the server file holds the connection to the multiplayer server;
* the settings file holds the local preferences (languages, site name,
  maximum avatar size);
* the data file holds the accounts, the groups and the games, including the
  interface customisations of each account, the identifier used to store its
  uploaded avatar, and the illustrations and bans the protocol does not
  expose.

Former versions stored everything in a single `frontend.json` file. It is
migrated automatically on start-up into the three files and then archived.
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
    DATA_CONFIG_PATH_ENV_VAR,
    DEFAULT_MAX_AVATAR_FILE_SIZE,
    DEFAULT_SERVER_HOST,
    DEFAULT_SERVER_PORT,
    SETTINGS_CONFIG_PATH_ENV_VAR,
    server_config_path,
    split_config_paths,
)
from .exceptions import ConfigurationError
from .site_icon import is_valid_reference

logger = logging.getLogger(__name__)

# Language code used when the configuration file does not select one.
DEFAULT_LANGUAGE = "en"

# Languages shipped with the frontend.
DEFAULT_AVAILABLE_LANGUAGES = ("en", "fr")

# Name of the site shown in the browser when no name is configured and the
# frontend is not connected to a multiplayer server.
DEFAULT_SITE_NAME = "frontend"

# Key used to store the customisations of an unauthenticated user.
GUEST_KEY = "guest"

# Number of attempts made to replace the configuration file, and delay, in
# seconds, before the first retry (doubled at each new attempt). Under Windows,
# another process (IDE, indexer, antivirus) may briefly open the file right
# after it changed, which makes its replacement fail with an access denied
# error for a few milliseconds.
REPLACE_ATTEMPTS = 8
REPLACE_RETRY_DELAY = 0.01

# Keys written in each file. `version` is duplicated on purpose: every file
# is self-describing and a mismatch between the three versions is easy to see.
SERVER_KEYS = ("version", "server")
SETTINGS_KEYS = (
    "version",
    "available_languages",
    "language",
    "site_name",
    "site_icon",
    "max_avatar_file_size",
)
DATA_KEYS = ("version", "accounts", "groups", "games")


class FrontendConfig:
    """Reads, updates and saves the characteristics of the frontend.

    The configuration is loaded when the object is instantiated: each file is
    read when it exists, and created with default values otherwise. A former
    single `frontend.json` file is split and archived first. Every
    modification is written back to the files immediately, so that the state
    on disk always matches the state of the running frontend.

    Attributes:
        path (Path): The path of the server connection file.
        settings_path (Path): The path of the local preferences file.
        data_path (Path): The path of the accounts, groups and games file.
        legacy_path (Path): The path of the former single file, when present.
    """

    def __init__(
        self,
        path: Path | None = None,
        *,
        settings_path: Path | None = None,
        data_path: Path | None = None,
        autosave: bool = True,
    ):
        """Initializes the configuration and loads the files.

        Args:
            path (Path | None): The path of the server connection file. A
                legacy `frontend.json` path is accepted and migrated. When
                `None`, the path returned by
                `multiplayer_frontend.constants.server_config_path` is used.
                Defaults to `None`.
            settings_path (Path | None): The path of the preferences file.
                When `None`, it is derived from `path` or read from the
                environment. Defaults to `None`.
            data_path (Path | None): The path of the user data file. When
                `None`, it is derived from `path` or read from the
                environment. Defaults to `None`.
            autosave (bool): Whether every modification is written to the
                files immediately. Defaults to `True`.

        Raises:
            ConfigurationError: If a file exists but cannot be read or
                parsed, or if a file cannot be created.
        """
        primary = path if path is not None else server_config_path()
        legacy, server, settings, data = split_config_paths(primary)
        self.legacy_path: Path = legacy
        self.path: Path = server
        self.settings_path: Path = self._override(
            settings_path, SETTINGS_CONFIG_PATH_ENV_VAR, settings
        )
        self.data_path: Path = self._override(data_path, DATA_CONFIG_PATH_ENV_VAR, data)
        self.__autosave: bool = autosave
        self.__data: dict[str, Any] = self._default_data()
        self._load()

    @staticmethod
    def _override(path: Path | None, env_var: str, default: Path) -> Path:
        """Returns an explicit path, an environment override or a default."""
        if path is not None:
            return path
        override = os.environ.get(env_var)
        return Path(override).expanduser().resolve() if override else default

    def _stores(self) -> tuple[tuple[Path, tuple[str, ...]], ...]:
        """Returns the path and the keys of each stored file, in order."""
        return (
            (self.path, SERVER_KEYS),
            (self.settings_path, SETTINGS_KEYS),
            (self.data_path, DATA_KEYS),
        )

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
            "site_name": "",
            "site_icon": "",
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
        """Loads the three files, migrating a former single file first.

        Raises:
            ConfigurationError: If a file cannot be read, parsed or created.
        """
        self._migrate_legacy()
        loaded: dict[str, Any] = {}
        for file_path, keys in self._stores():
            loaded.update(self._read_store(file_path, keys))
        self.__data = self._merged(self._default_data(), loaded)
        self._drop_obsolete_entries()

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        """Reads a JSON object from a configuration file.

        Args:
            path (Path): The file to read.

        Returns:
            dict[str, Any]: The content of the file.

        Raises:
            ConfigurationError: If the file cannot be read, parsed or does
                not contain a JSON object.
        """
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            logger.exception("Cannot read the configuration file.")
            raise ConfigurationError(
                f"Cannot read the configuration file '{path}': {exc}"
            ) from exc
        except json.JSONDecodeError as exc:
            logger.exception("Cannot parse the configuration file.")
            raise ConfigurationError(
                f"The configuration file '{path}' is not valid JSON: {exc}"
            ) from exc
        if not isinstance(content, dict):
            raise ConfigurationError(
                f"The configuration file '{path}' must contain a JSON "
                f"object, got {type(content).__name__}."
            )
        return content

    def _read_store(self, path: Path, keys: tuple[str, ...]) -> dict[str, Any]:
        """Reads one of the three configuration files.

        A missing file is created with the default values of its keys.

        Args:
            path (Path): The file to read.
            keys (tuple[str, ...]): The keys belonging to that file.

        Returns:
            dict[str, Any]: The content of the file, merged with its defaults.

        Raises:
            ConfigurationError: If the file cannot be read or parsed.
        """
        defaults = {
            key: value for key, value in self._default_data().items() if key in keys
        }
        if not path.exists():
            self._write_store(path, defaults)
            return defaults
        return self._merged(defaults, self._read_json(path))

    def _migrate_legacy(self) -> None:
        """Splits a former `frontend.json` file and archives the original.

        Only the missing files are written, so values explicitly provided by
        the environment (the server connection in a container) are not
        overwritten. When all three files already exist, they are left as
        they are and the legacy file is merely archived.
        """
        if not self.legacy_path.exists():
            return

        content = self._read_json(self.legacy_path)
        self.__data = self._merged(self._default_data(), content)
        self._drop_obsolete_entries()

        for file_path, keys in self._stores():
            if file_path.exists():
                continue
            self._write_store(
                file_path,
                {key: self.__data[key] for key in keys if key in self.__data},
            )

        archive = self._archive_path()
        try:
            os.replace(self.legacy_path, archive)
        except OSError as exc:
            logger.exception("Cannot archive the former configuration file.")
            raise ConfigurationError(
                f"Cannot archive the configuration file '{self.legacy_path}': {exc}"
            ) from exc
        logger.info(
            "Migrated '%s' into three files; the original is kept as '%s'.",
            self.legacy_path,
            archive,
        )

    def _archive_path(self) -> Path:
        """Builds a unique archive name for the former single file."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        base = f"{self.legacy_path.stem}.migrated-{stamp}"
        candidate = self.legacy_path.with_name(base + self.legacy_path.suffix)
        counter = 1
        while candidate.exists():
            candidate = self.legacy_path.with_name(
                f"{base}-{counter}{self.legacy_path.suffix}"
            )
            counter += 1
        return candidate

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
        """Writes the configuration to the three files.

        Each file is written atomically, through a temporary file replacing
        the previous version once complete, so that an interrupted write
        cannot leave a truncated configuration behind.

        Raises:
            ConfigurationError: If a file cannot be written.
        """
        for file_path, keys in self._stores():
            content = {key: self.__data[key] for key in keys if key in self.__data}
            self._write_store(file_path, content)

    def _write_store(self, path: Path, content: dict[str, Any]) -> None:
        """Writes one configuration file atomically.

        Args:
            path (Path): The file to write.
            content (dict[str, Any]): The keys belonging to that file.

        Raises:
            ConfigurationError: If the file cannot be written.
        """
        temporary_path: str | None = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle, temporary_path = tempfile.mkstemp(
                dir=str(path.parent), prefix=".frontend-", suffix=".json"
            )
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(content, stream, indent=2, ensure_ascii=False)
                stream.write("\n")
            self._replace(temporary_path, path)
        except OSError as exc:
            logger.exception("Cannot write the configuration file.")
            raise ConfigurationError(
                f"Cannot write the configuration file '{path}': {exc}"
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

    def _replace(self, temporary_path: str, target: Path) -> None:
        """Replaces a configuration file by a completely written one.

        An access denied error is retried a few times, since it is usually
        caused by another process holding the file open for a short while.

        Args:
            temporary_path (str): The path of the new version of the file.
            target (Path): The file to replace.

        Raises:
            OSError: If the file still cannot be replaced after the last
                attempt.
        """
        delay = REPLACE_RETRY_DELAY
        for attempt in range(1, REPLACE_ATTEMPTS + 1):
            try:
                os.replace(temporary_path, target)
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
    # Site name
    # ------------------------------------------------------------------ #
    @property
    def site_name(self) -> str:
        """The name chosen for the site, shown in the browser navigation bar.

        An empty value means that the name of the connected multiplayer
        server is used, or `frontend` when the frontend is disconnected. That
        effective name is computed by `ApplicationState.site_name`.

        Returns:
            str: The configured name, or an empty string when the name is
            automatic.
        """
        name = self.__data.get("site_name")
        return name if isinstance(name, str) else ""

    @site_name.setter
    def site_name(self, name: str) -> None:
        """Changes the name shown in the browser navigation bar.

        Args:
            name (str): The new name. An empty string restores the automatic
                name, that is the name of the connected multiplayer server, or
                `frontend` when disconnected.

        Raises:
            TypeError: If the name is not a string.
        """
        if not isinstance(name, str):
            raise TypeError(f"The site name must be a string, got {name!r}.")
        self.__data["site_name"] = name.strip()
        self._touch()

    @property
    def site_icon(self) -> str:
        """The reference of the icon shown in the browser navigation bar.

        An empty value selects the default dice icon. Preset icons are
        referenced as `presets/<name>.svg` and a personal icon as
        `site-icon.png`.

        Returns:
            str: The configured reference, or an empty string for the
            default icon.
        """
        reference = self.__data.get("site_icon")
        return reference if isinstance(reference, str) else ""

    @site_icon.setter
    def site_icon(self, reference: str) -> None:
        """Changes the icon shown in the browser navigation bar.

        Args:
            reference (str): The new reference, or an empty string to select
                the default icon.

        Raises:
            ValueError: If the reference does not designate an icon of the
                icons directory.
        """
        if reference and not is_valid_reference(reference):
            raise ValueError(f"Invalid site icon reference: {reference!r}.")
        self.__data["site_icon"] = reference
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
                logger.warning(
                    "Ignoring the invalid UUID %r of an account.", identifier
                )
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

    def remove_created_game(self, username: str | None, game_id: str) -> None:
        """Forgets that an account created a deleted game.

        Args:
            username (str | None): The account name, or `None` for an
                unauthenticated user.
            game_id (str): The identifier of the deleted game.
        """
        games = self._account_view(username).get("created_games")
        if not isinstance(games, list) or game_id not in games:
            return
        self._account(username)["created_games"].remove(game_id)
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
