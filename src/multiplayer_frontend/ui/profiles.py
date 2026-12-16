"""List of the known servers, shown with the connection form.

The frontend keeps a profile for every multiplayer server it was connected
to: the address and the password of the server, the accounts, the groups and
the games. The list lets the user go back to one of these servers without
typing its address again, rename it, or forget it with everything stored for
it.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..config import Profile
from ..state import ApplicationState
from .components import confirm, guarded

logger = logging.getLogger(__name__)


def listed_profiles(state: ApplicationState) -> tuple[Profile, ...]:
    """Returns the profiles worth showing to the user.

    A new installation starts with an empty profile holding the default
    address: it only becomes useful once it is used, so it is not listed.

    Args:
        state (ApplicationState): The state holding the configuration.

    Returns:
        tuple[Profile, ...]: The profiles to list, in the order of creation.
    """
    config = state.config
    return tuple(
        profile
        for profile in config.profiles
        if not (
            profile.id == config.active_profile_id and config.active_profile_is_pristine
        )
    )


class ProfileList:
    """Draws the known servers and handles their actions."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Draws the list in the current container.

        Args:
            state (ApplicationState): The state holding the profiles.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after an action changed something.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.render()

    def render(self) -> None:
        """Draws the list, or nothing when no server is known yet."""
        state = self.__state
        profiles = listed_profiles(state)
        if not profiles:
            return
        active = state.config.active_profile_id
        with ui.column().classes("mf-panel gap-1 w-96"):
            ui.label(state.translate("profiles.title")).classes("text-lg font-medium")
            for profile in profiles:
                with ui.row().classes("w-full items-center no-wrap gap-1"):
                    with ui.column().classes("grow gap-0 min-w-0"):
                        ui.label(profile.display_name).classes("truncate font-medium")
                        ui.label(f"{profile.host}:{profile.port}").classes(
                            "text-xs text-gray-500 truncate"
                        )
                    if state.is_connected and profile.id == active:
                        ui.badge(state.translate("profiles.current")).props("outline")
                    ui.button(
                        icon="login",
                        on_click=lambda _=None, chosen=profile: self._use(chosen),
                    ).props("flat dense round color=primary").mark(
                        f"profile_use_{profile.id}"
                    ).tooltip(state.translate("profiles.use"))
                    ui.button(
                        icon="edit",
                        on_click=lambda _=None, chosen=profile: self._rename(chosen),
                    ).props("flat dense round").mark(
                        f"profile_rename_{profile.id}"
                    ).tooltip(state.translate("profiles.rename"))
                    if profile.id != active:
                        ui.button(
                            icon="delete",
                            on_click=lambda _=None, chosen=profile: self._delete(
                                chosen
                            ),
                        ).props("flat dense round color=negative").mark(
                            f"profile_delete_{profile.id}"
                        ).tooltip(state.translate("profiles.delete"))

    async def _use(self, profile: Profile) -> None:
        """Connects the frontend to the server of a profile.

        Args:
            profile (Profile): The chosen profile.
        """
        state = self.__state
        succeeded, _ = await guarded(
            state,
            lambda: state.switch_profile(profile.id),
            failure_key="connect.failed",
        )
        if succeeded:
            ui.notify(state.translate("connect.connected"), type="positive")
        self.__on_change()

    async def _rename(self, profile: Profile) -> None:
        """Asks for a new name for a profile, then applies it.

        Args:
            profile (Profile): The profile to rename.
        """
        state = self.__state
        with ui.dialog() as dialog, ui.card().classes("w-96"):
            field = ui.input(
                label=state.translate("profiles.rename_title"),
                value=profile.display_name,
            ).classes("w-full")
            field.props("autofocus")
            field.on("keydown.enter", lambda: dialog.submit(field.value or ""))
            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.cancel"),
                    on_click=lambda: dialog.submit(None),
                ).props("flat")
                ui.button(
                    state.translate("common.save"),
                    on_click=lambda: dialog.submit(field.value or ""),
                ).props("color=primary")
        label = await dialog
        dialog.delete()
        if label is None:
            return
        # A name equal to the one of the server is not a choice of the user.
        if label.strip() == (profile.name or f"{profile.host}:{profile.port}"):
            label = ""
        await guarded(state, lambda: state.rename_profile(profile.id, label))
        self.__on_change()

    async def _delete(self, profile: Profile) -> None:
        """Forgets a profile and its data, after confirmation.

        Args:
            profile (Profile): The profile to forget.
        """
        state = self.__state
        message = state.translate("profiles.confirm_delete", name=profile.display_name)
        if not await confirm(state, message):
            return
        succeeded, _ = await guarded(state, lambda: state.delete_profile(profile.id))
        if succeeded:
            ui.notify(state.translate("profiles.deleted"), type="positive")
        self.__on_change()
