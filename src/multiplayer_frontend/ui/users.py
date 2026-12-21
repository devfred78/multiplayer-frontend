"""Main area in "User management" mode.

This mode is reserved to a server administrator. It lists the accounts
registered on the multiplayer server, with their role, and lets the
administrator create a new account. The creation window is the one offered to
a visitor, with the choice of the role of the account in addition, so an
administrator may create a player or another server administrator, even when
the server refuses the account creations of the visitors.

Each account of the list may also be edited (password, email, role, language and
avatar) or deleted. The protocol offers no way to rename an account, so its
name is only displayed. The administrator may neither change their own role
nor delete their own account, which could leave the server without any
administrator.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import AccessLevel, UserRole
from ..models import UserAccount
from ..state import ApplicationState
from ..viewmodel import role_label_key
from .components import confirm, guarded, render_avatar
from .connection import open_profile_dialog

logger = logging.getLogger(__name__)


class UsersArea:
    """Draws and redraws the main area in "User management" mode."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the area triggered a change.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__container: ui.element = ui.column().classes("w-full gap-4")
        self.render()

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        with self.__container:
            ui.label(state.translate("users.title")).classes("text-2xl font-semibold")
            if state.access_level < AccessLevel.ADMIN:
                ui.label(state.translate("error.permission_denied")).classes(
                    "text-sm text-gray-600"
                )
                return

            ui.button(
                state.translate("users.create"),
                icon="person_add",
                on_click=self._open_account_dialog,
            ).props("color=primary")
            self._render_accounts()

    def _render_accounts(self) -> None:
        """Draws the accounts registered on the server, with their role."""
        state = self.__state
        with ui.column().classes("mf-panel gap-1 w-full max-w-[36rem] box-border"):
            ui.label(state.translate("users.accounts")).classes(
                "text-lg font-medium text-gray-700"
            )
            if not state.users:
                ui.label(state.translate("users.no_account")).classes(
                    "text-sm text-gray-600"
                )
                return
            for account in sorted(state.users, key=lambda item: item.username.lower()):
                self._render_account(account)

    def _render_account(self, account: UserAccount) -> None:
        """Draws one account of the list, with its buttons.

        Args:
            account (UserAccount): The account to draw.
        """
        state = self.__state
        is_self = account.username == state.username
        with ui.row().classes("w-full min-w-0 items-center gap-2 no-wrap mf-shrinkable-actions"):
            render_avatar(
                state.assets,
                state.config.account_avatar(account.username) or state.assets.default_avatar,
                size=32,
                is_admin=account.role == UserRole.SERVER_ADMIN,
            )
            with (
                ui.row().classes("flex-1 min-w-0 items-center no-wrap gap-1"),
                ui.row().classes("mf-name-hide items-center no-wrap gap-1"),
            ):
                ui.label(account.username).classes("whitespace-nowrap")
                if account.email:
                    with ui.icon("mail_outline", size="18px").classes(
                        "shrink-0 text-gray-600 cursor-help"
                    ):
                        ui.tooltip(account.email)
            ui.label(state.translate(role_label_key(account.role))).classes(
                "text-sm text-gray-600 min-w-0 truncate"
            )
            ui.button(
                state.translate("users.edit"),
                icon="edit",
                on_click=lambda _=None, chosen=account: self._open_edit_dialog(chosen),
            ).props("flat dense")
            if not is_self:
                ui.button(
                    state.translate("common.delete"),
                    icon="delete",
                    on_click=lambda _=None, chosen=account: self._delete(chosen),
                ).props("flat dense color=negative")

    def _open_account_dialog(self) -> None:
        """Opens the window creating an account whose role may be chosen."""
        open_profile_dialog(self.__state, self.__on_change, create_as="admin")

    def _open_edit_dialog(self, account: UserAccount) -> None:
        """Opens the window editing an account.

        Args:
            account (UserAccount): The account to edit.
        """
        open_profile_dialog(self.__state, self.__on_change, account=account)

    async def _delete(self, account: UserAccount) -> None:
        """Deletes an account, after confirmation.

        Args:
            account (UserAccount): The account to delete.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("users.confirm_delete", username=account.username)
        ):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.delete_account(account.username),
            failure_key="users.delete_failed",
        )
        if succeeded:
            ui.notify(
                state.translate("users.deleted", username=account.username),
                type="positive",
            )
        self.__on_change()
