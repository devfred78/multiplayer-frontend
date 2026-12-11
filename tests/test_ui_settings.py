"""Tests of the main area in "Server settings" mode.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to a real `multiplayer.server.GameServer`.
"""

from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    eventually,
    fill,
    notified,
    press,
    tick,
    toggle_persistence_mode,
)
from nicegui import ElementFilter, ui
from nicegui.testing.user import User

from multiplayer_frontend.constants import BYTES_PER_MB, MainAreaMode
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui.components import INFO_BADGE_MOUSE_ENTER


def _open_settings(state: ApplicationState, server: ServerHandle) -> None:
    """Connects as the administrator and selects the settings mode.

    Args:
        state (ApplicationState): The state displayed by the window.
        server (ServerHandle): The running server.
    """
    state.connect(server.host, server.port)
    state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    state.mode = MainAreaMode.SERVER_SETTINGS


async def test_the_settings_are_refused_below_the_administration_level(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A basic connection reaching the settings mode is told it may not."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.mode = MainAreaMode.SERVER_SETTINGS
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("settings.title"))
    await ui_user.should_see(ui_state.translate("error.permission_denied"))
    await ui_user.should_not_see(ui_state.translate("settings.server_section"))
    await ui_user.should_not_see(ui_state.translate("settings.frontend_section"))
    await ui_user.should_not_see(ui_state.translate("settings.user_registration"))
    await ui_user.should_not_see(ui_state.translate("settings.persistence_enabled"))


async def test_the_settings_need_the_configuration_of_the_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A configuration that could not be read is reported."""
    _open_settings(ui_state, running_server)
    ui_state.server_config = None
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("error.server", reason="").strip())
    await ui_user.should_not_see(ui_state.translate("settings.server_section"))
    await ui_user.should_not_see(ui_state.translate("settings.user_registration"))
    await ui_user.should_see(ui_state.translate("settings.frontend_section"))
    await ui_user.should_see(ui_state.translate("settings.avatar_max_size"))


async def test_the_settings_show_the_configuration_of_the_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Every setting offered by the specifications is displayed."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    for key in (
        "settings.server_section",
        "settings.frontend_section",
        "settings.identification_section",
        "settings.persistence_section",
        "settings.guest_section",
        "settings.finished_games_section",
        "settings.finished_game_deletion",
        "settings.misc_section",
        "settings.warning",
        "settings.user_registration",
        "settings.orphan_games",
        "settings.base_game_creation",
        "settings.base_player_join",
        "settings.base_observer_join",
        "settings.password_not_set",
        "settings.persistence_enabled",
        "settings.avatar_max_size",
        "settings.site_name",
        "settings.site_name_hint",
        "settings.save_server",
        "settings.save_frontend",
    ):
        await ui_user.should_see(ui_state.translate(key))

    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    await ui_user.should_see(ui_state.translate("settings.persistence_periodic"))
    await ui_user.should_see(ui_state.translate("settings.persistence_periodicity"))


async def test_each_server_checkbox_has_a_detailed_info_badge(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Each short label is paired with a badge revealing its full description."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    hint_keys = (
        "settings.persistence_enabled_hint",
        "settings.persistence_mode_hint",
        "settings.user_registration_hint",
        "settings.base_game_creation_hint",
        "settings.base_player_join_hint",
        "settings.base_observer_join_hint",
        "settings.orphan_games_hint",
        "settings.participants_visible_hint",
        "settings.finished_game_deletion_hint",
    )
    with ui_user:
        badges = [
            element
            for element in ElementFilter(kind=ui.element)
            if "mf-info" in element.classes
        ]
        details = [element.text for element in ElementFilter(kind=ui.label)]
        listeners = [
            listener
            for badge in badges
            for listener in badge._event_listeners.values()
            if listener.type == "mouseenter"
        ]
    assert len(badges) == len(hint_keys)
    for key in hint_keys:
        assert ui_state.translate(key) in details
    assert len(listeners) == len(hint_keys)
    assert all(
        listener.js_handler == INFO_BADGE_MOUSE_ENTER for listener in listeners
    )


async def test_a_changed_setting_is_sent_to_the_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Unticking a setting and saving applies it on the server."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.user_registration"))
    await tick(ui_user, ui_state.translate("settings.base_observer_join"))
    await tick(ui_user, ui_state.translate("settings.participants_visible"))
    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    await fill(ui_user, ui_state.translate("settings.persistence_periodicity"), 60)
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    config = ui_state.session.get_server_config()
    assert config.user_registration_enabled is False
    assert config.unauthenticated_observer_join_allowed is False
    assert config.participants_visible_to_all is True
    assert config.orphan_games_allowed is True
    assert config.persistence_enabled is True
    assert config.persistence_periodicity == 60
    assert config.persistence_on_change is False


async def test_periodic_persistence_uses_one_hour_by_default(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Enabling persistence selects periodic saving with a 3600s periodicity."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    config = ui_state.session.get_server_config()
    assert config.persistence_enabled is True
    assert config.persistence_periodicity == 3600
    assert config.persistence_on_change is False


async def test_the_immediate_mode_replaces_the_periodic_one(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Choosing immediate saving clears the periodicity on the server."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    with ui_user:
        periodic = next(
            element
            for element in ElementFilter(kind=ui.label)
            if element.text == ui_state.translate("settings.persistence_periodic")
        )
        immediate = next(
            element
            for element in ElementFilter(kind=ui.label)
            if element.text == ui_state.translate("settings.persistence_immediate")
        )
    assert "font-semibold" in periodic.classes
    assert "font-semibold" not in immediate.classes

    await toggle_persistence_mode(ui_user)
    with ui_user:
        assert "font-semibold" in immediate.classes
        assert "font-semibold" not in periodic.classes

    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    config = ui_state.session.get_server_config()
    assert config.persistence_enabled is True
    assert config.persistence_on_change is True
    assert config.persistence_periodicity == 0


async def test_persistence_can_be_deactivated_from_the_settings(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The main checkbox also turns persistence off on the server."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    def persistence_checkbox_is_checked() -> bool:
        with ui_user:
            checkboxes = [
                element
                for element in ElementFilter(kind=ui.checkbox)
                if element.text == ui_state.translate("settings.persistence_enabled")
            ]
        return bool(max(checkboxes, key=lambda element: element.id).value)

    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    await press(ui_user, ui_state.translate("settings.save_server"))
    await eventually(
        lambda: ui_state.session.get_server_config().persistence_enabled
        and persistence_checkbox_is_checked()
    )

    await tick(ui_user, ui_state.translate("settings.persistence_enabled"))
    await press(ui_user, ui_state.translate("settings.save_server"))
    await eventually(lambda: not ui_state.session.get_server_config().persistence_enabled)


async def test_saving_without_any_change_is_reported(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Pressing the save button without any change sends nothing."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.nothing_to_save"))


async def test_renaming_the_server_disconnects_the_frontend(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A new server name is applied, and the server drops the frontend."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("settings.server_name"), "Renamed server")
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved_disconnected"))
    await eventually(lambda: not ui_state.is_connected)
    assert ui_state.config.server.get("name") == "Renamed server"
    await ui_user.should_see(ui_state.translate("connect.title"))


async def test_saving_the_server_does_not_store_the_frontend_setting(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The server button ignores a pending change to a frontend preference."""
    _open_settings(ui_state, running_server)
    original_size = ui_state.config.max_avatar_file_size
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("settings.avatar_max_size"), 3)
    await tick(ui_user, ui_state.translate("settings.user_registration"))
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    assert ui_state.config.max_avatar_file_size == original_size
    assert ui_state.session.get_server_config().user_registration_enabled is False


