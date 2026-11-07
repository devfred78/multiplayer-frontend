"""Tests of the persistence of the frontend characteristics."""

import json
import os
from pathlib import Path

import pytest

from multiplayer_frontend import config as config_module
from multiplayer_frontend.config import (
    DEFAULT_AVAILABLE_LANGUAGES,
    DEFAULT_LANGUAGE,
    GUEST_KEY,
    REPLACE_ATTEMPTS,
    FrontendConfig,
)
from multiplayer_frontend.constants import CONFIG_VERSION
from multiplayer_frontend.exceptions import ConfigurationError


def test_a_missing_file_is_created_with_default_values(config_path: Path) -> None:
    """Loading a missing configuration creates it with default values."""
    config = FrontendConfig(config_path)

    assert config_path.exists()
    content = json.loads(config_path.read_text(encoding="utf-8"))
    assert content["version"] == CONFIG_VERSION
    assert content["language"] == DEFAULT_LANGUAGE
    assert tuple(content["available_languages"]) == DEFAULT_AVAILABLE_LANGUAGES
    assert config.language == DEFAULT_LANGUAGE


def test_an_existing_file_is_loaded(config_path: Path) -> None:
    """The values stored in the file are loaded."""
    config_path.write_text(
        json.dumps(
            {
                "version": CONFIG_VERSION,
                "available_languages": ["en", "fr"],
                "language": "fr",
                "server": {"host": "10.0.0.5", "port": 5555, "use_tls": True},
            }
        ),
        encoding="utf-8",
    )

    config = FrontendConfig(config_path)

    assert config.language == "fr"
    assert config.server["host"] == "10.0.0.5"
    assert config.server["port"] == 5555
    assert config.server["use_tls"] is True


def test_an_unreadable_file_raises(config_path: Path) -> None:
    """A file that is not valid JSON raises a configuration error."""
    config_path.write_text("{ this is not json", encoding="utf-8")

    with pytest.raises(ConfigurationError) as raised:
        FrontendConfig(config_path)

    assert str(config_path) in str(raised.value)


