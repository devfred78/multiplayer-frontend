"""Tests of the connection area, at the top right of the window.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to a real `multiplayer.server.GameServer`.
"""

import gc

from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    eventually,
    failure,
    fill,
    notified,
    press,
    unique_name,
)
from nicegui import ElementFilter, ui
from nicegui.testing.user import User

from multiplayer_frontend.constants import AccessLevel
from multiplayer_frontend.state import ApplicationState


async def test_a_visitor_is_shown_as_not_connected(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """Without an authenticated user, the area offers to log in."""
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("connection.not_connected"))
    await ui_user.should_see(ui_state.translate("connection.login"))
    await ui_user.should_see(ui_state.translate("connection.create_account"))
    await press(ui_user, ui_state.translate("connection.login"))
    await ui_user.should_see(
        ui_state.translate(
            "home.access_level", level=ui_state.translate("access_level.open")
        )
    )


async def test_a_user_logs_in_from_the_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The two fields of the area authenticate the user."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.login"))
    await fill(ui_user, ui_state.translate("connection.username"), ADMIN_USERNAME)
    await fill(ui_user, ui_state.translate("connection.password"), ADMIN_PASSWORD)
    await press(ui_user, ui_state.translate("connection.login"))

    await notified(
        ui_user, ui_state.translate("connection.logged_in", username=ADMIN_USERNAME)
    )
    assert ui_state.access_level is AccessLevel.ADMIN
    await ui_user.should_see(ui_state.translate("connection.logout"))
    await ui_user.should_see(ui_state.translate("role.server_admin"))
    await ui_user.should_see("ADMIN")


async def test_logging_in_needs_both_credentials(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An empty field is reported without contacting the server."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.login"))
    await fill(ui_user, ui_state.translate("connection.username"), ADMIN_USERNAME)
    await press(ui_user, ui_state.translate("connection.login"))

    await notified(ui_user, ui_state.translate("account.missing_credentials"))
    assert ui_state.username is None


async def test_logging_in_needs_a_server(
    ui_user: User, ui_state: ApplicationState
) -> None:
    """Logging in while disconnected is reported to the user."""
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.login"))
    await fill(ui_user, ui_state.translate("connection.username"), ADMIN_USERNAME)
    await fill(ui_user, ui_state.translate("connection.password"), ADMIN_PASSWORD)
    await press(ui_user, ui_state.translate("connection.login"))

    await notified(ui_user, ui_state.translate("error.not_connected"))


async def test_a_wrong_password_is_reported(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Credentials refused by the server leave the user unauthenticated."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.login"))
    await fill(ui_user, ui_state.translate("connection.username"), ADMIN_USERNAME)
    await fill(ui_user, ui_state.translate("connection.password"), "wrong-password")
    await press(ui_user, ui_state.translate("connection.login"))

    await notified(ui_user, failure(ui_state, "connection.login_failed"))
    assert ui_state.username is None
    await ui_user.should_see(ui_state.translate("connection.not_connected"))


async def test_a_user_logs_out_from_the_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The log out button goes back to the basic access level."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.logout"))
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("connection.logged_out"))
    assert ui_state.username is None
    assert ui_state.access_level is AccessLevel.BASE
    await ui_user.should_see(ui_state.translate("connection.not_connected"))


