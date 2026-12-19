"""Tests of the main area in "User management" mode.

Every test drives the real NiceGUI page through a simulated browser, while
the frontend talks to a real `multiplayer.server.GameServer`.
"""

from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    eventually,
    failure,
    fill,
    notified,
    press,
    shows_button,
    unique_name,
    value_of,
)
from nicegui import ui
from nicegui.testing.user import User

from multiplayer_frontend.constants import AccessLevel, MainAreaMode, UserRole
from multiplayer_frontend.state import ApplicationState


def _open_user_management(state: ApplicationState, server: ServerHandle) -> None:
    """Connects as the administrator and selects the user management mode.

    Args:
        state (ApplicationState): The state displayed by the window.
        server (ServerHandle): The running server.
    """
    state.connect(server.host, server.port)
    state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    state.mode = MainAreaMode.USER_MANAGEMENT


async def _create_user(
    user: User, state: ApplicationState, username: str, role: UserRole | None
) -> None:
    """Fills and submits the account creation window of the area.

    Args:
        user (User): The simulated user.
        state (ApplicationState): The state displayed by the window.
        username (str): The name of the account to create.
        role (UserRole | None): The role to select, or `None` to keep the
            default one.
    """
    await press(user, state.translate("users.create"))
    await user.should_see(state.translate("account.create_title"))
    await fill(user, state.translate("account.username"), username)
    await press(user, state.translate("account.set_password"))
    await fill(user, state.translate("account.password"), "secret")
    await fill(user, state.translate("account.password_confirmation"), "secret")
    await press(user, state.translate("common.confirm"))
    if role is not None:
        await fill(user, state.translate("account.role"), role.value)
    await press(user, state.translate("common.create"))


