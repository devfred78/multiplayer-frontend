"""Constants, enumerations and path resolution for multiplayer-frontend.

This module gathers every value shared by the other modules of the frontend:
the client access levels and user roles defined by the multiplayer protocol,
the game states and their associated colours, the protocol command names, the
network defaults and the resolution of the local file system paths (language
catalogues, images and the three configuration files).
"""

import os
from enum import IntEnum, StrEnum
from pathlib import Path

from multiplayer.client import (
    DEFAULT_MULTICAST_GROUP,
    DEFAULT_MULTICAST_PORT,
    DEFAULT_PORT,
)

# Name of the former single file storing every frontend characteristic. It is
# no longer written, but is still migrated automatically on start-up.
CONFIG_FILE_NAME = "frontend.json"

# Names of the three files used now: the connection to the multiplayer server,
# the local preferences and the user data (accounts, groups and games).
SERVER_CONFIG_FILE_NAME = "frontend-server.json"
SETTINGS_CONFIG_FILE_NAME = "frontend-settings.json"
DATA_CONFIG_FILE_NAME = "frontend-data.json"

# Directory, next to the settings file, holding one sub-directory for each
# server profile created after the first one (see `FrontendConfig`).
PROFILES_DIRECTORY_NAME = "profiles"

# Environment variables allowing the user to override the default locations.
# `CONFIG_PATH_ENV_VAR` is kept for backward compatibility: it designates the
# primary path from which the three file names are derived.
CONFIG_PATH_ENV_VAR = "MULTIPLAYER_FRONTEND_CONFIG"
SERVER_CONFIG_PATH_ENV_VAR = "MULTIPLAYER_FRONTEND_SERVER_CONFIG"
SETTINGS_CONFIG_PATH_ENV_VAR = "MULTIPLAYER_FRONTEND_SETTINGS_CONFIG"
DATA_CONFIG_PATH_ENV_VAR = "MULTIPLAYER_FRONTEND_DATA_CONFIG"
IMAGES_PATH_ENV_VAR = "MULTIPLAYER_FRONTEND_IMAGES"

# Schema version of the configuration files. It is stored in each of them.
CONFIG_VERSION = 1

# Network defaults, mirrored from the multiplayer library.
DEFAULT_SERVER_HOST = "127.0.0.1"
DEFAULT_SERVER_PORT = DEFAULT_PORT
DEFAULT_DISCOVERY_GROUP = DEFAULT_MULTICAST_GROUP
DEFAULT_DISCOVERY_PORT = DEFAULT_MULTICAST_PORT

# Maximum duration, in seconds, of a search for servers on the local network.
DISCOVERY_TIMEOUT = 60.0

# Duration, in seconds, of a single discovery attempt inside that search.
DISCOVERY_STEP_TIMEOUT = 2.0

# Duration, in seconds, of the discovery request asking its name to a server
# the frontend connected to without knowing it. The protocol only reveals that
# name to an administrator, or in a discovery answer. `0` disables the request.
SERVER_NAME_DISCOVERY_TIMEOUT = 1.0

# Default network parameters of the embedded web server hosting the interface.
DEFAULT_UI_HOST = "127.0.0.1"
DEFAULT_UI_PORT = 8080

# Period, in seconds, between two refreshes of the displayed server data.
REFRESH_PERIOD = 10.0

# Period, in seconds, between two reads of the server notification queue.
NOTIFICATION_PERIOD = 0.5

# Maximum time, in seconds, spent waiting for the answer to a request.
REQUEST_TIMEOUT = 10.0

# Maximum time, in seconds, spent waiting for the answer to a request that
# makes the server drop every connected client, and therefore usually never
# answers: setting the name or the password of the server.
DISRUPTIVE_REQUEST_TIMEOUT = 2.0