async def test_the_account_creation_button_follows_the_server(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A server refusing registrations hides the account creation button."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    ui_state.save_server_settings(user_registration_enabled=False)
    ui_state.logout()
    await ui_user.open("/")

    await ui_user.should_not_see(ui_state.translate("connection.create_account"))


async def test_an_account_is_created_from_its_window(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The account creation window creates an account usable to log in."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")
    username = unique_name("player")

    await press(ui_user, ui_state.translate("connection.create_account"))
    await ui_user.should_see(ui_state.translate("account.create_title"))
    await ui_user.should_not_see(ui_state.translate("account.role"))
    ui_user.find("profile-avatar").click()
    avatar = f"preset:{ui_state.config.site_banner}:die"
    ui_user.find(avatar).click()
    await press(ui_user, ui_state.translate("common.confirm"))
    await fill(ui_user, ui_state.translate("account.username"), username)
    await press(ui_user, ui_state.translate("account.set_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(
        ui_user, ui_state.translate("account.created", username=username)
    )
    assert ui_state.config.account_language(username) == "en"
    assert ui_state.config.account_avatar(username) == avatar
    ui_state.login(username, "secret")
    assert ui_state.access_level is AccessLevel.PLAYER


async def test_the_account_window_checks_the_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Two different passwords are reported without creating the account."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")
    username = unique_name("player")

    await press(ui_user, ui_state.translate("connection.create_account"))
    await fill(ui_user, ui_state.translate("account.username"), username)
    await press(ui_user, ui_state.translate("account.set_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "other")
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("account.password_mismatch"))
    assert ui_state.config.account_language(username) is None


async def test_the_account_window_needs_a_name(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An account without a name is reported without any request."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.create_account"))
    await press(ui_user, ui_state.translate("account.set_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("account.missing_credentials"))


async def test_a_refused_account_creation_is_reported(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A name already taken is reported by the account window."""
    ui_state.connect(running_server.host, running_server.port)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.create_account"))
    await fill(ui_user, ui_state.translate("account.username"), ADMIN_USERNAME)
    await press(ui_user, ui_state.translate("account.set_password"))
    await fill(ui_user, ui_state.translate("account.password"), "secret")
    await fill(ui_user, ui_state.translate("account.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, failure(ui_state, "account.creation_failed"))


async def test_the_profile_window_changes_the_password(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A new password typed in the profile window replaces the old one."""
    username = unique_name("player")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.create_account(username, "first-password")
    ui_state.login(username, "first-password")
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.edit_profile"))
    await ui_user.should_see(ui_state.translate("profile.title"))
    await press(ui_user, ui_state.translate("profile.change_password"))
    await fill(ui_user, ui_state.translate("profile.new_password"), "second-password")
    await fill(
        ui_user, ui_state.translate("profile.password_confirmation"), "second-password"
    )
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("profile.save_changes"))

    await notified(ui_user, ui_state.translate("profile.saved"))
    ui_state.logout()
    ui_state.login(username, "second-password")
    assert ui_state.username == username


async def test_the_profile_window_survives_a_redraw(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A redraw of the connection area does not close the open window."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.edit_profile"))
    await ui_user.should_see(ui_state.translate("profile.title"))
    with ui_user:
        dialogs = [dialog for dialog in ElementFilter(kind=ui.dialog) if dialog.value]
        assert len(dialogs) == 1
        dialog = dialogs[0]
        containers = [
            element
            for element in ElementFilter(kind=ui.element)
            if "mf-hoverable" in element.classes
        ]
        assert containers
        # This is what the periodic refresh does to the area holding the
        # button which opened the window.
        containers[0].clear()
        gc.collect()
        assert not dialog.is_deleted

    await press(ui_user, ui_state.translate("profile.change_password"))
    await fill(ui_user, ui_state.translate("profile.new_password"), "secret")
    await fill(ui_user, ui_state.translate("profile.password_confirmation"), "secret")
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("profile.save_changes"))
    await notified(ui_user, ui_state.translate("profile.saved"))


async def test_the_profile_window_checks_the_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Two different passwords are reported by the profile window."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.edit_profile"))
    await press(ui_user, ui_state.translate("profile.change_password"))
    await fill(ui_user, ui_state.translate("profile.new_password"), "secret")
    await fill(ui_user, ui_state.translate("profile.password_confirmation"), "other")
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("account.password_mismatch"))


async def test_the_profile_window_selects_an_avatar(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The avatar chosen in the profile window is stored by the frontend."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("connection.edit_profile"))
    ui_user.find("profile-avatar").click()
    expected_avatar = f"preset:{ui_state.config.site_banner}:rook"
    ui_user.find(marker=expected_avatar).click()
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("profile.save_changes"))

    await notified(ui_user, ui_state.translate("profile.saved"))
    await eventually(lambda: ui_state.avatar == expected_avatar)


async def test_profile_drafts_are_discarded_on_cancel(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Confirming an avatar does not commit it or the email before Save."""
    username = unique_name("player")
    ui_state.connect(running_server.host, running_server.port)
    ui_state.create_account(username, "first-password", email="first@example.org")
    ui_state.login(username, "first-password")
    original = ui_state.avatar
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("connection.edit_profile"))
    await ui_user.should_see(username)
    with ui_user:
        field = next(
            item for item in ElementFilter(kind=ui.input, only_visible=True)
            if item.props.get("label") == ui_state.translate("profile.email")
        )
        assert field.value == "first@example.org"
        field.set_value("new@example.org")
    ui_user.find("profile-avatar").click()
    ui_user.find(f"preset:{ui_state.config.site_banner}:rook").click()
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("common.cancel"))
    assert ui_state.avatar == original
    assert ui_state.session.user is not None
    assert ui_state.session.user.email == "first@example.org"
