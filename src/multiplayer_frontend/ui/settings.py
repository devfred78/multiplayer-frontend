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

from ..config import BANNER_COLORS
from ..constants import (
    BYTES_PER_MB,
    AccessLevel,
    FinishedGameDeletionAuthority,
    PendingGameDeletionAuthority,
)
from ..models import ServerConfig
from ..state import ApplicationState
from .banner import banner_style
from .components import INFO_BADGE_MOUSE_ENTER, SiteIconPicker, guarded

logger = logging.getLogger(__name__)

# Periodicity offered when the administrator enables periodic persistence.
DEFAULT_PERSISTENCE_PERIODICITY = 3600

# Classes of the two labels around the persistence mode switch: the selected
# one is highlighted, the other one is muted.
MODE_SELECTED_CLASSES = "text-sm font-semibold text-blue-700"
MODE_UNSELECTED_CLASSES = "text-sm text-gray-500"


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
    def _info_badge(state: ApplicationState, hint_key: str) -> None:
        """Draws a badge whose hover panel explains a setting in detail.

        Args:
            state (ApplicationState): The state providing the translations.
            hint_key (str): Translation key of the detailed description.
        """
        with ui.element("div").classes("mf-hoverable mf-info").on(
            "mouseenter", js_handler=INFO_BADGE_MOUSE_ENTER
        ):
            ui.icon("info")
            with ui.column().classes("mf-hover-panel gap-2"):
                ui.label(state.translate(hint_key)).classes("text-sm")

    @classmethod
    def _checkbox(
        cls, state: ApplicationState, label_key: str, hint_key: str, value: bool
    ) -> ui.checkbox:
        """Draws a short checkbox followed by its information badge.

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
            cls._info_badge(state, hint_key)
        return checkbox

    @staticmethod
    def _section_title(state: ApplicationState, label_key: str) -> None:
        """Draws the title of a group of settings.

        Args:
            state (ApplicationState): The state providing the translations.
            label_key (str): Translation key of the title.
        """
        ui.label(state.translate(label_key)).classes(
            "text-base font-medium text-gray-700"
        )

    def _deletion_controls(
        self,
        state: ApplicationState,
        *,
        section_key: str,
        deletion_key: str,
        hint_key: str,
        authority_key: str,
        authority_labels: tuple[tuple[int, str], ...],
        allowed: bool,
        authority: int,
    ) -> tuple[ui.checkbox, ui.radio]:
        """Draws an enabling checkbox and the exclusive choice it reveals.

        The same presentation is used for the deletion of finished games and
        for the deletion of pending games.

        Args:
            state (ApplicationState): The state providing the translations.
            section_key (str): Translation key of the title of the group.
            deletion_key (str): Translation key of the enabling checkbox.
            hint_key (str): Translation key of the detailed description.
            authority_key (str): Translation key of the choice label.
            authority_labels (tuple[tuple[int, str], ...]): The values and
                translation keys of the proposed authorities.
            allowed (bool): Whether deletion is initially enabled.
            authority (int): The authority initially selected.

        Returns:
            tuple[ui.checkbox, ui.radio]: The checkbox and the choice, read by
            the save button.
        """
        with ui.column().classes("w-full gap-2"):
            self._section_title(state, section_key)
            deletion_allowed = self._checkbox(state, deletion_key, hint_key, allowed)
            with ui.column().classes("w-full gap-1 pl-6") as details:
                ui.label(state.translate(authority_key)).classes(
                    "text-xs text-gray-500"
                )
                radio = ui.radio(
                    {
                        value: state.translate(label)
                        for value, label in authority_labels
                    },
                    value=authority,
                ).props("dense")

            def refresh() -> None:
                """Shows the authorized actors only when deletion is on."""
                details.set_visibility(bool(deletion_allowed.value))

            deletion_allowed.on_value_change(lambda _event: refresh())
            refresh()
        return deletion_allowed, radio

    def _render_server_settings(self, config: ServerConfig) -> None:
        """Draws the settings owned by the multiplayer server.

        They are split into six groups: identification, persistence, guest
        access, finished games, pending games and miscellaneous settings.
        Persistence and the deletion of finished or pending games are each
        presented as an enabling checkbox and an exclusive choice revealed
        when the checkbox is ticked. The persistence controls map to the
        server's `persistence_enabled` setting, its periodicity and its
        on-change flag; the deletion controls map to the matching
        `*_game_deletion_allowed` and `*_game_deletion_authority` settings.

        Args:
            config (ServerConfig): The configuration read from the server.
        """
        state = self.__state
        with ui.column().classes("mf-panel gap-3 w-full max-w-[36rem] box-border"):
            ui.label(state.translate("settings.server_section")).classes(
                "text-lg font-medium text-gray-700"
            )

            # Identification.
            with ui.column().classes("w-full gap-2"):
                self._section_title(state, "settings.identification_section")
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

            ui.separator()

            # Persistence: an enabling checkbox, then one exclusive mode.
            initial_enabled = config.persistence_enabled
            initial_immediate = config.persistence_on_change
            initial_periodicity = (
                config.persistence_periodicity or DEFAULT_PERSISTENCE_PERIODICITY
            )
            with ui.column().classes("w-full gap-2"):
                self._section_title(state, "settings.persistence_section")
                persistence_enabled = self._checkbox(
                    state,
                    "settings.persistence_enabled",
                    "settings.persistence_enabled_hint",
                    initial_enabled,
                )
                with ui.column().classes("w-full gap-2 pl-6") as persistence_details:
                    with ui.row().classes("items-center gap-2"):
                        periodic_label = ui.label(
                            state.translate("settings.persistence_periodic")
                        )
                        persistence_mode = ui.switch(
                            value=initial_immediate
                        ).classes("mf-persistence-mode")
                        immediate_label = ui.label(
                            state.translate("settings.persistence_immediate")
                        )
                        self._info_badge(state, "settings.persistence_mode_hint")
                    with ui.column().classes("w-full gap-1") as periodicity_field:
                        persistence_periodicity = ui.number(
                            label=state.translate("settings.persistence_periodicity"),
                            value=initial_periodicity,
                            min=1,
                            format="%d",
                        ).classes("w-full")
                        ui.label(
                            state.translate("settings.persistence_periodicity_hint")
                        ).classes("text-xs text-gray-500")

                def refresh_persistence() -> None:
                    """Shows the details and highlights the selected mode."""
                    immediate = bool(persistence_mode.value)
                    persistence_details.set_visibility(bool(persistence_enabled.value))
                    periodicity_field.set_visibility(
                        bool(persistence_enabled.value) and not immediate
                    )
                    periodic_label.classes(
                        replace=(
                            MODE_UNSELECTED_CLASSES
                            if immediate
                            else MODE_SELECTED_CLASSES
                        )
                    )
                    immediate_label.classes(
                        replace=(
                            MODE_SELECTED_CLASSES
                            if immediate
                            else MODE_UNSELECTED_CLASSES
                        )
                    )

                persistence_enabled.on_value_change(
                    lambda _event: refresh_persistence()
                )
                persistence_mode.on_value_change(lambda _event: refresh_persistence())
                refresh_persistence()

            ui.separator()

            # Guest access: everything a BASE-level client may do.
            with ui.column().classes("w-full gap-2"):
                self._section_title(state, "settings.guest_section")
                registration = self._checkbox(
                    state,
                    "settings.user_registration",
                    "settings.user_registration_hint",
                    config.user_registration_enabled,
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

            ui.separator()

            # Finished games: an enabling checkbox, then one exclusive choice
            # of the actors allowed to delete a finished game.
            initial_deletion_allowed = config.finished_game_deletion_allowed
            initial_authority = int(
                FinishedGameDeletionAuthority.from_value(
                    config.finished_game_deletion_authority
                )
            )
            deletion_allowed, deletion_authority = self._deletion_controls(
                state,
                section_key="settings.finished_games_section",
                deletion_key="settings.finished_game_deletion",
                hint_key="settings.finished_game_deletion_hint",
                authority_key="settings.finished_game_deletion_authority",
                authority_labels=(
                    (
                        int(FinishedGameDeletionAuthority.SERVER_ADMIN),
                        "settings.finished_game_deletion_server_admin",
                    ),
                    (
                        int(FinishedGameDeletionAuthority.GROUP_ADMIN),
                        "settings.finished_game_deletion_group_admin",
                    ),
                    (
                        int(FinishedGameDeletionAuthority.CREATOR),
                        "settings.finished_game_deletion_creator",
                    ),
                ),
                allowed=initial_deletion_allowed,
                authority=initial_authority,
            )

            ui.separator()

            # Pending games: the same controls, for games which have not
            # started yet.
            initial_pending_allowed = config.pending_game_deletion_allowed
            initial_pending_authority = int(
                PendingGameDeletionAuthority.from_value(
                    config.pending_game_deletion_authority
                )
            )
            pending_deletion_allowed, pending_deletion_authority = (
                self._deletion_controls(
                    state,
                    section_key="settings.pending_games_section",
                    deletion_key="settings.pending_game_deletion",
                    hint_key="settings.pending_game_deletion_hint",
                    authority_key="settings.pending_game_deletion_authority",
                    authority_labels=(
                        (
                            int(PendingGameDeletionAuthority.SERVER_ADMIN),
                            "settings.pending_game_deletion_server_admin",
                        ),
                        (
                            int(PendingGameDeletionAuthority.GROUP_ADMIN),
                            "settings.pending_game_deletion_group_admin",
                        ),
                        (
                            int(PendingGameDeletionAuthority.CREATOR),
                            "settings.pending_game_deletion_creator",
                        ),
                    ),
                    allowed=initial_pending_allowed,
                    authority=initial_pending_authority,
                )
            )

            ui.separator()

            # Miscellaneous remaining settings.
            with ui.column().classes("w-full gap-2"):
                self._section_title(state, "settings.misc_section")
                orphan = self._checkbox(
                    state,
                    "settings.orphan_games",
                    "settings.orphan_games_hint",
                    config.orphan_games_allowed,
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

                enabled = bool(persistence_enabled.value)
                immediate = bool(persistence_mode.value)
                typed_periodicity: int | None = None
                try:
                    typed_periodicity = int(persistence_periodicity.value)
                except (ValueError, TypeError):
                    typed_periodicity = 0
                if (
                    enabled
                    and not immediate
                    and typed_periodicity is not None
                    and typed_periodicity < 1
                ):
                    ui.notify(
                        state.translate("settings.persistence_periodicity_invalid"),
                        type="warning",
                    )
                    return

                if enabled != initial_enabled:
                    changes["persistence_enabled"] = enabled
                if enabled:
                    if immediate != initial_immediate:
                        changes["persistence_on_change"] = immediate
                    if immediate:
                        if config.persistence_periodicity != 0 and (
                            enabled != initial_enabled
                            or immediate != initial_immediate
                        ):
                            changes["persistence_periodicity"] = 0
                    elif (
                        typed_periodicity is not None
                        and typed_periodicity != config.persistence_periodicity
                    ):
                        changes["persistence_periodicity"] = typed_periodicity

                def collect_deletion(
                    checkbox: ui.checkbox,
                    radio: ui.radio,
                    initially_allowed: bool,
                    initial_value: int,
                    allowed_key: str,
                    authority_key: str,
                ) -> None:
                    """Adds the modified deletion settings to the changes."""
                    allowed = bool(checkbox.value)
                    value = int(radio.value or 0)
                    if allowed != initially_allowed:
                        changes[allowed_key] = allowed
                    if allowed and value != initial_value:
                        changes[authority_key] = value

                collect_deletion(
                    deletion_allowed,
                    deletion_authority,
                    initial_deletion_allowed,
                    initial_authority,
                    "finished_game_deletion_allowed",
                    "finished_game_deletion_authority",
                )
                collect_deletion(
                    pending_deletion_allowed,
                    pending_deletion_authority,
                    initial_pending_allowed,
                    initial_pending_authority,
                    "pending_game_deletion_allowed",
                    "pending_game_deletion_authority",
                )

                for key, field, current in (
                    (
                        "user_registration_enabled",
                        registration,
                        config.user_registration_enabled,
                    ),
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
                    ("orphan_games_allowed", orphan, config.orphan_games_allowed),
                    (
                        "participants_visible_to_all",
                        participants_visible,
                        config.participants_visible_to_all,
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
        with ui.column().classes("mf-panel gap-3 w-full max-w-[36rem] box-border"):
            ui.label(state.translate("settings.frontend_section")).classes(
                "text-lg font-medium text-gray-700"
            )
            site_name = ui.input(
                label=state.translate("settings.site_name"),
                value=state.config.site_name,
                placeholder=state.default_site_name,
            ).classes("w-full")
            ui.label(state.translate("settings.site_name_hint")).classes(
                "text-xs text-gray-500"
            )
            banner = ui.select(
                {key: state.translate(f"settings.banner_{key}") for key in BANNER_COLORS},
                label=state.translate("settings.site_banner"),
                value=state.config.site_banner,
            ).classes("w-full").mark("banner-picker")
            preview = ui.element("div").classes("w-full h-24 rounded-lg")
            preview.style(banner_style(state.config.site_banner))
            banner.on_value_change(lambda e: preview.style(banner_style(e.value)))
            icon_picker = SiteIconPicker(state, state.config.site_icon)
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
                name = (site_name.value or "").strip()
                icon = icon_picker.value
                icon_upload = icon_picker.upload
                if (
                    size == state.config.max_avatar_file_size
                    and name == state.config.site_name
                    and banner.value == state.config.site_banner
                    and icon == state.config.site_icon
                    and icon_upload is None
                ):
                    ui.notify(
                        state.translate("settings.nothing_to_save"), type="warning"
                    )
                    return

                def store() -> None:
                    if size != state.config.max_avatar_file_size:
                        state.config.max_avatar_file_size = size
                    if name != state.config.site_name:
                        state.config.site_name = name
                    if banner.value != state.config.site_banner:
                        state.config.site_banner = banner.value
                    state.set_site_icon(icon, icon_upload)

                succeeded, _ = await guarded(
                    state, store, failure_key="settings.frontend_failed"
                )
                if succeeded:
                    ui.notify(state.translate("settings.frontend_saved"), type="positive")
                    self.__on_change()

            ui.button(
                state.translate("settings.save_frontend"), icon="save", on_click=save
            ).props("color=primary")