async def test_saving_the_frontend_does_not_send_the_server_settings(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The frontend button ignores a pending change to a server setting."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.user_registration"))
    await press(ui_user, ui_state.translate("settings.save_frontend"))

    await notified(ui_user, ui_state.translate("settings.nothing_to_save"))
    assert ui_state.session.get_server_config().user_registration_enabled is True


async def test_the_frontend_setting_is_stored_by_its_own_button(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The frontend button stores the maximum avatar size locally."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await fill(ui_user, ui_state.translate("settings.avatar_max_size"), 3)
    await press(ui_user, ui_state.translate("settings.save_frontend"))

    await notified(ui_user, ui_state.translate("settings.frontend_saved"))
    assert ui_state.config.max_avatar_file_size == 3 * BYTES_PER_MB
    assert ui_state.session.get_server_config().user_registration_enabled is True


async def test_the_site_name_is_stored_and_shown_in_the_browser(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A configured site name replaces the automatic browser title."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    assert ui_user.client is not None
    assert ui_user.client.title == "Test server"

    await fill(ui_user, ui_state.translate("settings.site_name"), " My site ")
    await press(ui_user, ui_state.translate("settings.save_frontend"))

    await notified(ui_user, ui_state.translate("settings.frontend_saved"))
    assert ui_state.config.site_name == "My site"
    assert ui_user.client.title == "My site"

    await fill(ui_user, ui_state.translate("settings.site_name"), "")
    await press(ui_user, ui_state.translate("settings.save_frontend"))

    await eventually(lambda: ui_state.config.site_name == "")
    assert ui_user.client.title == "Test server"


async def test_the_deletion_authority_is_revealed_by_the_checkbox(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The radio choice appears only when deletion of finished games is on."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await ui_user.should_not_see(
        ui_state.translate("settings.finished_game_deletion_authority")
    )
    for key in (
        "settings.finished_game_deletion_server_admin",
        "settings.finished_game_deletion_group_admin",
        "settings.finished_game_deletion_creator",
    ):
        await ui_user.should_not_see(ui_state.translate(key))

    await tick(ui_user, ui_state.translate("settings.finished_game_deletion"))

    await ui_user.should_see(
        ui_state.translate("settings.finished_game_deletion_authority")
    )
    for key in (
        "settings.finished_game_deletion_server_admin",
        "settings.finished_game_deletion_group_admin",
        "settings.finished_game_deletion_creator",
    ):
        await ui_user.should_see(ui_state.translate(key))


async def test_the_deletion_settings_are_sent_to_the_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The checkbox and the selected authority are both applied."""
    _open_settings(ui_state, running_server)
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.finished_game_deletion"))
    with ui_user:
        radio = next(element for element in ElementFilter(kind=ui.radio))
        radio.value = 2
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    config = ui_state.session.get_server_config()
    assert config.finished_game_deletion_allowed is True
    assert config.finished_game_deletion_authority == 2


async def test_deletion_can_be_disabled_from_the_settings(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Clearing the checkbox forbids deletion again on the server."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.session.set_server_config(
        finished_game_deletion_allowed=True,
        finished_game_deletion_authority=2,
    )
    ui_state.refresh()
    ui_state.mode = MainAreaMode.SERVER_SETTINGS
    await ui_user.open("/")

    await tick(ui_user, ui_state.translate("settings.finished_game_deletion"))
    await press(ui_user, ui_state.translate("settings.save_server"))

    await notified(ui_user, ui_state.translate("settings.saved"))
    config = ui_state.session.get_server_config()
    assert config.finished_game_deletion_allowed is False
