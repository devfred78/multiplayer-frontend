"""Tests of the server profiles stored by the frontend configuration."""

import json
from pathlib import Path

import pytest

from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.exceptions import ConfigurationError

FIRST_SERVER = "0f8fad5b-d9cb-469f-a165-70867728950e"
SECOND_SERVER = "6ba7b810-9dad-11d1-80b4-00c04fd430c8"


def test_a_new_configuration_has_one_active_profile(config: FrontendConfig) -> None:
    """The first profile exists from the start and is the active one."""
    assert len(config.profiles) == 1
    assert config.active_profile.id == config.active_profile_id
    assert config.active_profile.instance_id is None


def test_the_first_profile_adopts_the_files_of_former_versions(
    config_path: Path, server_config_path: Path, data_config_path: Path
) -> None:
    """An existing configuration becomes the first profile, files unchanged."""
    first = FrontendConfig(config_path)
    first.remember_server("nas.local", 65432, name="Nas")
    first.set_account_language("alice", "fr")

    reloaded = FrontendConfig(config_path)

    assert len(reloaded.profiles) == 1
    assert reloaded.active_profile.host == "nas.local"
    assert reloaded.active_profile.name == "Nas"
    assert reloaded.server["host"] == "nas.local"
    assert reloaded.account_language("alice") == "fr"
    assert reloaded.path == server_config_path
    assert reloaded.data_path == data_config_path
    assert not reloaded.profiles_directory.exists()


def test_a_profile_follows_the_server_it_is_used_with(config: FrontendConfig) -> None:
    """The index shows the last address and name of the active profile."""
    config.remember_server("10.0.0.5", 7000, use_tls=True, name="Lab")
    config.update_server_name("Laboratory")

    profile = config.active_profile
    assert (profile.host, profile.port, profile.use_tls) == ("10.0.0.5", 7000, True)
    assert profile.name == "Laboratory"
    assert profile.display_name == "Laboratory"
    config.rename_profile(profile.id, "My lab")
    assert config.active_profile.display_name == "My lab"
    config.rename_profile(profile.id, "")
    assert config.active_profile.display_name == "Laboratory"


def test_the_data_of_each_profile_are_isolated(config: FrontendConfig) -> None:
    """The accounts, groups and games of a profile never reach another."""
    first = config.active_profile.id
    config.remember_server("first.example", 1000, password="one")
    config.set_account_language("alice", "fr")
    config.add_created_game("alice", "game-1")
    config.set_group_illustration("group-1", "group.webp")
    config.ban_user("group-1", "mallory")

    second = config.create_profile("second.example", 2000, name="Second").id
    config.activate_profile(second)

    assert config.server["host"] == "second.example"
    assert config.server["password"] is None
    assert config.account_language("alice") is None
    assert config.created_games("alice") == ()
    assert config.group_illustration("group-1") is None
    assert config.banned_users("group-1") == ()
    config.set_account_language("alice", "en")

    config.activate_profile(first)

    assert config.server["host"] == "first.example"
    assert config.server["password"] == "one"
    assert config.account_language("alice") == "fr"
    assert config.created_games("alice") == ("game-1",)
    assert config.group_illustration("group-1") == "group.webp"
    assert config.banned_users("group-1") == ("mallory",)


def test_the_preferences_are_independent_in_each_profile(
    config: FrontendConfig, config_path: Path
) -> None:
    """The language, site name, site icon and avatar limit belong to a profile."""
    config.language = "fr"
    config.site_name = "Games"
    config.site_icon = "presets/star.svg"
    config.max_avatar_file_size = 1234
    first = config.active_profile_id
    second = config.create_profile("second.example", 2000).id

    config.activate_profile(second)

    # A new profile keeps the language in use and defaults the rest.
    assert config.language == "fr"
    assert config.site_name == ""
    assert config.site_icon == ""
    assert config.max_avatar_file_size != 1234
    config.language = "en"
    config.site_name = "Other"
    config.max_avatar_file_size = 4321

    assert config.profile_settings(first)["site_name"] == "Games"
    config.activate_profile(first)
    assert config.language == "fr"
    assert config.site_name == "Games"
    assert config.site_icon == "presets/star.svg"
    assert config.max_avatar_file_size == 1234

    reloaded = FrontendConfig(config_path)
    assert reloaded.site_name == "Games"
    assert reloaded.profile_settings(second)["language"] == "en"
    assert reloaded.profile_settings(second)["max_avatar_file_size"] == 4321