class AccessLevel(IntEnum):
    """Access level granted by the multiplayer server to a client.

    The levels are hierarchical: a client owning a given level may use the
    requests of that level and of every lower level.
    """

    OPEN = 0
    BASE = 1
    PLAYER = 2
    GROUP_ADMIN = 3
    ADMIN = 4

    @classmethod
    def from_name(cls, name: str | None) -> AccessLevel:
        """Converts an access level name sent by the server into a member.

        Args:
            name (str | None): The access level name, as found in the
                `access_level` field of an `AUTH_RESPONSE` message.

        Returns:
            AccessLevel: The matching member, or `AccessLevel.OPEN` when the
            name is unknown or missing.
        """
        if not name:
            return cls.OPEN
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.OPEN


class UserRole(StrEnum):
    """Role of an authenticated user on the multiplayer server.

    The values are the role names used by the protocol. Note that the server
    administrator role is named `SERVER_ADMIN` while the matching access level
    is named `ADMIN`.
    """

    PLAYER = "PLAYER"
    GROUP_ADMIN = "GROUP_ADMIN"
    SERVER_ADMIN = "SERVER_ADMIN"

    @classmethod
    def from_name(cls, name: str | None) -> UserRole:
        """Converts a role name sent by the server into a member.

        Args:
            name (str | None): The role name, as found in the `role` field of
                an `AUTH_RESPONSE` message.

        Returns:
            UserRole: The matching member, or `UserRole.PLAYER` when the name
            is unknown or missing.
        """
        if not name:
            return cls.PLAYER
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.PLAYER

    @property
    def access_level(self) -> AccessLevel:
        """The access level granted to a user owning this role.

        Returns:
            AccessLevel: The matching access level.
        """
        return _ROLE_ACCESS_LEVELS[self]


# Access level granted by each user role.
_ROLE_ACCESS_LEVELS: dict[UserRole, AccessLevel] = {
    UserRole.PLAYER: AccessLevel.PLAYER,
    UserRole.GROUP_ADMIN: AccessLevel.GROUP_ADMIN,
    UserRole.SERVER_ADMIN: AccessLevel.ADMIN,
}


class GameState(StrEnum):
    """State of a game, as reported by the multiplayer server."""

    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    PAUSING = "PAUSING"
    FINISHED = "FINISHED"

    @classmethod
    def from_name(cls, name: str | None) -> GameState:
        """Converts a game state name sent by the server into a member.

        Args:
            name (str | None): The state name, as found in the `state` field
                of a game summary.

        Returns:
            GameState: The matching member, or `GameState.PENDING` when the
            name is unknown or missing.
        """
        if not name:
            return cls.PENDING
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.PENDING


class FinishedGameDeletionAuthority(IntEnum):
    """Actors allowed to delete a finished game, when deletion is enabled.

    The values are cumulative: each level includes the actors of the previous
    one. They mirror the values used by the multiplayer server.
    """

    SERVER_ADMIN = 0
    GROUP_ADMIN = 1
    CREATOR = 2

    @classmethod
    def from_value(cls, value: int) -> FinishedGameDeletionAuthority:
        """Converts a value read from the server into a member.

        Args:
            value (int): The value sent in the server configuration.

        Returns:
            FinishedGameDeletionAuthority: The matching member, or
            `SERVER_ADMIN` when the value is unknown.
        """
        try:
            return cls(value)
        except ValueError:
            return cls.SERVER_ADMIN


class PendingGameDeletionAuthority(IntEnum):
    """Actors allowed to delete a pending game, when deletion is enabled.

    The values are cumulative: each level includes the actors of the previous
    one. They mirror the values used by the multiplayer server.
    """

    SERVER_ADMIN = 0
    GROUP_ADMIN = 1
    CREATOR = 2

    @classmethod
    def from_value(cls, value: int) -> PendingGameDeletionAuthority:
        """Converts a value read from the server into a member.

        Args:
            value (int): The value sent in the server configuration.

        Returns:
            PendingGameDeletionAuthority: The matching member, or
            `SERVER_ADMIN` when the value is unknown.
        """
        try:
            return cls(value)
        except ValueError:
            return cls.SERVER_ADMIN