def test_a_file_holding_something_else_than_an_object_raises(
    config_path: Path,
) -> None:
    """A file holding a JSON array raises a configuration error."""
    config_path.write_text("[1, 2, 3]", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        FrontendConfig(config_path)


def test_unknown_and_partial_sections_do_not_break_the_load(
    config_path: Path,
) -> None:
    """Unknown keys are ignored and missing ones keep their default value."""
    config_path.write_text(
        json.dumps({"unexpected": True, "server": {"port": 4242}}), encoding="utf-8"
    )

    config = FrontendConfig(config_path)

    assert config.server["port"] == 4242
    assert config.server["host"] == "127.0.0.1"
    assert config.language == DEFAULT_LANGUAGE


def test_every_change_is_written_to_the_file(config_path: Path) -> None:
    """A modification is saved without an explicit call to `save`."""
    config = FrontendConfig(config_path)

    config.language = "fr"

    content = json.loads(config_path.read_text(encoding="utf-8"))
    assert content["language"] == "fr"


def test_saving_can_be_postponed(config_path: Path) -> None:
    """With `autosave` disabled, the file is only written on demand."""
    config = FrontendConfig(config_path, autosave=False)

    config.language = "fr"
    assert json.loads(config_path.read_text(encoding="utf-8"))["language"] == "en"

    config.save()
    assert json.loads(config_path.read_text(encoding="utf-8"))["language"] == "fr"


def test_saving_leaves_no_temporary_file_behind(config_path: Path) -> None:
    """The atomic write does not leave its temporary file on disk."""
    config = FrontendConfig(config_path)

    config.save()

    assert [path.name for path in config_path.parent.iterdir()] == [config_path.name]


def busy_replace(
    monkeypatch: pytest.MonkeyPatch, failures: int
) -> list[tuple[str, Path]]:
    """Makes the replacement of a file fail as if another process held it.

    Args:
        monkeypatch (pytest.MonkeyPatch): The patching fixture.
        failures (int): The number of attempts refused before the replacement
            succeeds.

    Returns:
        list[tuple[str, Path]]: The arguments of every attempt, in order.
    """
    attempts: list[tuple[str, Path]] = []
    replace = os.replace

    def refuse(source: str, target: Path) -> None:
        attempts.append((source, target))
        if len(attempts) <= failures:
            raise PermissionError(13, "Access is denied", str(target))
        replace(source, target)

    monkeypatch.setattr(config_module, "REPLACE_RETRY_DELAY", 0.0)
    monkeypatch.setattr(config_module.os, "replace", refuse)
    return attempts


def test_a_file_briefly_held_by_another_process_is_saved(
    monkeypatch: pytest.MonkeyPatch, config_path: Path
) -> None:
    """A transient access denied error is retried until the file is written."""
    config = FrontendConfig(config_path)
    attempts = busy_replace(monkeypatch, failures=3)

    config.language = "fr"

    assert len(attempts) == 4
    assert json.loads(config_path.read_text(encoding="utf-8"))["language"] == "fr"
    assert [path.name for path in config_path.parent.iterdir()] == [config_path.name]


def test_a_file_held_for_too_long_by_another_process_raises(
    monkeypatch: pytest.MonkeyPatch, config_path: Path
) -> None:
    """A lasting access denied error ends up raising a configuration error."""
    config = FrontendConfig(config_path)
    attempts = busy_replace(monkeypatch, failures=REPLACE_ATTEMPTS)

    with pytest.raises(ConfigurationError):
        config.language = "fr"

    assert len(attempts) == REPLACE_ATTEMPTS
    assert [path.name for path in config_path.parent.iterdir()] == [config_path.name]


def test_selecting_an_unknown_language_raises(config: FrontendConfig) -> None:
    """Only an available language may be selected."""
    with pytest.raises(ValueError) as raised:
        config.language = "de"

    assert "de" in str(raised.value)


def test_the_set_of_languages_cannot_be_emptied(config: FrontendConfig) -> None:
    """At least one language must remain available."""
    with pytest.raises(ValueError):
        config.available_languages = []


def test_replacing_the_set_of_languages(config: FrontendConfig) -> None:
    """The set of available languages can be replaced."""
    config.available_languages = ("en", "fr", "es")

    assert config.available_languages == ("en", "fr", "es")
    config.language = "es"
    assert config.language == "es"


def test_a_stored_language_outside_the_available_ones_is_ignored(
    config_path: Path,
) -> None:
    """A language no longer available falls back to the default one."""
    config_path.write_text(
        json.dumps({"available_languages": ["en"], "language": "fr"}), encoding="utf-8"
    )

    config = FrontendConfig(config_path)

    assert config.language == DEFAULT_LANGUAGE


def test_remembering_a_server(config: FrontendConfig) -> None:
    """The characteristics of a connection are stored."""
    config.remember_server(
        "192.168.1.20", 65432, use_tls=True, name="Main", password="secret"
    )

    assert config.server == {
        "host": "192.168.1.20",
        "port": 65432,
        "use_tls": True,
        "name": "Main",
        "password": "secret",
    }


def test_remembering_a_server_on_an_invalid_port_raises(
    config: FrontendConfig,
) -> None:
    """An out-of-range TCP port is refused."""
    with pytest.raises(ValueError) as raised:
        config.remember_server("127.0.0.1", 70000)

    assert "70000" in str(raised.value)


def test_updating_the_name_of_the_stored_server(config: FrontendConfig) -> None:
    """The name of the stored server can be updated on its own."""
    config.remember_server("127.0.0.1", 65432)

    config.update_server_name("Renamed server")

    assert config.server["name"] == "Renamed server"
    assert config.server["host"] == "127.0.0.1"


def test_the_customisations_of_an_account_are_stored(config: FrontendConfig) -> None:
    """The language and the avatar of an account are stored per account."""
    config.set_account_language("alice", "fr")
    config.set_account_avatar("alice", "wq.png")
    config.set_account_avatar("bob", "bk.png")

    assert config.account_language("alice") == "fr"
    assert config.account_avatar("alice") == "wq.png"
    assert config.account_avatar("bob") == "bk.png"
    assert config.account_language("bob") is None


def test_choosing_a_language_for_an_account_selects_it(config: FrontendConfig) -> None:
    """The language chosen by an account becomes the current one."""
    config.set_account_language("alice", "fr")

    assert config.language == "fr"


def test_an_unknown_language_is_refused_for_an_account(
    config: FrontendConfig,
) -> None:
    """Only an available language may be stored for an account."""
    with pytest.raises(ValueError):
        config.set_account_language("alice", "it")


def test_the_customisations_of_an_unauthenticated_user_are_stored(
    config: FrontendConfig, config_path: Path
) -> None:
    """An unauthenticated user has their own customisation section."""
    config.set_account_avatar(None, "bn.png")

    assert config.account_avatar(None) == "bn.png"
    content = json.loads(config_path.read_text(encoding="utf-8"))
    assert content["accounts"][GUEST_KEY]["avatar"] == "bn.png"


def test_the_created_games_are_remembered(config: FrontendConfig) -> None:
    """The games created by an account are remembered, without duplicates."""
    config.add_created_game("alice", "game-1")
    config.add_created_game("alice", "game-2")
    config.add_created_game("alice", "game-1")

    assert config.created_games("alice") == ("game-1", "game-2")
    assert config.created_games("bob") == ()


def test_the_language_of_another_account_can_be_stored_alone(
    config: FrontendConfig,
) -> None:
    """Storing the language of an account may leave the interface as it is."""
    config.set_account_language("alice", "fr", select=False)

    assert config.account_language("alice") == "fr"
    assert config.language == DEFAULT_LANGUAGE


def test_the_customisations_of_an_account_can_be_forgotten(
    config: FrontendConfig, config_path: Path
) -> None:
    """Forgetting an account removes its section, and only that one."""
    config.set_account_avatar("alice", "wq.png")
    config.set_account_avatar("bob", "bk.png")

    config.forget_account("alice")
    config.forget_account("unknown")

    assert config.account_avatar("alice") is None
    assert config.account_avatar("bob") == "bk.png"
    stored = json.loads(config_path.read_text(encoding="utf-8"))["accounts"]
    assert "alice" not in stored


def test_the_participations_of_former_versions_are_dropped(
    config_path: Path,
) -> None:
    """The joined games stored by former versions are removed on loading."""
    config_path.write_text(
        json.dumps(
            {
                "accounts": {
                    "alice": {
                        "language": "fr",
                        "participations": {"game-1": "OBSERVER"},
                    },
                    "guest": {"participations": {"game-2": "PLAYER"}},
                }
            }
        ),
        encoding="utf-8",
    )

    config = FrontendConfig(config_path)
    config.set_account_avatar("alice", "wq.png")

    stored = json.loads(config_path.read_text(encoding="utf-8"))["accounts"]
    assert stored["alice"] == {"language": "fr", "avatar": "wq.png"}
    assert "guest" not in stored


def test_reading_the_customisations_of_a_name_stores_nothing(
    config_path: Path,
) -> None:
    """Reading the customisations of an unknown name creates no section."""
    config = FrontendConfig(config_path)
    config.set_account_avatar("alice", "wq.png")

    assert config.account_avatar("guest-1234abcd") is None
    assert config.account_language("guest-1234abcd") is None
    assert config.created_games("guest-1234abcd") == ()
    assert config.account_avatar(None) is None
    config.set_account_language("alice", "fr", select=False)

    stored = json.loads(config_path.read_text(encoding="utf-8"))["accounts"]
    assert stored == {"alice": {"avatar": "wq.png", "language": "fr"}}


def test_the_empty_sections_of_former_versions_are_dropped(
    config_path: Path,
) -> None:
    """The empty account sections stored by former versions are removed."""
    config_path.write_text(
        json.dumps(
            {
                "accounts": {
                    "alice": {"language": "fr"},
                    "guest": {},
                    "guest-1234abcd": {},
                }
            }
        ),
        encoding="utf-8",
    )

    config = FrontendConfig(config_path)
    config.set_account_avatar("alice", "wq.png")

    stored = json.loads(config_path.read_text(encoding="utf-8"))["accounts"]
    assert stored == {"alice": {"language": "fr", "avatar": "wq.png"}}


def test_the_illustration_of_a_group_is_stored(config: FrontendConfig) -> None:
    """The illustration chosen for a group is stored."""
    config.set_group_illustration("group-1", "Chess.png")

    assert config.group_illustration("group-1") == "Chess.png"
    assert config.group_illustration("group-2") is None


def test_the_illustration_of_a_game_is_stored(config: FrontendConfig) -> None:
    """The illustration chosen for a game is stored."""
    config.set_game_illustration("game-1", "Poker.png")

    assert config.game_illustration("game-1") == "Poker.png"
    assert config.game_illustration("game-2") is None


def test_the_bans_of_a_group_are_stored(config: FrontendConfig) -> None:
    """The users banned from a group are stored, without duplicates."""
    config.ban_user("group-1", "bob")
    config.ban_user("group-1", "bob")
    config.ban_user("group-1", "carol")

    assert config.banned_users("group-1") == ("bob", "carol")


def test_a_ban_can_be_removed(config: FrontendConfig) -> None:
    """A ban can be lifted, and lifting an absent one does nothing."""
    config.ban_user("group-1", "bob")

    config.unban_user("group-1", "bob")
    config.unban_user("group-1", "dave")

    assert config.banned_users("group-1") == ()


def test_deleting_a_group_forgets_its_metadata(config: FrontendConfig) -> None:
    """Deleting a group removes its illustration and its bans."""
    config.set_group_illustration("group-1", "Chess.png")
    config.ban_user("group-1", "bob")

    config.forget_group("group-1")

    assert config.group_illustration("group-1") is None
    assert config.banned_users("group-1") == ()


def test_the_exposed_data_is_a_copy(config: FrontendConfig) -> None:
    """Modifying the exposed content does not modify the configuration."""
    snapshot = config.data
    snapshot["language"] = "fr"
    snapshot["server"]["host"] = "10.0.0.1"

    assert config.language == DEFAULT_LANGUAGE
    assert config.server["host"] == "127.0.0.1"


def test_the_configuration_survives_a_reload(config_path: Path) -> None:
    """Everything stored is read back by a new configuration object."""
    first = FrontendConfig(config_path)
    first.remember_server("127.0.0.1", 65432, name="Test server")
    first.set_account_language("alice", "fr")
    first.set_account_avatar("alice", "wq.png")
    first.add_created_game("alice", "game-1")
    first.set_group_illustration("group-1", "Chess.png")
    first.ban_user("group-1", "bob")

    second = FrontendConfig(config_path)

    assert second.language == "fr"
    assert second.server["name"] == "Test server"
    assert second.account_avatar("alice") == "wq.png"
    assert second.created_games("alice") == ("game-1",)
    assert second.group_illustration("group-1") == "Chess.png"
    assert second.banned_users("group-1") == ("bob",)


def test_a_directory_that_does_not_exist_yet_is_created(tmp_path: Path) -> None:
    """The configuration file may be stored in a missing directory."""
    path = tmp_path / "nested" / "frontend.json"

    FrontendConfig(path)

    assert path.exists()


def test_writing_into_a_missing_parent_of_a_file_raises(tmp_path: Path) -> None:
    """A path whose parent is a file cannot hold the configuration."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")

    with pytest.raises(ConfigurationError):
        FrontendConfig(blocker / "frontend.json")