def test_the_preferences_of_former_versions_reach_every_profile(
    config: FrontendConfig, config_path: Path
) -> None:
    """Values shared in the settings file are copied into each profile."""
    second = config.create_profile("second.example", 2000).id
    settings = config.settings_path
    content = json.loads(settings.read_text("utf-8"))
    content.update({"language": "fr", "site_name": "Shared", "max_avatar_file_size": 99})
    settings.write_text(json.dumps(content), encoding="utf-8")
    server = config.path
    stored = json.loads(server.read_text("utf-8"))
    for key in ("language", "site_name", "max_avatar_file_size"):
        del stored[key]
    server.write_text(json.dumps(stored), encoding="utf-8")
    other = config.profiles_directory / second / "frontend-server.json"
    stored = json.loads(other.read_text("utf-8"))
    for key in ("language", "site_name", "max_avatar_file_size"):
        del stored[key]
    other.write_text(json.dumps(stored), encoding="utf-8")

    reloaded = FrontendConfig(config_path)

    assert (reloaded.language, reloaded.site_name) == ("fr", "Shared")
    assert reloaded.max_avatar_file_size == 99
    assert reloaded.profile_settings(second)["site_name"] == "Shared"
    reloaded.save()
    assert "site_name" not in json.loads(settings.read_text("utf-8"))


def test_the_active_profile_survives_a_restart(
    config: FrontendConfig, config_path: Path
) -> None:
    """The frontend starts again with the profile it was using."""
    second = config.create_profile("second.example", 2000, name="Second")
    config.activate_profile(second.id)
    config.set_account_language("bob", "fr")

    reloaded = FrontendConfig(config_path)

    assert reloaded.active_profile_id == second.id
    assert reloaded.server["host"] == "second.example"
    assert reloaded.account_language("bob") == "fr"
    assert len(reloaded.profiles) == 2


def test_a_new_profile_has_its_own_directory(config: FrontendConfig) -> None:
    """Profiles after the first one are stored under `profiles/`."""
    profile = config.create_profile("second.example", 2000, password="secret")

    directory = config.profiles_directory / profile.id
    stored = json.loads((directory / "frontend-server.json").read_text("utf-8"))
    assert stored["server"]["host"] == "second.example"
    assert stored["server"]["password"] == "secret"
    assert (directory / "frontend-data.json").exists()
    assert config.active_profile_id != profile.id


def test_profiles_are_found_by_identifier_and_by_address(
    config: FrontendConfig,
) -> None:
    """A server is recognised whatever the address used to reach it."""
    first = config.active_profile
    config.bind_profile(first.id, FIRST_SERVER)
    second = config.create_profile("other.example", 2000, instance_id=SECOND_SERVER)

    assert config.profile_by_instance_id(FIRST_SERVER) == config.profile(first.id)
    assert config.profile_by_instance_id(SECOND_SERVER) == second
    assert config.profile_by_instance_id("unknown") is None
    assert config.profile_by_address("OTHER.example", 2000) == second
    assert config.profile_by_address("other.example", 1) is None
    assert config.profile_by_address("other.example", 2000, unbound_only=True) is None


def test_a_server_is_bound_to_only_one_profile(config: FrontendConfig) -> None:
    """Two profiles cannot claim the same server."""
    config.bind_profile(config.active_profile_id, FIRST_SERVER)
    other = config.create_profile("other.example", 2000)

    with pytest.raises(ValueError):
        config.bind_profile(other.id, FIRST_SERVER)
    with pytest.raises(ValueError):
        config.create_profile("third.example", 3000, instance_id=FIRST_SERVER)