async def test_the_menu_opens_the_user_management(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An administrator opens the mode from the menu and sees the accounts."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("menu.user_management"))

    await ui_user.should_see(ui_state.translate("users.title"))
    assert ui_state.mode is MainAreaMode.USER_MANAGEMENT
    await ui_user.should_see(ui_state.translate("users.accounts"))
    await ui_user.should_see(ADMIN_USERNAME)
    await ui_user.should_see(ui_state.translate("role.server_admin"))
    await ui_user.should_see("ADMIN")


async def test_the_user_management_is_refused_below_the_administration_level(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A basic connection reaching the mode is told it may not use it."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.mode = MainAreaMode.USER_MANAGEMENT
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("users.title"))
    await ui_user.should_see(ui_state.translate("error.permission_denied"))
    await ui_user.should_not_see(ui_state.translate("users.create"))


async def test_a_player_is_created_by_default(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Without a chosen role, the new account is a player."""
    _open_user_management(ui_state, running_server)
    await ui_user.open("/")
    username = unique_name("player")

    await _create_user(ui_user, ui_state, username, None)

    await notified(ui_user, ui_state.translate("account.created", username=username))
    await ui_user.should_see(username)
    accounts = {account.username: account.role for account in ui_state.users}
    assert accounts[username] is UserRole.PLAYER


async def test_an_administrator_account_is_created(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The chosen role is applied: the new account administers the server."""
    _open_user_management(ui_state, running_server)
    await ui_user.open("/")
    username = unique_name("admin")

    await _create_user(ui_user, ui_state, username, UserRole.SERVER_ADMIN)

    await notified(ui_user, ui_state.translate("account.created", username=username))
    await ui_user.should_see(username)
    ui_state.logout()
    ui_state.login(username, "secret")
    assert ui_state.access_level is AccessLevel.ADMIN


async def test_an_account_is_created_when_registrations_are_disabled(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Only the administrator may create accounts once registrations stop."""
    _open_user_management(ui_state, running_server)
    ui_state.save_server_settings(user_registration_enabled=False)
    await ui_user.open("/")
    username = unique_name("player")

    await _create_user(ui_user, ui_state, username, UserRole.PLAYER)

    await notified(ui_user, ui_state.translate("account.created", username=username))


async def test_a_refused_creation_is_reported_by_the_area(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A name already taken is reported by the account window."""
    _open_user_management(ui_state, running_server)
    await ui_user.open("/")

    await _create_user(ui_user, ui_state, ADMIN_USERNAME, UserRole.PLAYER)

    await notified(ui_user, failure(ui_state, "account.creation_failed"))


# ---------------------------------------------------------------------- #
# Edition and deletion
#
# The list is sorted by name, and `press` clicks the newest matching button:
# the "player-..." account of a test comes after "admin", so its buttons are
# the ones clicked.
# ---------------------------------------------------------------------- #
def _assert_email_tooltip(user: User, address: str) -> None:
    """The address belongs to the envelope tooltip only."""
    with user:
        assert all(label.text != address for label in user.find(kind=ui.label).elements)
        assert any(
            icon.props.get("name") == "mail_outline"
            and any(isinstance(child, ui.tooltip) and child.text == address for child in icon)
            for icon in user.find(kind=ui.icon).elements
        )


async def test_an_account_is_edited_from_the_list(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Password, role, language and avatar are changed from the window."""
    _open_user_management(ui_state, running_server)
    username = unique_name("player")
    ui_state.create_account(username, "first", email="initial@example.org")
    await ui_user.open("/")
    _assert_email_tooltip(ui_user, "initial@example.org")

    await press(ui_user, ui_state.translate("users.edit"))
    await ui_user.should_see(ui_state.translate("users.edit_title"))
    await ui_user.should_see(username)
    assert await value_of(ui_user, ui_state.translate("profile.email")) == "initial@example.org"
    await fill(ui_user, ui_state.translate("profile.email"), "player@example.org")
    ui_user.find("profile-avatar").click()
    avatar = f"preset:{ui_state.config.site_banner}:rook"
    ui_user.find(avatar).click()
    await press(ui_user, ui_state.translate("common.confirm"))
    await press(ui_user, ui_state.translate("profile.change_password"))
    await fill(ui_user, ui_state.translate("profile.new_password"), "second")
    await fill(ui_user, ui_state.translate("profile.password_confirmation"), "second")
    await press(ui_user, ui_state.translate("common.confirm"))
    await fill(ui_user, ui_state.translate("account.role"), UserRole.SERVER_ADMIN.value)
    await press(ui_user, ui_state.translate("profile.save_changes"))

    await notified(ui_user, ui_state.translate("users.updated", username=username))
    _assert_email_tooltip(ui_user, "player@example.org")
    await ui_user.should_not_see("initial@example.org")
    accounts = {account.username: account.role for account in ui_state.users}
    assert accounts[username] is UserRole.SERVER_ADMIN
    assert ui_state.config.account_language(username) == "en"
    assert ui_state.config.account_avatar(username) == avatar
    await press(ui_user, ui_state.translate("users.edit"))
    assert await value_of(ui_user, ui_state.translate("profile.email")) == "player@example.org"
    await press(ui_user, ui_state.translate("common.cancel"))
    ui_state.logout()
    ui_state.login(username, "second")
    assert ui_state.session.user is not None
    assert ui_state.session.user.email == "player@example.org"
    assert ui_state.access_level is AccessLevel.ADMIN


async def test_the_edit_window_checks_the_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Two different passwords are reported without updating the account."""
    _open_user_management(ui_state, running_server)
    username = unique_name("player")
    ui_state.create_account(username, "first")
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("users.edit"))
    await press(ui_user, ui_state.translate("profile.change_password"))
    await fill(ui_user, ui_state.translate("profile.new_password"), "second")
    await fill(ui_user, ui_state.translate("profile.password_confirmation"), "other")
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("account.password_mismatch"))
    ui_state.logout()
    ui_state.login(username, "first")


async def test_the_administrator_cannot_change_their_own_role(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The role of the administrator is shown but cannot be changed."""
    _open_user_management(ui_state, running_server)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("users.edit"))

    await ui_user.should_see(ui_state.translate("users.own_role"))
    with ui_user:
        role = max(ui_user.find(kind=ui.select).elements, key=lambda e: e.id)
    assert role.enabled is False


async def test_an_account_is_deleted_after_confirmation(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The deletion asks for a confirmation, then removes the account."""
    _open_user_management(ui_state, running_server)
    username = unique_name("player")
    ui_state.create_account(username, "secret", avatar="bk.png")
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("common.delete"))
    await ui_user.should_see(
        ui_state.translate("users.confirm_delete", username=username)
    )
    await press(ui_user, ui_state.translate("common.confirm"))

    await notified(ui_user, ui_state.translate("users.deleted", username=username))
    await eventually(lambda: username not in ui_state.user_names())
    assert ui_state.config.account_avatar(username) is None
    assert not shows_button(ui_user, ui_state.translate("common.delete"))


async def test_the_administrator_cannot_delete_their_own_account(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The account of the administrator offers no `Delete` button."""
    _open_user_management(ui_state, running_server)
    await ui_user.open("/")

    await ui_user.should_see(ADMIN_USERNAME)
    assert shows_button(ui_user, ui_state.translate("users.edit"))
    assert not shows_button(ui_user, ui_state.translate("common.delete"))
