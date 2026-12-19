"""Authentication bar and account dialogs.

The account creation and profile windows are also built here, because both
edit the same information: the credentials handled by the multiplayer server
and the interface customisations stored by the frontend. The account creation
window is also opened by the "User management" mode of the main area.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import UserRole
from ..state import ApplicationState
from ..viewmodel import (
    CREATABLE_ROLES,
    access_level_label_key,
    can_create_account,
    role_label_key,
)
from .components import AvatarPicker, LanguageSelect, confirm, guarded, render_avatar

logger = logging.getLogger(__name__)


class ConnectionArea:
    """Draws and redraws the connection area."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the window
                after the area triggered a change.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__container = ui.row().classes(
            "w-full items-center gap-3 px-4 py-2 text-gray-900"
        )
        self.render()

    def render(self) -> None:
        """Show the current identity and available actions."""
        state = self.__state
        self.__container.clear()
        connected = state.username is not None
        self.__container.style(
            "background-color: #dcfce7" if connected else "background-color: #fee2e2"
        )
        with self.__container:
            if not connected:
                ui.icon("person_off")
                ui.label(state.translate("connection.not_connected"))
                ui.button(
                    state.translate("connection.login"),
                    on_click=self._open_login_dialog,
                ).props("dense")
                if can_create_account(state.server_config):
                    ui.button(
                        state.translate("connection.create_account"),
                        on_click=self._open_account_dialog,
                    ).props("outline dense")
                return
            render_avatar(
                state.assets,
                state.avatar,
                size=32,
                is_admin=state.role == UserRole.SERVER_ADMIN,
            )
            name = ui.label(state.username or "").classes("font-medium")
            if state.role is not None:
                name.tooltip(state.translate(role_label_key(state.role)))
            language = state.translator.language
            flag = state.translator.language_flag(language)
            if flag:
                ui.image(flag).classes("mf-flag").tooltip(
                    state.translator.language_name(language)
                )
            ui.button(
                state.translate("connection.edit_profile"),
                on_click=self._open_profile_dialog,
            ).props("outline dense")
            ui.button(
                state.translate("connection.logout"), on_click=self._logout
            ).props("dense color=negative")

    def _open_login_dialog(self) -> None:
        """Prompt for credentials."""
        state = self.__state
        with ui.dialog() as dialog, ui.card():
            ui.label(state.translate("connection.login")).classes("text-lg")
            username = ui.input(label=state.translate("connection.username")).props(
                "autofocus"
            )
            password = ui.input(
                label=state.translate("connection.password"), password=True
            )
            ui.label(
                state.translate(
                    "home.access_level",
                    level=state.translate(access_level_label_key(state.access_level)),
                )
            ).classes("text-xs text-gray-500")

            async def submit() -> None:
                if await self._login(
                    (username.value or "").strip(), password.value or ""
                ):
                    dialog.close()
                    self.__on_change()

            password.on("keydown.enter", submit)
            with ui.row():
                ui.button(
                    state.translate("common.cancel"), on_click=dialog.close
                ).props("flat")
                ui.button(state.translate("connection.login"), on_click=submit)
        dialog.open()

    async def _login(self, username: str, password: str) -> bool:
        """Authenticate the supplied credentials."""
        state = self.__state
        if not username or not password:
            ui.notify(state.translate("account.missing_credentials"), type="warning")
            return False
        if not state.is_connected:
            ui.notify(state.translate("error.not_connected"), type="negative")
            return False
        succeeded, _ = await guarded(
            state,
            lambda: state.login(username, password),
            failure_key="connection.login_failed",
        )
        if succeeded:
            ui.notify(
                state.translate("connection.logged_in", username=username),
                type="positive",
            )
        return succeeded

    async def _logout(self) -> None:
        """Ends the authenticated session."""
        state = self.__state
        if not await confirm(state, state.translate("connection.confirm_logout")):
            return
        succeeded, _ = await guarded(state, state.logout)
        if succeeded:
            ui.notify(state.translate("connection.logged_out"))
        self.__on_change()

    # ------------------------------------------------------------------ #
    # Account creation
    # ------------------------------------------------------------------ #
    def _open_account_dialog(self) -> None:
        """Opens the window used to create a user account."""
        open_account_dialog(self.__state, self.__on_change)

    # ------------------------------------------------------------------ #
    # Profile edition
    # ------------------------------------------------------------------ #
    def _open_profile_dialog(self) -> None:
        """Opens the window used to edit the profile of the user."""
        state = self.__state
        # The dialog belongs to the page layout, not to the redrawn connection
        # area: a periodic redraw would otherwise delete its canary and close
        # the window while the user is editing it.
        # The dialog belongs to the page layout, not to the redrawn connection
        # area: a periodic redraw would otherwise delete its canary and close
        # the window while the user is editing it.
        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes("w-96"):
            dialog.props("persistent")
            ui.label(state.translate("profile.title")).classes("text-lg font-medium")
            password = ui.input(
                label=state.translate("profile.new_password"), password=True
            ).classes("w-full")
            confirmation = ui.input(
                label=state.translate("profile.password_confirmation"), password=True
            ).classes("w-full")
            email = ui.input(
                label=(
                    f"{state.translate('profile.email')} "
                    f"({state.translate('common.optional')})"
                )
            ).classes("w-full")
            ui.label(state.translate("account.language")).classes(
                "text-sm text-gray-600"
            )
            language = LanguageSelect(state)
            avatar = AvatarPicker(
                state,
                state.translate("account.choose_avatar"),
                value=state.avatar,
            )

            async def save() -> None:
                """Saves the changes made in the window."""
                if (password.value or "") != (confirmation.value or ""):
                    ui.notify(
                        state.translate("account.password_mismatch"), type="warning"
                    )
                    return
                succeeded, _ = await guarded(
                    state,
                    lambda: state.update_profile(
                        password=password.value or None,
                        email=(email.value or "").strip() or None,
                        language=language.value,
                        avatar=avatar.value,
                        avatar_upload=avatar.upload,
                    ),
                    failure_key="profile.update_failed",
                )
                if succeeded:
                    ui.notify(state.translate("profile.saved"), type="positive")
                    dialog.close()
                    self.__on_change()

            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.cancel"), on_click=dialog.close
                ).props("flat")
                ui.button(state.translate("profile.save_changes"), on_click=save).props(
                    "color=primary"
                )
        dialog.open()


