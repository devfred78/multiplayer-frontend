"""Server information and controls for server administrators."""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..state import ApplicationState
from ..viewmodel import show_admin_areas
from .components import confirm, guarded

logger = logging.getLogger(__name__)


class ServerInfoArea:
    """Draws and redraws the server information area."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the window
                after the area triggered a change.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__container: ui.element = ui.element("div").classes("w-full shrink-0")
        self.render()

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        visible = show_admin_areas(state.is_connected, state.access_level)
        self.__container.set_visibility(visible)
        if not visible:
            return

        with self.__container, ui.expansion(
            state.translate("server_info.title"), icon="dns", value=True
        ).classes("w-full"), ui.column().classes("gap-1"):
            version = (
                state.session.server_library_version
                or state.translate("server_info.version_unknown")
            )
            ui.label(f"{state.translate('server_info.version')}: {version}")
            ui.label(
                f"{state.translate('server_info.name')}: "
                f"{state.server_display_name}"
            )
            ui.label(
                f"{state.translate('server_info.address')}: "
                f"{state.session.host}:{state.session.port}"
            )
            if state.connected_users is not None:
                ui.label(
                    f"{state.translate('server_info.connected_users')}: "
                    f"{state.connected_users}"
                )
            ui.button(
                state.translate("server_info.change_server"),
                icon="swap_horiz",
                on_click=self._change_server,
            ).props("dense outline color=primary")
            with ui.row().classes("gap-2"):
                ui.button(
                    state.translate("server_info.save"),
                    on_click=self._save,
                ).props("dense outline color=primary")
                ui.button(
                    state.translate("server_info.disconnect"),
                    on_click=self._disconnect,
                ).props("dense outline color=negative")
                ui.button(
                    state.translate("server_info.restart"),
                    on_click=self._restart,
                ).props("dense outline color=warning")
    async def _save(self) -> None:
        """Asks the server to immediately save its persistent data."""
        state = self.__state
        succeeded, _ = await guarded(state, state.save_persistence)
        if succeeded:
            ui.notify(
                state.translate("server_info.save_requested"), type="positive"
            )
        self.__on_change()

    async def _disconnect(self) -> None:
        """Disconnects the frontend from the server, after confirmation."""
        state = self.__state
        if not await confirm(state, state.translate("server_info.confirm_disconnect")):
            return
        await guarded(state, state.disconnect)
        self.__on_change()

    async def _change_server(self) -> None:
        """Leaves the server to choose another one, after confirmation.

        The frontend has a single connection shared by every open window, so
        the user is told how many others will follow.
        """
        state = self.__state
        others = state.other_pages(ui.context.client.id)
        if others:
            message = state.translate(
                "server_info.confirm_change_server_pages", count=others
            )
        else:
            message = state.translate("server_info.confirm_change_server")
        if not await confirm(state, message):
            return
        await guarded(state, state.disconnect)
        self.__on_change()

    async def _restart(self) -> None:
        """Asks the server to restart, after confirmation."""
        state = self.__state
        if not await confirm(state, state.translate("server_info.confirm_restart")):
            return
        succeeded, _ = await guarded(state, state.restart_server)
        if succeeded:
            ui.notify(
                state.translate("server_info.restart_requested"), type="warning"
            )
        self.__on_change()
