"""Tests of the constants, enumerations and paths of the frontend."""

from pathlib import Path

import pytest
from multiplayer.client import (
    DEFAULT_MULTICAST_GROUP,
    DEFAULT_MULTICAST_PORT,
    DEFAULT_PORT,
)

from multiplayer_frontend import constants
from multiplayer_frontend.constants import (
    CONFIG_FILE_NAME,
    CONFIG_PATH_ENV_VAR,
    DATA_CONFIG_PATH_ENV_VAR,
    DEFAULT_DISCOVERY_GROUP,
    DEFAULT_DISCOVERY_PORT,
    DEFAULT_SERVER_PORT,
    DISRUPTIVE_REQUEST_TIMEOUT,
    IMAGES_PATH_ENV_VAR,
    REQUEST_TIMEOUT,
    SERVER_CONFIG_PATH_ENV_VAR,
    SETTINGS_CONFIG_PATH_ENV_VAR,
    WATCHED_NOTIFICATIONS,
    AccessLevel,
    Command,
    FinishedGameDeletionAuthority,
    GameState,
    PendingGameDeletionAuthority,
    UserRole,
    config_path,
    data_config_path,
    images_directory,
    languages_directory,
    package_directory,
    project_directory,
    server_config_path,
    settings_config_path,
    split_config_paths,
)


def test_the_deletion_authorities_are_cumulative() -> None:
    """The three authorities are ordered from the most restrictive one."""
    assert (
        FinishedGameDeletionAuthority.SERVER_ADMIN
        < FinishedGameDeletionAuthority.GROUP_ADMIN
        < FinishedGameDeletionAuthority.CREATOR
    )
    assert (
        FinishedGameDeletionAuthority.from_value(1)
        is FinishedGameDeletionAuthority.GROUP_ADMIN
    )
    assert (
        FinishedGameDeletionAuthority.from_value(9)
        is FinishedGameDeletionAuthority.SERVER_ADMIN
    )
    assert Command.GAME_DELETE == "GAME_DELETE"
    assert "GAME_DELETED" in WATCHED_NOTIFICATIONS


def test_the_pending_deletion_authorities_are_cumulative() -> None:
    """Pending-game deletion mirrors the finished-game authorities."""
    assert (
        PendingGameDeletionAuthority.SERVER_ADMIN
        < PendingGameDeletionAuthority.GROUP_ADMIN
        < PendingGameDeletionAuthority.CREATOR
    )
    assert (
        PendingGameDeletionAuthority.from_value(1)
        is PendingGameDeletionAuthority.GROUP_ADMIN
    )
    assert (
        PendingGameDeletionAuthority.from_value(9)
        is PendingGameDeletionAuthority.SERVER_ADMIN
    )
    assert Command.GAME_DELETE_PENDING == "GAME_DELETE_PENDING"


# ---------------------------------------------------------------------- #
# Network defaults
# ---------------------------------------------------------------------- #
def test_the_network_defaults_mirror_the_multiplayer_library() -> None:
    """The defaults of the frontend are the ones of the protocol library."""
    assert DEFAULT_SERVER_PORT == DEFAULT_PORT
    assert DEFAULT_DISCOVERY_GROUP == DEFAULT_MULTICAST_GROUP
    assert DEFAULT_DISCOVERY_PORT == DEFAULT_MULTICAST_PORT


def test_a_disruptive_request_waits_less_than_a_normal_one() -> None:
    """A request that usually never answers does not block for long."""
    assert 0 < DISRUPTIVE_REQUEST_TIMEOUT < REQUEST_TIMEOUT


# ---------------------------------------------------------------------- #
# Access levels and roles
# ---------------------------------------------------------------------- #
def test_the_access_levels_are_ordered() -> None:
    """Each access level includes the rights of the lower levels."""
    assert (
        AccessLevel.OPEN
        < AccessLevel.BASE
        < AccessLevel.PLAYER
        < AccessLevel.GROUP_ADMIN
        < AccessLevel.ADMIN
    )


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("BASE", AccessLevel.BASE),
        ("admin", AccessLevel.ADMIN),
        ("Group_Admin", AccessLevel.GROUP_ADMIN),
        ("unknown", AccessLevel.OPEN),
        ("", AccessLevel.OPEN),
        (None, AccessLevel.OPEN),
    ],
)
def test_an_access_level_is_read_from_its_name(
    name: str | None, expected: AccessLevel
) -> None:
    """An access level name sent by the server is converted to a member.

    Args:
        name (str | None): The name sent by the server.
        expected (AccessLevel): The expected member.
    """
    assert AccessLevel.from_name(name) is expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("PLAYER", UserRole.PLAYER),
        ("server_admin", UserRole.SERVER_ADMIN),
        ("Group_Admin", UserRole.GROUP_ADMIN),
        ("ADMIN", UserRole.PLAYER),
        ("", UserRole.PLAYER),
        (None, UserRole.PLAYER),
    ],
)
def test_a_role_is_read_from_its_name(name: str | None, expected: UserRole) -> None:
    """A role name sent by the server is converted to a member.

    The server administrator role is named `SERVER_ADMIN`, so the name of the
    matching access level is not a role name.

    Args:
        name (str | None): The name sent by the server.
        expected (UserRole): The expected member.
    """
    assert UserRole.from_name(name) is expected