def open_account_dialog(
    state: ApplicationState,
    on_created: Callable[[], Any],
    *,
    choose_role: bool = False,
) -> None:
    """Opens the window used to create a user account.

    The window is used both by a visitor creating their own account and by a
    server administrator creating an account for someone else; only the
    latter may choose the role of the account.

    Args:
        state (ApplicationState): The state of the application.
        on_created (Callable[[], Any]): The callable redrawing the window
            once the account is created.
        choose_role (bool): Whether the window offers the choice of the role
            of the account. Defaults to `False`.
    """
    # Keep the window out of the redrawn areas, so a notification or the
    # periodic refresh cannot close it and discard the values being entered.
    with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes("w-96"):
        dialog.props("persistent")
        ui.label(state.translate("account.create_title")).classes("text-lg font-medium")
        username = ui.input(label=state.translate("account.username")).classes("w-full")
        password = ui.input(
            label=state.translate("account.password"), password=True
        ).classes("w-full")
        confirmation = ui.input(
            label=state.translate("account.password_confirmation"), password=True
        ).classes("w-full")
        email = ui.input(
            label=(
                f"{state.translate('account.email')} "
                f"({state.translate('common.optional')})"
            )
        ).classes("w-full")
        role = (
            ui.select(
                options={
                    choice.value: state.translate(role_label_key(choice))
                    for choice in CREATABLE_ROLES
                },
                value=UserRole.PLAYER.value,
                label=state.translate("account.role"),
            ).classes("w-full")
            if choose_role
            else None
        )
        ui.label(state.translate("account.language")).classes("text-sm text-gray-600")
        language = LanguageSelect(state)
        avatar = AvatarPicker(
            state,
            state.translate("account.choose_avatar"),
            value=state.assets.default_avatar if choose_role else state.avatar,
        )

        async def create() -> None:
            """Creates the account with the values of the window."""
            if (password.value or "") != (confirmation.value or ""):
                ui.notify(state.translate("account.password_mismatch"), type="warning")
                return
            name = (username.value or "").strip()
            if not name or not password.value:
                ui.notify(
                    state.translate("account.missing_credentials"), type="warning"
                )
                return
            succeeded, created = await guarded(
                state,
                lambda: state.create_account(
                    name,
                    password.value or "",
                    email=(email.value or "").strip() or None,
                    language=language.value,
                    avatar=avatar.value,
                    avatar_upload=avatar.upload,
                    role=UserRole(role.value) if role is not None else None,
                ),
                failure_key="account.creation_failed",
            )
            if succeeded:
                ui.notify(
                    state.translate("account.created", username=created),
                    type="positive",
                )
                dialog.close()
                on_created()

        with ui.row().classes("justify-end w-full"):
            ui.button(state.translate("common.cancel"), on_click=dialog.close).props(
                "flat"
            )
            ui.button(state.translate("common.create"), on_click=create).props(
                "color=primary"
            )
    dialog.open()