def test_an_unknown_profile_is_refused(config: FrontendConfig) -> None:
    """Operations on a profile that does not exist raise."""
    with pytest.raises(ValueError):
        config.profile("missing")
    with pytest.raises(ValueError):
        config.activate_profile("missing")
    with pytest.raises(ValueError):
        config.rename_profile("missing", "x")
    with pytest.raises(ValueError):
        config.delete_profile("missing")


def test_the_connection_of_an_inactive_profile_can_be_read(
    config: FrontendConfig,
) -> None:
    """The stored connection is available without activating the profile."""
    other = config.create_profile(
        "other.example", 2000, use_tls=True, password="secret"
    )

    stored = config.profile_server(other.id)

    assert stored["host"] == "other.example"
    assert stored["use_tls"] is True
    assert stored["password"] == "secret"
    assert config.active_profile_id != other.id
    assert config.profile_server(config.active_profile_id) == config.server


def test_deleting_a_profile_removes_its_files(config: FrontendConfig) -> None:
    """The directory of a deleted profile disappears, the others stay."""
    other = config.create_profile("other.example", 2000)
    directory = config.profiles_directory / other.id
    assert directory.exists()

    config.delete_profile(other.id)

    assert not directory.exists()
    assert [profile.id for profile in config.profiles] == [config.active_profile_id]


def test_a_profile_can_be_forgotten_while_keeping_its_files(
    config: FrontendConfig,
) -> None:
    """Deleting without the data leaves the directory of the profile."""
    other = config.create_profile("other.example", 2000)

    config.delete_profile(other.id, delete_data=False)

    assert (config.profiles_directory / other.id).exists()
    assert len(config.profiles) == 1


def test_the_active_profile_cannot_be_deleted(config: FrontendConfig) -> None:
    """The profile in use is protected."""
    with pytest.raises(ValueError):
        config.delete_profile(config.active_profile_id)


def test_the_first_profile_can_be_deleted_once_inactive(
    config: FrontendConfig, server_config_path: Path, data_config_path: Path
) -> None:
    """Deleting the first profile removes the files of former versions."""
    first = config.active_profile_id
    config.activate_profile(config.create_profile("other.example", 2000).id)

    config.delete_profile(first)

    assert not server_config_path.exists()
    assert not data_config_path.exists()
    assert first not in [profile.id for profile in config.profiles]


def test_the_avatar_identifiers_of_a_profile_are_listed(
    config: FrontendConfig,
) -> None:
    """The avatars of a profile can be found, active or not."""
    own = config.account_uuid("alice")
    first = config.active_profile_id
    other = config.create_profile("other.example", 2000)
    config.activate_profile(other.id)
    other_uuid = config.account_uuid("alice")

    assert own != other_uuid
    assert config.profile_account_uuids(first) == (own,)
    assert config.profile_account_uuids(other.id) == (other_uuid,)


def test_an_unsafe_profile_directory_is_refused(
    config: FrontendConfig, config_path: Path
) -> None:
    """A hand-edited index cannot point outside the profiles directory."""
    other = config.create_profile("other.example", 2000)
    settings = config.settings_path
    content = json.loads(settings.read_text("utf-8"))
    content["profiles"][other.id]["directory"] = "../elsewhere"
    content["active_profile"] = other.id
    settings.write_text(json.dumps(content), encoding="utf-8")

    with pytest.raises(ConfigurationError):
        FrontendConfig(config_path)


def test_a_new_configuration_is_pristine_until_it_is_used(
    config: FrontendConfig,
) -> None:
    """The default profile is replaced by the first server, not kept empty."""
    assert config.active_profile_is_pristine is True

    config.remember_server("nas.local", 65432)
    assert config.active_profile_is_pristine is False


@pytest.mark.parametrize(
    "use",
    [
        lambda config: config.set_group_illustration("group-1", "a.webp"),
        lambda config: config.set_account_language("alice", "fr"),
        lambda config: config.bind_profile(config.active_profile_id, FIRST_SERVER),
    ],
)
def test_a_profile_with_data_is_not_pristine(config: FrontendConfig, use) -> None:
    """Any data, or any identified server, makes a profile worth keeping."""
    use(config)

    assert config.active_profile_is_pristine is False