@pytest.mark.parametrize(
    ("role", "level"),
    [
        (UserRole.PLAYER, AccessLevel.PLAYER),
        (UserRole.GROUP_ADMIN, AccessLevel.GROUP_ADMIN),
        (UserRole.SERVER_ADMIN, AccessLevel.ADMIN),
    ],
)
def test_each_role_grants_its_access_level(role: UserRole, level: AccessLevel) -> None:
    """The access level of an authenticated user follows their role.

    Args:
        role (UserRole): The role of the user.
        level (AccessLevel): The access level granted by that role.
    """
    assert role.access_level is level


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("IN_PROGRESS", GameState.IN_PROGRESS),
        ("pausing", GameState.PAUSING),
        ("FINISHED", GameState.FINISHED),
        ("STARTED", GameState.PENDING),
        ("", GameState.PENDING),
        (None, GameState.PENDING),
    ],
)
def test_a_game_state_is_read_from_its_name(
    name: str | None, expected: GameState
) -> None:
    """A game state name sent by the server is converted to a member.

    Args:
        name (str | None): The name sent by the server.
        expected (GameState): The expected member.
    """
    assert GameState.from_name(name) is expected


def test_the_commands_are_named_like_the_protocol() -> None:
    """The value of each command is the name used on the wire."""
    for command in Command:
        assert command.value == command.name


def test_the_watched_notifications_include_the_server_shutdown() -> None:
    """The frontend is told when the server is about to stop."""
    assert "SERVER_SHUTDOWN" in WATCHED_NOTIFICATIONS
    assert len(set(WATCHED_NOTIFICATIONS)) == len(WATCHED_NOTIFICATIONS)


# ---------------------------------------------------------------------- #
# Paths
# ---------------------------------------------------------------------- #
def test_the_language_catalogues_ship_with_the_package() -> None:
    """The catalogues are found next to the source files of the package."""
    assert package_directory() == Path(constants.__file__).resolve().parent
    assert (languages_directory() / "frontend_en.lng").is_file()


def test_the_images_of_the_project_are_found(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """In the source tree, the images directory of the project is used."""
    monkeypatch.delenv(IMAGES_PATH_ENV_VAR, raising=False)

    assert (project_directory() / "images").is_dir()
    assert images_directory() == project_directory() / "images"


def test_the_images_directory_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The environment variable takes precedence over the project images."""
    monkeypatch.setenv(IMAGES_PATH_ENV_VAR, str(tmp_path))

    assert images_directory() == tmp_path.resolve()


def test_the_current_directory_is_the_fallback_project_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without any images directory, the current directory is used.

    This is the situation of an installed package run from anywhere.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(constants, "package_directory", lambda: tmp_path / "pkg")

    assert project_directory() == tmp_path


def test_the_configuration_file_defaults_to_the_current_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The primary configuration file is looked for in the current directory."""
    monkeypatch.delenv(CONFIG_PATH_ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)

    assert config_path() == tmp_path / CONFIG_FILE_NAME


def test_the_configuration_file_can_be_overridden(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The environment variable takes precedence over the default location."""
    target = tmp_path / "elsewhere" / "settings.json"
    monkeypatch.setenv(CONFIG_PATH_ENV_VAR, str(target))

    assert config_path() == target.resolve()


def test_the_three_files_are_derived_from_the_primary_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The current paths are the siblings of the primary path."""
    monkeypatch.setenv(CONFIG_PATH_ENV_VAR, str(tmp_path / "frontend.json"))
    for variable in (
        SERVER_CONFIG_PATH_ENV_VAR,
        SETTINGS_CONFIG_PATH_ENV_VAR,
        DATA_CONFIG_PATH_ENV_VAR,
    ):
        monkeypatch.delenv(variable, raising=False)

    assert server_config_path() == tmp_path / "frontend-server.json"
    assert settings_config_path() == tmp_path / "frontend-settings.json"
    assert data_config_path() == tmp_path / "frontend-data.json"


def test_the_three_files_can_be_overridden_individually(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Each file has its own environment override."""
    for variable, expected in (
        (SERVER_CONFIG_PATH_ENV_VAR, "server.json"),
        (SETTINGS_CONFIG_PATH_ENV_VAR, "preferences.json"),
        (DATA_CONFIG_PATH_ENV_VAR, "data.json"),
    ):
        target = tmp_path / expected
        monkeypatch.setenv(variable, str(target))
        assert {
            SERVER_CONFIG_PATH_ENV_VAR: server_config_path,
            SETTINGS_CONFIG_PATH_ENV_VAR: settings_config_path,
            DATA_CONFIG_PATH_ENV_VAR: data_config_path,
        }[variable]() == target


def test_splitting_a_server_path_gives_the_same_files(tmp_path: Path) -> None:
    """A server path and its legacy path resolve to the same four files."""
    legacy = tmp_path / "frontend.json"
    server = tmp_path / "frontend-server.json"

    assert split_config_paths(server) == split_config_paths(legacy)