class GameColor(StrEnum):
    """Colour of the square representing a game in the user interface."""

    GREEN = "green"
    YELLOW = "yellow"
    ORANGE = "orange"
    RED = "red"


class ParticipationRole(StrEnum):
    """Role held by a player in a game."""

    PLAYER = "PLAYER"
    OBSERVER = "OBSERVER"


class MainAreaMode(StrEnum):
    """Mode of the main area of the window, selected from the menu area."""

    HOME = "home"
    USER_MANAGEMENT = "user_management"
    PLAYER_TEMPLATES = "player_templates"
    GAME_TEMPLATES = "game_templates"
    SERVER_SETTINGS = "server_settings"


class OptionKind(StrEnum):
    """Type of a player customisation option of a player creation template.

    The type decides the field drawn for the option in the player creation
    form: a checkbox, a number, a drop-down list or a text field.
    """

    CHECK = "CHECK"
    RANGE = "RANGE"
    LIST = "LIST"
    TEXT = "TEXT"

    @classmethod
    def from_name(cls, name: str | None) -> OptionKind:
        """Converts an option type name sent by the server into a member.

        Args:
            name (str | None): The type name, as found in the `type` field of
                an option.

        Returns:
            OptionKind: The matching member, or `OptionKind.TEXT` when the
            name is unknown or missing.
        """
        if not name:
            return cls.TEXT
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.TEXT


class OptionTarget(StrEnum):
    """Location of the value of an option in the created player."""

    ATTRIBUTE = "ATTRIBUTE"
    STATIC = "STATIC"
    DYNAMIC = "DYNAMIC"

    @classmethod
    def from_name(cls, name: str | None) -> OptionTarget:
        """Converts an option target name sent by the server into a member.

        Args:
            name (str | None): The target name, as found in the `target`
                field of an option.

        Returns:
            OptionTarget: The matching member, or `OptionTarget.STATIC` when
            the name is unknown or missing.
        """
        if not name:
            return cls.STATIC
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.STATIC


# The only attribute of a player an option may target: its name.
PLAYER_NAME_ATTRIBUTE = "name"

# Option types whose value may become the name of the player, which is a
# string.
NAME_OPTION_KINDS = (OptionKind.TEXT, OptionKind.LIST)

# Optional protocol feature offering the player creation templates.
FEATURE_PLAYER_FACTORY = "player_factory"

# Optional protocol feature offering the game creation templates.
FEATURE_GAME_FACTORY = "game_factory"


class TemplateKind(StrEnum):
    """Kind of a creation template held by the multiplayer server.

    The values are the ones of the `factory_type` field of the
    `FACTORY_TEMPLATE_*` messages of the protocol.
    """

    PLAYER = "player_factory"
    GAME = "game_factory"


class GameAttribute(StrEnum):
    """Attribute of a game an option of a game creation template may target.

    The values are the ones of the `attribute` field of an option of a game
    creation template.
    """

    NAME = "name"
    PASSWORD = "password"
    MIN_PLAYERS = "min_players"
    MAX_PLAYERS = "max_players"
    MAX_OBSERVERS = "max_observers"
    TURN_BASED = "turn_based"
    PLAYER_FACTORY_TEMPLATE = "player_factory_template"
    OBSERVER_PASSWORD = "observer_password"


# Option types accepted by each attribute of a game. The numbers of players
# and of spectators additionally require an integer option.
GAME_ATTRIBUTE_KINDS: dict[GameAttribute, tuple[OptionKind, ...]] = {
    GameAttribute.NAME: (OptionKind.TEXT, OptionKind.LIST),
    GameAttribute.PASSWORD: (OptionKind.TEXT,),
    GameAttribute.MIN_PLAYERS: (OptionKind.RANGE,),
    GameAttribute.MAX_PLAYERS: (OptionKind.RANGE,),
    GameAttribute.MAX_OBSERVERS: (OptionKind.RANGE,),
    GameAttribute.TURN_BASED: (OptionKind.CHECK,),
    GameAttribute.PLAYER_FACTORY_TEMPLATE: (OptionKind.TEXT, OptionKind.LIST),
    GameAttribute.OBSERVER_PASSWORD: (OptionKind.TEXT,),
}

