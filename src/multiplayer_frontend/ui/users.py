"""Main area in "User management" mode.

This mode is reserved to a server administrator. It lists the accounts
registered on the multiplayer server, with their role, and lets the
administrator create a new account. The creation window is the one offered to
a visitor, with the choice of the role of the account in addition, so an
administrator may create a player or another server administrator, even when
the server refuses the account creations of the visitors.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import AccessLevel
from ..state import ApplicationState
from ..viewmodel import role_label_key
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
                with ui.row().classes("w-full items-center justify-between no-wrap"):
                    ui.label(account.username)
                    ui.label(state.translate(role_label_key(account.role))).classes(
                        "text-sm text-gray-600"
                    )

    def _open_account_dialog(self) -> None:
        """Opens the window creating an account whose role may be chosen."""
        open_account_dialog(self.__state, self.__on_change, choose_role=True)
