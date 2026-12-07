"""Main area in "Server settings" mode.

This mode is reserved to a server administrator. It shows two clearly
separated groups of settings:

* the settings of the frontend, which are stored locally in the preferences
  file;
* the settings of the multiplayer server, read from the server and sent back
  to it, which is the only owner of its configuration.

Each group has its own save button, so a change is only applied where it
belongs. Changing the name or the password of the multiplayer server
disconnects every client, so the server group warns the administrator about
it.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import BYTES_PER_MB, AccessLevel
from ..models import ServerConfig
from ..state import ApplicationState
from .components import INFO_BADGE_MOUSE_ENTER, guarded

logger = logging.getLogger(__name__)


class SettingsArea:
    """Draws and redraws the main area in "Server settings" mode."""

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
            ui.label(state.translate("settings.title")).classes(
                "text-2xl font-semibold"
            )
            if state.access_level < AccessLevel.ADMIN:
                ui.label(state.translate("error.permission_denied")).classes(
                    "text-sm text-gray-600"
                )
                return

            self._render_frontend_settings()

            config = state.server_config
            if config is None:
                ui.label(state.translate("error.server", reason="")).classes(
                    "text-sm text-gray-600"
                )
            else:
                self._render_server_settings(config)

    @staticmethod
    def _checkbox(
        state: ApplicationState, label_key: str, hint_key: str, value: bool
    ) -> ui.checkbox:
        """Draws a short checkbox and a badge revealing its full description.

        The badge opens a small panel on hover, so each visible label can stay
        brief while the details remain available to the administrator.

        Args:
            state (ApplicationState): The state providing the translations.
            label_key (str): Translation key of the short label of the setting.
            hint_key (str): Translation key of the detailed description.
            value (bool): Initial value of the setting.

        Returns:
            ui.checkbox: The checkbox holding the value of the setting.
        """
        with ui.row().classes("items-center gap-1"):
            checkbox = ui.checkbox(state.translate(label_key), value=value)
            with ui.element("div").classes("mf-hoverable mf-info").on(
                "mouseenter", js_handler=INFO_BADGE_MOUSE_ENTER
            ):
                ui.icon("info")
                with ui.column().classes("mf-hover-panel gap-2"):
                    ui.label(state.translate(hint_key)).classes("text-sm")
        return checkbox

    def _render_server_settings(self, config: ServerConfig) -> None:
        """Draws the settings owned by the multiplayer server.

        Args:
            config (ServerConfig): The configuration read from the server.
        """
        state = self.__state
        with ui.column().classes("mf-panel gap-3 w-[36rem]"):
            ui.label(state.translate("settings.server_section")).classes(
                "text-lg font-medium text-gray-700"
            )
            ui.label(state.translate("settings.warning")).classes(
                "text-xs text-orange-700"
            )
            name = ui.input(
                label=state.translate("settings.server_name"),
                value=state.server_display_name,
            ).classes("w-full")
            password = ui.input(
                label=state.translate("settings.server_password"), password=True
            ).classes("w-full")
            ui.label(state.translate("settings.server_password_hint")).classes(
                "text-xs text-gray-500"
            )
            ui.label(
                state.translate(
                    "settings.password_set"
                    if config.server_password_set
                    else "settings.password_not_set"
                )
            ).classes("text-xs text-gray-500")

            persistence_periodicity = ui.number(
                label=state.translate("settings.persistence_periodicity"),
                value=config.persistence_periodicity,
                min=0,
                format="%d",
            ).classes("w-full")
            ui.label(state.translate("settings.persistence_periodicity_hint")).classes(
                "text-xs text-gray-500"
            )
            persistence_on_change = self._checkbox(
                state,
                "settings.persistence_on_change",
                "settings.persistence_on_change_hint",
                config.persistence_on_change,
            )

            registration = self._checkbox(
                state,
                "settings.user_registration",
                "settings.user_registration_hint",
                config.user_registration_enabled,
            )
            orphan = self._checkbox(
                state,
                "settings.orphan_games",
                "settings.orphan_games_hint",
                config.orphan_games_allowed,
            )
            base_creation = self._checkbox(
                state,
                "settings.base_game_creation",
                "settings.base_game_creation_hint",
                config.unauthenticated_game_creation_allowed,
            )
            base_player = self._checkbox(
                state,
                "settings.base_player_join",
                "settings.base_player_join_hint",
                config.unauthenticated_player_join_allowed,
            )
            base_observer = self._checkbox(
                state,
                "settings.base_observer_join",
                "settings.base_observer_join_hint",
                config.unauthenticated_observer_join_allowed,
            )
            participants_visible = self._checkbox(
                state,
                "settings.participants_visible",
                "settings.participants_visible_hint",
                config.participants_visible_to_all,
            )

            async def save() -> None:
                """Sends the modified settings to the multiplayer server."""
                changes: dict[str, Any] = {}
                typed_name = (name.value or "").strip()
                if typed_name and typed_name != state.server_display_name:
                    changes["name"] = typed_name
                if password.value:
                    changes["server_password"] = password.value
                if persistence_periodicity.value is not None:
                    try:
                        typed_periodicity = int(persistence_periodicity.value)
                    except (ValueError, TypeError):
                        pass
                    else:
                        if typed_periodicity != config.persistence_periodicity:
                            changes["persistence_periodicity"] = typed_periodicity
                for key, field, current in (
                    (
                        "user_registration_enabled",
                        registration,
                        config.user_registration_enabled,
                    ),
                    ("orphan_games_allowed", orphan, config.orphan_games_allowed),
                    (
                        "unauthenticated_game_creation_allowed",
                        base_creation,
                        config.unauthenticated_game_creation_allowed,
                    ),
                    (
                        "unauthenticated_player_join_allowed",
                        base_player,
                        config.unauthenticated_player_join_allowed,
                    ),
                    (
                        "unauthenticated_observer_join_allowed",
                        base_observer,
                        config.unauthenticated_observer_join_allowed,
                    ),
                    (
                        "participants_visible_to_all",
                        participants_visible,
                        config.participants_visible_to_all,
                    ),
                    (
                        "persistence_on_change",
                        persistence_on_change,
                        config.persistence_on_change,
                    ),
                ):
                    if bool(field.value) != current:
                        changes[key] = bool(field.value)

                if not changes:
                    ui.notify(
                        state.translate("settings.nothing_to_save"), type="warning"
                    )
                    return

                succeeded, _ = await guarded(
                    state,
                    lambda: state.save_server_settings(**changes),
                    failure_key="settings.failed",
                )
                if succeeded and state.is_connected:
                    ui.notify(state.translate("settings.saved"), type="positive")
                elif succeeded:
                    ui.notify(
                        state.translate("settings.saved_disconnected"), type="warning"
                    )
                self.__on_change()

            ui.button(
                state.translate("settings.save_server"), icon="save", on_click=save
            ).props("color=primary")

    def _render_frontend_settings(self) -> None:
        """Draws the settings stored by the frontend in its preferences file."""
        state = self.__state
        with ui.column().classes("mf-panel gap-3 w-[36rem]"):
            ui.label(state.translate("settings.frontend_section")).classes(
                "text-lg font-medium text-gray-700"
            )
            max_avatar_size = ui.number(
                label=state.translate("settings.avatar_max_size"),
                value=state.config.max_avatar_file_size / BYTES_PER_MB,
                min=1,
                format="%d",
            ).classes("w-full")
            ui.label(state.translate("settings.avatar_max_size_hint")).classes(
                "text-xs text-gray-500"
            )

            async def save() -> None:
                """Stores the modified preferences of the frontend."""
                try:
                    typed_size = int(max_avatar_size.value)
                except (TypeError, ValueError):
                    typed_size = 0
                if typed_size < 1:
                    ui.notify(
                        state.translate("settings.avatar_max_size_invalid"),
                        type="warning",
                    )
                    return
                size = typed_size * BYTES_PER_MB
                if size == state.config.max_avatar_file_size:
                    ui.notify(
                        state.translate("settings.nothing_to_save"), type="warning"
                    )
                    return

                def store() -> None:
                    state.config.max_avatar_file_size = size

                succeeded, _ = await guarded(
                    state, store, failure_key="settings.frontend_failed"
                )
                if succeeded:
                    ui.notify(state.translate("settings.frontend_saved"), type="positive")
                    self.__on_change()

            ui.button(
                state.translate("settings.save_frontend"), icon="save", on_click=save
            ).props("color=primary")