# Runtime constants a text option may use in its default value.
TEXT_RUNTIME_CONSTANTS = (
    "%%USERNAME%%",
    "%%GAMENAME%%",
    "%%SERVERNAME%%",
    "%%CLIENTADDRESS%%",
    "%%SERVERADDRESS%%",
    "%%CURRENT_TIME%%",
    "%%RANDOM_NUMBER%%",
)

# Runtime constants a text option of a game creation template may use in its
# default value: no game exists yet when it is evaluated, so `%%GAMENAME%%`
# is replaced by the name of the group.
GAME_TEXT_RUNTIME_CONSTANTS = (
    "%%USERNAME%%",
    "%%GROUPNAME%%",
    "%%SERVERNAME%%",
    "%%CLIENTADDRESS%%",
    "%%SERVERADDRESS%%",
    "%%CURRENT_TIME%%",
    "%%RANDOM_NUMBER%%",
)

# Runtime constant drawing a random value of a numeric option.
RANDOM_NUMBER_CONSTANT = "%%RANDOM_NUMBER%%"

# Runtime constant drawing a random choice of a list option.
RANDOM_CHOICE_CONSTANT = "%%RANDOM_CHOICE%%"


class GameAction(StrEnum):
    """Action requested through a `GAME_CONTROL` request."""

    START = "START"
    PAUSE = "PAUSE"
    RESUME = "RESUME"
    STOP = "STOP"


class ServerAction(StrEnum):
    """Action requested through a `SERVER_CONTROL` request."""

    STOP = "STOP"
    RESTART = "RESTART"


class Command(StrEnum):
    """Names of the protocol commands used by the frontend."""

    SERVER_AUTH = "SERVER_AUTH"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGOUT = "USER_LOGOUT"
    USER_CREATE = "USER_CREATE"
    USER_UPDATE = "USER_UPDATE"
    USER_DELETE = "USER_DELETE"
    USER_LIST = "USER_LIST"
    USER_LIST_ALL = "USER_LIST_ALL"
    PLAYER_CREATE = "PLAYER_CREATE"
    PLAYER_LIST = "PLAYER_LIST"
    PLAYER_UPDATE = "PLAYER_UPDATE"
    PLAYER_LIST_ALL = "PLAYER_LIST_ALL"
    GAME_CREATE = "GAME_CREATE"
    GAME_LIST = "GAME_LIST"
    GAME_PARTICIPANTS_LIST = "GAME_PARTICIPANTS_LIST"
    GAME_JOIN = "GAME_JOIN"
    GAME_LEAVE = "GAME_LEAVE"
    GAME_CONTROL = "GAME_CONTROL"
    GAME_DELETE = "GAME_DELETE"
    GAME_DELETE_PENDING = "GAME_DELETE_PENDING"
    GAME_KICK = "GAME_KICK"
    GAME_FACTORY_GET = "GAME_FACTORY_GET"
    GAME_FACTORY_JOIN = "GAME_FACTORY_JOIN"
    FACTORY_TEMPLATE_LIST = "FACTORY_TEMPLATE_LIST"
    FACTORY_TEMPLATE_GET = "FACTORY_TEMPLATE_GET"
    FACTORY_TEMPLATE_CREATE = "FACTORY_TEMPLATE_CREATE"
    FACTORY_TEMPLATE_UPDATE = "FACTORY_TEMPLATE_UPDATE"
    FACTORY_TEMPLATE_DELETE = "FACTORY_TEMPLATE_DELETE"
    GROUP_CREATE = "GROUP_CREATE"
    GROUP_LIST = "GROUP_LIST"
    GROUP_DELETE = "GROUP_DELETE"
    GROUP_SUBSCRIBE = "GROUP_SUBSCRIBE"
    GROUP_UNSUBSCRIBE = "GROUP_UNSUBSCRIBE"
    GROUP_PASSWORD_SET = "GROUP_PASSWORD_SET"
    GROUP_FACTORY_GET = "GROUP_FACTORY_GET"
    GROUP_FACTORY_SET = "GROUP_FACTORY_SET"
    SERVER_INFO_GET = "SERVER_INFO_GET"
    SERVER_CONFIG_GET = "SERVER_CONFIG_GET"
    SERVER_CONFIG_SET = "SERVER_CONFIG_SET"
    SERVER_CONTROL = "SERVER_CONTROL"
    SERVER_PERSISTENCE_SAVE = "SERVER_PERSISTENCE_SAVE"


