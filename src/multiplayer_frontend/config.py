"""Persistence of the frontend characteristics in JSON files.

The frontend stores everything that must survive a restart and that the
multiplayer server does not manage. The information is split by nature:

* the server file holds the connection to the multiplayer server and the
  preferences of the profile (language, site name, site icon, maximum avatar
  size);
* the settings file holds the preferences shared by all the profiles (the
  available languages) and the index of the server profiles;
* the data file holds the accounts, the groups and the games, including the
  interface customisations of each account, the identifier used to store its
  uploaded avatar, and the illustrations and bans the protocol does not
  expose.

The server file and the data file belong to a server profile: the frontend
can use several multiplayer servers, one after the other, and finds again the
connection, the preferences, the accounts, the groups and the games of the
server it connects to. A profile is recognised by the permanent identifier of its server, not by
its address. The first profile keeps the files used by former versions, where
they are; every other profile has its own directory in `profiles/`, next to
the settings file. The settings file is shared by all the profiles. Former versions kept the
preferences of the profiles in the settings file: they are copied into the
server file of every profile on start-up.

Former versions stored everything in a single `frontend.json` file. It is
migrated automatically on start-up into the three files and then archived.
"""

import json
import logging
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import (
    CONFIG_VERSION,
    DATA_CONFIG_FILE_NAME,
    DATA_CONFIG_PATH_ENV_VAR,
    DEFAULT_MAX_AVATAR_FILE_SIZE,
    DEFAULT_SERVER_HOST,
    DEFAULT_SERVER_PORT,
    PROFILES_DIRECTORY_NAME,
    SERVER_CONFIG_FILE_NAME,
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
# Preferences which each server profile customises independently.
BANNER_COLORS = ("blue", "green", "purple", "red", "orange")
PROFILE_SETTINGS_KEYS = (
    "language", "site_name", "site_banner", "site_icon", "max_avatar_file_size"
)
SERVER_KEYS = ("version", "server", *PROFILE_SETTINGS_KEYS)
SETTINGS_KEYS = (
    "version",
    "available_languages",
    "profiles",
    "active_profile",
)
DATA_KEYS = ("version", "accounts", "groups", "games")


@dataclass(frozen=True)
class Profile:
    """The description of a server profile.

    Attributes:
        id (str): The local identifier of the profile.
        name (str): The readable name of the server, when known.
        label (str): The name given to the profile by the user, possibly
            empty.
        instance_id (str | None): The permanent identifier of the server the
            profile belongs to. It is `None` until the profile has been used
            with a server announcing one.
        host (str): The last address used to reach the server.
        port (int): The last TCP port used to reach the server.
        use_tls (bool): Whether the last connection used TLS.
    """

    id: str
    name: str
    label: str
    instance_id: str | None
    host: str
    port: int
    use_tls: bool

    @property
    def display_name(self) -> str:
        """The name to show for the profile.

        Returns:
            str: The label of the user, else the name of the server, else its
            address.
        """
        return self.label or self.name or f"{self.host}:{self.port}"


class FrontendConfig:
    """Reads, updates and saves the characteristics of the frontend.

    The configuration is loaded when the object is instantiated: each file is
    read when it exists, and created with default values otherwise. A former
    single `frontend.json` file is split and archived first. Every
    modification is written back to the files immediately, so that the state
    on disk always matches the state of the running frontend.

    Attributes:
        path (Path): The path of the server connection file of the active
            profile.
        settings_path (Path): The path of the local preferences file.
        data_path (Path): The path of the accounts, groups and games file of
            the active profile.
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
        # The files of the first profile, which are those of former versions.
        self.__root_path: Path = self.path
        self.__root_data_path: Path = self.data_path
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
            "site_banner": BANNER_COLORS[0],
            "site_icon": "",
            "max_avatar_file_size": DEFAULT_MAX_AVATAR_FILE_SIZE,
            "profiles": {},
            "active_profile": None,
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
        self._migrate_profile_settings()
        # The settings give the active profile, which gives the other files.
        loaded: dict[str, Any] = self._read_store(self.settings_path, SETTINGS_KEYS)
        self.__data = self._merged(self._default_data(), loaded)
        active = self._valid_active_profile()
        if active is not None:
            self.path, self.data_path = self._profile_paths(active)
        for file_path, keys in self._stores():
            if file_path != self.settings_path:
                loaded.update(self._read_store(file_path, keys))
        self.__data = self._merged(self._default_data(), loaded)
        self._drop_obsolete_entries()
        self._ensure_profiles()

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

        # An existing settings file keeps its own preferences, which are copied
        # into the profiles afterwards.
        settings_existed = self.settings_path.exists()
        for file_path, keys in self._stores():
            if file_path.exists():
                if file_path == self.path and not settings_existed:
                    self._complete_server_file(content)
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

    def _complete_server_file(self, legacy: dict[str, Any]) -> None:
        """Adds the preferences of a former file to an existing server file.

        The connection of that file, typically provided by the environment, is
        kept as it is.

        Args:
            legacy (dict[str, Any]): The content of the former single file.
        """
        stored = self._read_json(self.path)
        missing = {
            key: legacy[key]
            for key in PROFILE_SETTINGS_KEYS
            if key in legacy and key not in stored
        }
        if missing:
            stored.update(missing)
            self._write_store(self.path, stored)

    def _migrate_profile_settings(self) -> None:
        """Copies the preferences of former versions into every profile.

        Former versions kept the language, the site name, the site icon and the
        maximum avatar size in the settings file, shared by all the profiles.
        Each server file receives the values it lacks, so that every profile
        starts with the preferences it used to share. The settings file loses
        these keys the next time it is saved.

        Raises:
            ConfigurationError: If a file cannot be read or written.
        """
        if not self.settings_path.exists():
            return
        raw = self._read_json(self.settings_path)
        inherited = {key: raw[key] for key in PROFILE_SETTINGS_KEYS if key in raw}
        if not inherited:
            return
        index = raw.get("profiles")
        paths = [
            self._entry_paths(profile_id, entry)[0]
            for profile_id, entry in (index.items() if isinstance(index, dict) else ())
            if isinstance(entry, dict)
        ] or [self.__root_path]
        for server_path in paths:
            content = (
                self._read_json(server_path)
                if server_path.exists()
                else {"version": CONFIG_VERSION}
            )
            missing = {k: v for k, v in inherited.items() if k not in content}
            if missing:
                content.update(missing)
                self._write_store(server_path, content)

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
    def site_banner(self) -> str:
        """The current profile's board game banner palette."""
        color = self.__data.get("site_banner")
        return color if isinstance(color, str) and color in BANNER_COLORS else BANNER_COLORS[0]

    @site_banner.setter
    def site_banner(self, color: str) -> None:
        if color not in BANNER_COLORS:
            raise ValueError("Unknown banner palette")
        self.__data["site_banner"] = color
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
    # Server profiles
    # ------------------------------------------------------------------ #
    @property
    def profiles_directory(self) -> Path:
        """The directory holding the profiles created after the first one.

        Returns:
            Path: The `profiles` directory, next to the settings file.
        """
        return self.settings_path.parent / PROFILES_DIRECTORY_NAME

    def _profiles_index(self) -> dict[str, Any]:
        """Returns the index of the profiles, as stored in the settings."""
        profiles = self.__data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
            self.__data["profiles"] = profiles
        return profiles

    def _valid_active_profile(self) -> str | None:
        """Returns the identifier of the profile to use, when there is one."""
        index = self._profiles_index()
        active = self.__data.get("active_profile")
        if isinstance(active, str) and isinstance(index.get(active), dict):
            return active
        for profile_id, entry in index.items():
            if isinstance(entry, dict):
                return profile_id
        return None

    def _profile_paths(self, profile_id: str) -> tuple[Path, Path]:
        """Returns the server file and the data file of a profile.

        Args:
            profile_id (str): The identifier of the profile.

        Returns:
            tuple[Path, Path]: The paths of the server file and of the data
            file. The first profile keeps the files of former versions.

        Raises:
            ConfigurationError: If the directory of the profile, stored in
                the settings, is not a plain directory name.
        """
        return self._entry_paths(profile_id, self._profiles_index().get(profile_id))

    def _entry_paths(self, profile_id: str, entry: Any) -> tuple[Path, Path]:
        """Returns the files of a profile from its index entry.

        Args:
            profile_id (str): The identifier of the profile.
            entry (Any): The entry of the profile in the index.

        Returns:
            tuple[Path, Path]: The paths of the server file and of the data
            file.

        Raises:
            ConfigurationError: If the directory of the profile is not a
                plain directory name.
        """
        directory = entry.get("directory") if isinstance(entry, dict) else None
        if not isinstance(directory, str) or not directory:
            return self.__root_path, self.__root_data_path
        if Path(directory).name != directory or directory in (".", ".."):
            raise ConfigurationError(
                f"Invalid directory '{directory}' for the profile '{profile_id}'."
            )
        base = self.profiles_directory / directory
        return base / SERVER_CONFIG_FILE_NAME, base / DATA_CONFIG_FILE_NAME

    def _entry_from_server(self, directory: str | None) -> dict[str, Any]:
        """Builds the index entry of a profile from the loaded server block."""
        server = self.server
        port = server.get("port")
        return {
            "name": server.get("name") if isinstance(server.get("name"), str) else "",
            "label": "",
            "instance_id": None,
            "host": server.get("host") if isinstance(server.get("host"), str) else "",
            "port": port if isinstance(port, int) else DEFAULT_SERVER_PORT,
            "use_tls": bool(server.get("use_tls", False)),
            "directory": directory,
        }

    def _ensure_profiles(self) -> None:
        """Makes sure that an active profile exists, creating the first one.

        The first profile adopts the connection and the data loaded from the
        files of former versions, which stay where they are.
        """
        changed = False
        active = self._valid_active_profile()
        if active is None:
            active = str(uuid.uuid4())
            self._profiles_index()[active] = self._entry_from_server(None)
            changed = True
        if self.__data.get("active_profile") != active:
            self.__data["active_profile"] = active
            changed = True
        if self._sync_active_entry():
            changed = True
        if changed:
            self._touch()

    def _sync_active_entry(self) -> bool:
        """Copies the server block into the index entry of the active profile.

        Returns:
            bool: `True` when the index changed.
        """
        entry = self._profiles_index().get(self.active_profile_id)
        if not isinstance(entry, dict):
            return False
        fresh = self._entry_from_server(entry.get("directory"))
        changed = False
        for key in ("name", "host", "port", "use_tls"):
            if entry.get(key) != fresh[key]:
                entry[key] = fresh[key]
                changed = True
        return changed

    @staticmethod
    def _profile_from_entry(profile_id: str, entry: dict[str, Any]) -> Profile:
        """Builds the description of a profile from its index entry."""
        instance_id = entry.get("instance_id")
        port = entry.get("port")
        return Profile(
            id=profile_id,
            name=entry.get("name") if isinstance(entry.get("name"), str) else "",
            label=entry.get("label") if isinstance(entry.get("label"), str) else "",
            instance_id=instance_id if isinstance(instance_id, str) and instance_id else None,
            host=entry.get("host") if isinstance(entry.get("host"), str) else "",
            port=port if isinstance(port, int) else DEFAULT_SERVER_PORT,
            use_tls=bool(entry.get("use_tls", False)),
        )

    @property
    def active_profile_id(self) -> str:
        """The identifier of the profile whose files are in use.

        Returns:
            str: The identifier of the active profile.
        """
        active = self.__data.get("active_profile")
        return active if isinstance(active, str) else ""

    @property
    def profiles(self) -> tuple[Profile, ...]:
        """The known profiles, in the order they were created.

        Returns:
            tuple[Profile, ...]: The profiles, the active one included.
        """
        return tuple(
            self._profile_from_entry(profile_id, entry)
            for profile_id, entry in self._profiles_index().items()
            if isinstance(entry, dict)
        )

    def profile(self, profile_id: str) -> Profile:
        """Returns the description of a profile.

        Args:
            profile_id (str): The identifier of the profile.

        Returns:
            Profile: The profile.

        Raises:
            ValueError: If there is no such profile.
        """
        entry = self._profiles_index().get(profile_id)
        if not isinstance(entry, dict):
            raise ValueError(f"Unknown profile: {profile_id!r}.")  # noqa: TRY004
        return self._profile_from_entry(profile_id, entry)

    @property
    def active_profile(self) -> Profile:
        """The description of the active profile.

        Returns:
            Profile: The active profile.
        """
        return self.profile(self.active_profile_id)

    @property
    def active_profile_is_pristine(self) -> bool:
        """Whether the active profile has never been used.

        A new installation starts with a profile holding the default server
        address and no data. The first server the frontend connects to takes
        it over, instead of leaving it empty beside the profile it creates.

        Returns:
            bool: `True` when the profile belongs to no identified server,
            still has the default connection and holds no account, group or
            game.
        """
        defaults = self._default_data()["server"]
        server = self.server
        return (
            self.active_profile.instance_id is None
            and all(server.get(key) == value for key, value in defaults.items())
            and not any(self.__data.get(key) for key in ("accounts", "groups", "games"))
        )

    def profile_by_instance_id(self, instance_id: str) -> Profile | None:
        """Finds the profile of a server from its permanent identifier.

        Args:
            instance_id (str): The identifier announced by the server.

        Returns:
            Profile | None: The profile, or `None` when the server is new.
        """
        for profile in self.profiles:
            if profile.instance_id == instance_id:
                return profile
        return None

    def profile_by_address(
        self, host: str, port: int, *, unbound_only: bool = False
    ) -> Profile | None:
        """Finds a profile from the address of its server.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            unbound_only (bool): Whether to ignore the profiles which already
                belong to a server announcing an identifier. Defaults to
                `False`.

        Returns:
            Profile | None: The profile, preferring one not yet bound to an
            identifier, or `None` when none uses this address.
        """
        matches = [
            profile
            for profile in self.profiles
            if profile.port == port and profile.host.casefold() == host.casefold()
        ]
        matches.sort(key=lambda profile: profile.instance_id is not None)
        if unbound_only:
            matches = [profile for profile in matches if profile.instance_id is None]
        return matches[0] if matches else None

    def create_profile(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool = False,
        name: str = "",
        password: str | None = None,
        instance_id: str | None = None,
        label: str = "",
    ) -> Profile:
        """Creates a profile, with its own connection, preferences and games.

        The new profile does not become the active one. It starts with the
        language in use and the default value of the other preferences.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether the connection is secured with TLS 1.3.
                Defaults to `False`.
            name (str): The readable name of the server, when known.
            password (str | None): The server password, when one is required.
            instance_id (str | None): The permanent identifier of the server,
                when known.
            label (str): The name given to the profile by the user.

        Returns:
            Profile: The created profile.

        Raises:
            ValueError: If the port is invalid, or if another profile already
                belongs to the server `instance_id`.
            ConfigurationError: If the files of the profile cannot be written.
        """
        if not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"Invalid TCP port: {port}.")
        if instance_id and self.profile_by_instance_id(instance_id) is not None:
            raise ValueError(f"A profile already belongs to the server {instance_id}.")
        profile_id = str(uuid.uuid4())
        index = self._profiles_index()
        index[profile_id] = {
            "name": name,
            "label": label.strip(),
            "instance_id": instance_id or None,
            "host": host,
            "port": port,
            "use_tls": bool(use_tls),
            "directory": profile_id,
        }
        server_path, data_path = self._profile_paths(profile_id)
        defaults = self._default_data()
        # The interface keeps the language in use; the other preferences start
        # from their defaults.
        defaults["language"] = self.language
        defaults["server"] = {
            "host": host,
            "port": port,
            "use_tls": bool(use_tls),
            "name": name,
            "password": password,
        }
        try:
            for file_path, keys in ((server_path, SERVER_KEYS), (data_path, DATA_KEYS)):
                self._write_store(file_path, {key: defaults[key] for key in keys})
            self._touch()
        except ConfigurationError:
            index.pop(profile_id, None)
            raise
        return self.profile(profile_id)

    def activate_profile(self, profile_id: str) -> None:
        """Makes a profile the one whose connection and data are in use.

        The files of the profile in use are saved first, then the connection,
        the preferences, the accounts, the groups and the games of the new profile
        are loaded. The settings shared by all the profiles do not change.

        Args:
            profile_id (str): The identifier of the profile to activate.

        Raises:
            ValueError: If there is no such profile.
            ConfigurationError: If a file cannot be read, parsed or written.
        """
        self.profile(profile_id)
        if profile_id == self.active_profile_id:
            return
        self.save()
        server_path, data_path = self._profile_paths(profile_id)
        loaded: dict[str, Any] = {}
        for file_path, keys in ((server_path, SERVER_KEYS), (data_path, DATA_KEYS)):
            loaded.update(self._read_store(file_path, keys))
        merged = self._merged(self._default_data(), loaded)
        self.path, self.data_path = server_path, data_path
        for key in (*SERVER_KEYS, *DATA_KEYS):
            self.__data[key] = merged[key]
        self.__data["active_profile"] = profile_id
        self._drop_obsolete_entries()
        self._sync_active_entry()
        self._touch()

    def profile_server(self, profile_id: str) -> dict[str, Any]:
        """Returns the stored connection of a profile, active or not.

        Args:
            profile_id (str): The identifier of the profile.

        Returns:
            dict[str, Any]: The `host`, `port`, `use_tls`, `name` and
            `password` of the profile.

        Raises:
            ValueError: If there is no such profile.
            ConfigurationError: If the file of the profile cannot be read.
        """
        self.profile(profile_id)
        if profile_id == self.active_profile_id:
            return self.server
        server_path, _ = self._profile_paths(profile_id)
        defaults = {
            key: value
            for key, value in self._default_data().items()
            if key in SERVER_KEYS
        }
        stored = self._read_json(server_path) if server_path.exists() else {}
        server = self._merged(defaults, stored).get("server")
        return dict(server) if isinstance(server, dict) else {}

    def profile_settings(self, profile_id: str) -> dict[str, Any]:
        """Returns the preferences of a profile, active or not.

        Args:
            profile_id (str): The identifier of the profile.

        Returns:
            dict[str, Any]: The `language`, `site_name`, `site_icon` and
            `max_avatar_file_size` of the profile, as stored.

        Raises:
            ValueError: If there is no such profile.
            ConfigurationError: If the file of the profile cannot be read.
        """
        self.profile(profile_id)
        if profile_id == self.active_profile_id:
            return {key: self.__data.get(key) for key in PROFILE_SETTINGS_KEYS}
        server_path, _ = self._profile_paths(profile_id)
        defaults = {
            key: value
            for key, value in self._default_data().items()
            if key in PROFILE_SETTINGS_KEYS
        }
        stored = self._read_json(server_path) if server_path.exists() else {}
        return self._merged(defaults, stored)

    def site_icon_used_elsewhere(self, reference: str, profile_id: str) -> bool:
        """Tells whether a profile other than one uses a site icon.

        Args:
            reference (str): The reference of the icon.
            profile_id (str): The identifier of the profile to ignore.

        Returns:
            bool: `True` when another profile selected the same icon.
        """
        return any(
            profile.id != profile_id
            and self.profile_settings(profile.id).get("site_icon") == reference
            for profile in self.profiles
        )

    def bind_profile(self, profile_id: str, instance_id: str) -> None:
        """Binds a profile to the permanent identifier of its server.

        Args:
            profile_id (str): The identifier of the profile.
            instance_id (str): The identifier announced by the server.

        Raises:
            ValueError: If there is no such profile, or if another profile
                already belongs to that server.
        """
        profile = self.profile(profile_id)
        other = self.profile_by_instance_id(instance_id)
        if other is not None and other.id != profile_id:
            raise ValueError(f"A profile already belongs to the server {instance_id}.")
        if profile.instance_id == instance_id:
            return
        self._profiles_index()[profile_id]["instance_id"] = instance_id
        self._touch()

    def rename_profile(self, profile_id: str, label: str) -> None:
        """Changes the name given to a profile by the user.

        Args:
            profile_id (str): The identifier of the profile.
            label (str): The new name. An empty string restores the name of
                the server.

        Raises:
            ValueError: If there is no such profile.
        """
        self.profile(profile_id)
        self._profiles_index()[profile_id]["label"] = label.strip()
        self._touch()

    def profile_account_uuids(self, profile_id: str) -> tuple[str, ...]:
        """Lists the identifiers under which a profile stores avatars.

        Args:
            profile_id (str): The identifier of the profile.

        Returns:
            tuple[str, ...]: The account identifiers of the profile.

        Raises:
            ValueError: If there is no such profile.
            ConfigurationError: If the data file cannot be read.
        """
        self.profile(profile_id)
        if profile_id == self.active_profile_id:
            accounts: Any = self.__data.get("accounts")
        else:
            _, data_path = self._profile_paths(profile_id)
            accounts = (
                self._read_json(data_path).get("accounts")
                if data_path.exists()
                else None
            )
        if not isinstance(accounts, dict):
            return ()
        return tuple(
            section["uuid"]
            for section in accounts.values()
            if isinstance(section, dict) and isinstance(section.get("uuid"), str)
        )

    def delete_profile(self, profile_id: str, *, delete_data: bool = True) -> None:
        """Forgets a profile, and by default the data stored for it.

        Args:
            profile_id (str): The identifier of the profile.
            delete_data (bool): Whether to delete the files of the profile.
                Defaults to `True`.

        Raises:
            ValueError: If there is no such profile, or if it is the active
                one.
            ConfigurationError: If its files cannot be deleted.
        """
        self.profile(profile_id)
        if profile_id == self.active_profile_id:
            raise ValueError("The active profile cannot be deleted.")
        server_path, data_path = self._profile_paths(profile_id)
        entry = self._profiles_index().get(profile_id, {})
        own_directory = isinstance(entry, dict) and bool(entry.get("directory"))
        if delete_data:
            try:
                if own_directory:
                    shutil.rmtree(server_path.parent)
                else:
                    server_path.unlink(missing_ok=True)
                    data_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.exception("Cannot delete the files of a profile.")
                raise ConfigurationError(
                    f"Cannot delete the files of the profile '{profile_id}': {exc}"
                ) from exc
        del self._profiles_index()[profile_id]
        self._touch()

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
        self._sync_active_entry()
        self._touch()

    def update_server_name(self, name: str) -> None:
        """Updates the stored name of the last server used.

        Args:
            name (str): The readable name of the server.
        """
        server = self.__data.setdefault("server", {})
        server["name"] = name
        self._sync_active_entry()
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

    def account_email(self, username: str | None) -> str:
        """Return the last address saved here, since login omits it."""
        email = self._account_view(username).get("email")
        return email if isinstance(email, str) else ""

    def set_account_email(self, username: str | None, email: str) -> None:
        """Remember an address after the server accepts it."""
        self._account(username)["email"] = email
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

    def account_show_finished_games(
        self, username: str | None, group_id: str | None = None
    ) -> bool:
        """Read one group's preference, using the legacy setting for orphan games."""
        account = self._account_view(username)
        if group_id is None:
            return account.get("show_finished_games") is True
        groups = account.get("finished_game_groups")
        return isinstance(groups, dict) and groups.get(group_id) is True

    def set_account_show_finished_games(
        self, username: str | None, show: bool, group_id: str | None = None
    ) -> None:
        """Save the preference for one group or the orphan games section."""
        account = self._account(username)
        if group_id is None:
            account["show_finished_games"] = show
        else:
            groups = account.get("finished_game_groups")
            if not isinstance(groups, dict):
                groups = {}
                account["finished_game_groups"] = groups
            if show:
                groups[group_id] = True
            else:
                groups.pop(group_id, None)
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
