"""Main area in "User management" mode.

This mode is reserved to a server administrator. It lists the accounts
registered on the multiplayer server, with their role, and lets the
administrator create a new account. The creation window is the one offered to
a visitor, with the choice of the role of the account in addition, so an
administrator may create a player or another server administrator, even when
the server refuses the account creations of the visitors.

Each account of the list may also be edited (password, role, language and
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
from ..viewmodel import CREATABLE_ROLES, role_label_key
from .components import AvatarPicker, LanguageSelect, confirm, guarded, render_avatar
from .connection import open_account_dialog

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
        with ui.column().classes("mf-panel gap-1 w-[36rem]"):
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
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            render_avatar(
                state.assets,
                state.config.account_avatar(account.username) or state.assets.default_avatar,
                size=32,
                is_admin=account.role == UserRole.SERVER_ADMIN,
            )
            ui.label(account.username).classes("grow")
            ui.label(state.translate(role_label_key(account.role))).classes(
                "text-sm text-gray-600"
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
        open_account_dialog(self.__state, self.__on_change, choose_role=True)

    def _open_edit_dialog(self, account: UserAccount) -> None:
        """Opens the window editing an account.

        Args:
            account (UserAccount): The account to edit.
        """
        state = self.__state
        is_self = account.username == state.username
        # A group administrator keeps its role unless another one is chosen.
        roles = (
            CREATABLE_ROLES
            if account.role in CREATABLE_ROLES
            else (*CREATABLE_ROLES, account.role)
        )
        # The window lives in the page layout: redrawing the account list would
        # otherwise delete its canary and close it in the middle of an edit.
        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes(
            "w-96"
        ):
            dialog.props("persistent")
            ui.label(state.translate("users.edit_title")).classes("text-lg font-medium")
            ui.input(
                label=state.translate("account.username"), value=account.username
            ).classes("w-full").props("readonly")
            ui.label(state.translate("users.rename_unsupported")).classes(
                "text-xs text-gray-500"
            )
            password = ui.input(
                label=state.translate("profile.new_password"), password=True
            ).classes("w-full")
            confirmation = ui.input(
                label=state.translate("profile.password_confirmation"), password=True
            ).classes("w-full")
            ui.label(state.translate("users.password_hint")).classes(
                "text-xs text-gray-500"
            )
            role = ui.select(
                options={
                    choice.value: state.translate(role_label_key(choice))
                    for choice in roles
                },
                value=account.role.value,
                label=state.translate("account.role"),
            ).classes("w-full")
            if is_self:
                role.disable()
                ui.label(state.translate("users.own_role")).classes(
                    "text-xs text-gray-500"
                )
            ui.label(state.translate("account.language")).classes(
                "text-sm text-gray-600"
            )
            language = LanguageSelect(
                state, state.config.account_language(account.username)
            )
            avatar = AvatarPicker(
                state,
                state.translate("account.choose_avatar"),
                value=state.config.account_avatar(account.username)
                or state.assets.default_avatar,
            )

            async def save() -> None:
                """Saves the changes made in the window."""
                if (password.value or "") != (confirmation.value or ""):
                    ui.notify(
                        state.translate("account.password_mismatch"), type="warning"
                    )
                    return
                chosen = UserRole(role.value)
                succeeded, _ = await guarded(
                    state,
                    lambda: state.update_account(
                        account.username,
                        password=password.value or None,
                        role=chosen if chosen != account.role else None,
                        language=language.value,
                        avatar=avatar.value,
                        avatar_upload=avatar.upload,
                    ),
                    failure_key="users.update_failed",
                )
                if succeeded:
                    ui.notify(
                        state.translate("users.updated", username=account.username),
                        type="positive",
                    )
                    dialog.close()
                    self.__on_change()

            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.cancel"), on_click=dialog.close
                ).props("flat")
                ui.button(state.translate("common.save"), on_click=save).props(
                    "color=primary"
                )
        dialog.open()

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