# Notification types the frontend subscribes to.
WATCHED_NOTIFICATIONS = (
    "SERVER_SHUTDOWN",
    "GROUP_GAME_ADDED",
    "GROUP_GAME_REMOVED",
    "GROUP_GAME_UPDATED",
    "GAME_DELETED",
    "GAME_STATE_CHANGED",
    "GAME_FACTORY_UPDATED",
    "GAME_CREATION_FACTORY_UPDATED",
)

# Notification type announcing that the values taken in a game changed.
FACTORY_UPDATE_NOTIFICATION = "GAME_FACTORY_UPDATED"

# Notification type announcing that the values taken by the games of a group
# changed.
GAME_CREATION_FACTORY_UPDATE_NOTIFICATION = "GAME_CREATION_FACTORY_UPDATED"

# Notification type announcing that a finished or pending game was deleted
# from the server. Both deletion requests emit the same notification.
GAME_DELETED_NOTIFICATION = "GAME_DELETED"

# Subdirectories of the images directory.
AVATARS_DIR_NAME = "avatars"
SITE_ICONS_DIR_NAME = "site-icons"
ILLUSTRATIONS_DIR_NAME = "illustrations"
MASTERS_DIR_NAME = "masters"
BACKGROUNDS_DIR_NAME = "backgrounds"
CHARACTERS_DIR_NAME = "characters"
USERS_AVATARS_DIR_NAME = "users"
MANIFEST_FILE_NAME = "manifest.json"

# Prefix of the configuration values referencing an uploaded avatar. The rest
# of the value is `<user UUID>/<file name>` under `avatars/users/`.
UPLOADED_AVATAR_PREFIX = "users/"

# Names given to the images uploaded for a user, according to their format.
UPLOADED_AVATAR_FILE_NAMES = {"JPEG": "avatar.jpg", "PNG": "avatar.png"}

# Formats accepted for an avatar uploaded by a user.
UPLOADED_AVATAR_FORMATS = ("JPEG", "PNG")

# Number of bytes in one mebibyte, used for the configurable size limit.
BYTES_PER_MB = 1024 * 1024

# Default maximum size of an avatar uploaded by a user, in bytes (10 MiB).
DEFAULT_MAX_AVATAR_FILE_SIZE = 10 * BYTES_PER_MB

# Dimension, in pixels, of the square image produced by a crop.
AVATAR_OUTPUT_SIZE = 512

# Dimension, in pixels, of a cropped site icon.
SITE_ICON_OUTPUT_SIZE = 64

# The ten icons offered in the frontend settings, in display order.
SITE_ICON_PRESETS = (
    "dice",
    "crown",
    "star",
    "heart",
    "shield",
    "rocket",
    "globe",
    "flame",
    "rook",
    "trophy",
)

# Directory holding the original images while they are being cropped.
CROP_STAGING_DIR_NAME = ".staging"

# Name of the default neutral avatar SVG file.
DEFAULT_AVATAR_FILE_NAME = "avatar_default.svg"

# Name of the default illustration file for groups and games.
DEFAULT_ILLUSTRATION_FILE_NAME = "game_group_default.png"

# Resolutions of the generated avatar variants (square, in pixels).
AVATAR_VARIANT_SIZES = (32, 64, 128, 256, 512, 1024)

