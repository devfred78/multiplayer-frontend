"""Menu area, on the left side of the window.

The area is a drawer section offering the modes of the main area. The
choices depend on the role of the connected user: the "User management",
"Player creation template", "Game creation template" and "Server settings"
modes are reserved to a server administrator, the two template modes to a
server offering the matching templates.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import MainAreaMode
from ..state import ApplicationState
from ..viewmodel import menu_entries, show_admin_areas

logger = logging.getLogger(__name__)

# Icon displayed next to each mode of the main area.
MODE_ICONS: dict[MainAreaMode, str] = {
    MainAreaMode.HOME: "home",
    MainAreaMode.USER_MANAGEMENT: "manage_accounts",
    MainAreaMode.PLAYER_TEMPLATES: "assignment_ind",
    MainAreaMode.GAME_TEMPLATES: "dashboard_customize",
    MainAreaMode.SERVER_SETTINGS: "settings",
}

# Translation key of the name of each mode of the main area.
MODE_LABELS: dict[MainAreaMode, str] = {
    MainAreaMode.HOME: "menu.home",
    MainAreaMode.USER_MANAGEMENT: "menu.user_management",
    MainAreaMode.PLAYER_TEMPLATES: "menu.player_templates",
    MainAreaMode.GAME_TEMPLATES: "menu.game_templates",
    MainAreaMode.SERVER_SETTINGS: "menu.server_settings",
}


class MenuArea:
    """Draws and redraws the menu area."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the window
                after the selected mode changed.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__container: ui.element = ui.column().classes(
            "w-full shrink-0 gap-1"
        )
        self.render()

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        visible = show_admin_areas(state.is_connected, state.access_level)
        self.__container.set_visibility(visible)
        if not visible:
            return
        with self.__container:
            ui.label(state.translate("menu.title")).classes(
                "text-lg font-medium text-gray-700"
            )
            for mode in menu_entries(
                state.access_level,
                player_templates=state.supports_player_factory,
                game_templates=state.supports_game_factory,
            ):
                button = ui.button(
                    state.translate(MODE_LABELS[mode]),
                    icon=MODE_ICONS[mode],
                    on_click=lambda _=None, chosen=mode: self._select(chosen),
                ).classes("w-full")
                button.props("align=left")
                if mode is not state.mode:
                    button.props("flat")

    def _select(self, mode: MainAreaMode) -> None:
        """Selects the mode of the main area.

        Args:
            mode (MainAreaMode): The selected mode.
        """
        self.__state.mode = mode
        self.__on_change()
