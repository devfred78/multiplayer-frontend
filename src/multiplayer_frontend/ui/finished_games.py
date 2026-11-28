"""Switch showing the finished games, at the top of the window.

Every authenticated user can choose to display the finished games with this
switch. It is hidden for a `BASE` profile, and finished games are then never
displayed. The choice is stored for the current account and starts disabled.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..state import ApplicationState

logger = logging.getLogger(__name__)


class FinishedGamesArea:
    """Draws and redraws the switch showing the finished games."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the switch, initially disabled.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the switch changed the state.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__switch: ui.switch = ui.switch(
            value=False, on_change=lambda event: self._change(bool(event.value))
        )
        self.render()

    def render(self) -> None:
        """Updates the switch from the current state."""
        state = self.__state
        visible = state.finished_games_switch_visible
        self.__switch.set_visibility(visible)
        self.__switch.text = state.translate("home.show_finished_games")
        if self.__switch.value != state.show_finished_games:
            self.__switch.value = state.show_finished_games

    def _change(self, show: bool) -> None:
        """Stores a choice made by the user with the switch.

        Programmatic changes made while redrawing the window also reach this
        callback; they must not trigger another redraw.

        Args:
            show (bool): The new value of the switch.
        """
        if show == self.__state.show_finished_games:
            return
        self.__state.set_show_finished_games(show)
        self.__on_change()