# Minimum side size, in pixels, for a master image.
MIN_MASTER_IMAGE_SIZE = 1024

# URL prefix under which the images directory is published by the web server.
IMAGES_URL_PREFIX = "/images"


def package_directory() -> Path:
    """Returns the directory containing the frontend package.

    Returns:
        Path: The absolute path of the `multiplayer_frontend` package.
    """
    return Path(__file__).resolve().parent


def languages_directory() -> Path:
    """Returns the directory containing the language catalogues.

    Returns:
        Path: The absolute path of the directory holding the
        `frontend_<language>.lng` files.
    """
    return package_directory() / "languages"


def project_directory() -> Path:
    """Returns the root directory of the project, when it can be located.

    The images of the frontend are stored outside of the package, in the
    `images/` directory of the project. This function walks up from the
    package directory looking for that directory, and falls back to the
    current working directory when it is not found (installed package).

    Returns:
        Path: The directory expected to contain the `images/` subdirectory.
    """
    candidates: tuple[Path, ...] = (
        Path.cwd(),
        *package_directory().parents,
    )
    for candidate in candidates:
        if (candidate / "images").is_dir():
            return candidate
    return Path.cwd()


def images_directory() -> Path:
    """Returns the directory containing the images of the frontend.

    The `MULTIPLAYER_FRONTEND_IMAGES` environment variable takes precedence
    over the automatic resolution.

    Returns:
        Path: The absolute path of the images directory.
    """
    override = os.environ.get(IMAGES_PATH_ENV_VAR)
    if override:
        return Path(override).expanduser().resolve()
    return project_directory() / "images"


def config_path() -> Path:
    """Returns the primary path of the frontend configuration.

    This is the legacy `frontend.json` location, kept for backward
    compatibility. The `MULTIPLAYER_FRONTEND_CONFIG` environment variable
    takes precedence over the default location, which is the current working
    directory.

    Returns:
        Path: The absolute path of the primary configuration file.
    """
    override = os.environ.get(CONFIG_PATH_ENV_VAR)
    if override:
        return Path(override).expanduser().resolve()
    return Path.cwd() / CONFIG_FILE_NAME


def split_config_paths(path: Path) -> tuple[Path, Path, Path, Path]:
    """Derives the legacy and the three current configuration paths.

    The given path may be the legacy `frontend.json` or the current
    `frontend-server.json`: both resolve to the same set of files. Any other
    name is used as a stem, so `<dir>/settings.json` gives
    `<dir>/settings-server.json`, `<dir>/settings-settings.json` and
    `<dir>/settings-data.json`.

    Args:
        path (Path): One of the configuration paths of a frontend instance.

    Returns:
        tuple[Path, Path, Path, Path]: The legacy path, then the paths of the
        server, settings and data files, in that order.
    """
    stem = path.stem.removesuffix("-server")
    return (
        path.with_name(f"{stem}.json"),
        path.with_name(f"{stem}-server.json"),
        path.with_name(f"{stem}-settings.json"),
        path.with_name(f"{stem}-data.json"),
    )


def _overridden_path(env_var: str, default: Path) -> Path:
    """Returns an environment override of a configuration path, when set."""
    override = os.environ.get(env_var)
    return Path(override).expanduser().resolve() if override else default


def server_config_path() -> Path:
    """Returns the path of the file holding the server connection settings."""
    return _overridden_path(
        SERVER_CONFIG_PATH_ENV_VAR, split_config_paths(config_path())[1]
    )


def settings_config_path() -> Path:
    """Returns the path of the file holding the local preferences."""
    return _overridden_path(
        SETTINGS_CONFIG_PATH_ENV_VAR, split_config_paths(config_path())[2]
    )


def data_config_path() -> Path:
    """Returns the path of the file holding accounts, groups and games."""
    return _overridden_path(
        DATA_CONFIG_PATH_ENV_VAR, split_config_paths(config_path())[3]
    )
