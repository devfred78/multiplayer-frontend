"""Assembly of the areas of the window.

`PageView` draws the window once per browser session and redraws the areas
made obsolete by a user action or by a notification sent by the multiplayer
server.

The notifications arrive on the receiving thread of the protocol client, so
they are only queued there: a timer owned by this class reads that queue and
refreshes the interface when a group, a game or the server itself changed.
"""

import json
import logging
from typing import Any

from nicegui import ui

from ..constants import NOTIFICATION_PERIOD, REFRESH_PERIOD, MainAreaMode, TemplateKind
from ..state import ApplicationState
from ..viewmodel import show_admin_areas
from .banner import banner_style
from .components import STYLE_SHEET, guarded, operation_in_progress
from .connection import ConnectionArea
from .home import HomeArea
from .menu import MenuArea
from .server_info import ServerInfoArea
from .settings import SettingsArea
from .templates import TemplatesArea
from .users import UsersArea

logger = logging.getLogger(__name__)

# Key under which a page about to reload itself tells the next one why, in the
# session storage of the browser tab.
PROFILE_CHANGED_FLAG = "mf_profile_changed"

# URL serving the favicon chosen when the frontend starts. NiceGUI registers
# that route from the `favicon` option of `ui.run`.
DEFAULT_FAVICON_URL = "/favicon.ico"


def _set_site_icon(url: str | None) -> None:
    """Updates the icon of the browser tab for the current client.

    NiceGUI sets the favicon when the page is built, but offers no runtime
    equivalent of `ui.page_title`. The link emitted in the page head is
    therefore updated in place, so changing the icon does not add a new link
    at every redraw.

    Args:
        url (str | None): The URL of the icon, or `None` for the default one.
    """
    href = json.dumps(url or DEFAULT_FAVICON_URL)
    ui.context.client.run_javascript(
        "(() => { let link = document.querySelector(\"link[rel~='icon']\");"
        " if (!link) { link = document.createElement('link');"
        " link.rel = 'icon'; document.head.appendChild(link); }"
        f" link.href = {href}; }})()"
    )


class PageView:
    """Draws the whole window for one browser session.

    Attributes:
        state (ApplicationState): The state displayed by the window.
    """

    def __init__(self, state: ApplicationState):
        """Draws the window.

        Args:
            state (ApplicationState): The state to display.
        """
        self.state: ApplicationState = state
        self.__client_id: str = ui.context.client.id
        ui.add_head_html(STYLE_SHEET)
        ui.page_title(state.site_name)
        _set_site_icon(state.site_icon_url)

        ui.add_css(".nicegui-content { padding: 0; gap: 0; }")
        with ui.element("header").classes("w-full").style(
            "display: grid; grid-template-rows: 1fr 3fr; grid-template-columns: minmax(0, 1fr)"
        ):
            self.__connection = ConnectionArea(state, self.render)
            self.__banner = ui.element("div").props("aria-hidden=true").mark("site-banner")
            self.__banner.style(banner_style(state.config.site_banner))
        self.__backdrop = (
            ui.element("div")
            .classes("fixed inset-0 z-[999]")
            .mark("admin-backdrop")
            .on("click", self._close_drawer)
        )
        # Listen on document even when focus is outside the drawer. Quasar
        # handles Escape first for dialogs and menus above the panel.
        ui.add_body_html("""
            <script>
            document.addEventListener('keydown', event => {
                if (event.key !== 'Escape' || event.repeat || event.defaultPrevented ||
                    document.querySelector('.q-dialog, .q-menu')) return;
                const drawer = document.querySelector('.mf-admin-drawer.mf-open');
                if (drawer) drawer.dispatchEvent(new Event('dismiss'));
            });
            </script>
        """)
        self.__drawer = ui.element("aside").classes("mf-admin-drawer")
        self.__drawer.on("dismiss", self._close_drawer).mark("admin-drawer")
        self.__drawer_open = False
        with self.__drawer:
            self.__tab = (
                ui.button(icon="settings", on_click=self._toggle_drawer)
                .props("unelevated")
                .classes("mf-admin-tab")
                .mark("admin-tab")
            )
            with ui.column().classes("mf-admin-content") as self.__drawer_content:
                self.__server_info = ServerInfoArea(state, self.render)
                ui.separator()
                self.__menu = MenuArea(state, self._select_mode)
        self._update_drawer()
        with ui.column().classes("w-full p-4 gap-4"):
            self.__main: ui.element = ui.column().classes("w-full gap-4")

        self.__home: HomeArea | None = None
        self.__users: UsersArea | None = None
        self.__settings: SettingsArea | None = None
        self.__templates: TemplatesArea | None = None
        self.__group_game_filters: dict[str, set[str]] = {}
        self.__signature: tuple[Any, ...] = state.signature()
        self.__profile_revision: int = state.profile_revision
        self.render_main()

        # The frontend has a single connection, shared by every page: the
        # state needs to know how many pages a change of server concerns.
        state.page_opened(self.__client_id)
        ui.context.client.on_disconnect(lambda: state.page_closed(self.__client_id))
        ui.timer(NOTIFICATION_PERIOD, self._read_notifications)
        ui.timer(REFRESH_PERIOD, self._periodic_refresh)
        ui.timer(NOTIFICATION_PERIOD, self._announce_profile_change, once=True)

    # ------------------------------------------------------------------ #
    # Drawing
    # ------------------------------------------------------------------ #
    def _toggle_drawer(self) -> None:
        """Toggle the side panel without rebuilding the main view."""
        self.__drawer_open = not self.__drawer_open
        self._update_drawer()

    def _close_drawer(self) -> None:
        """Dismiss the panel without changing the selected page."""
        if self.__drawer_open:
            self.__drawer_open = False
            self._update_drawer()

    def _select_mode(self) -> None:
        """Reveal the selected page after navigation."""
        self.__drawer_open = False
        self.render()

    def _update_drawer(self) -> None:
        """Keep the tab and panel in sync with the current permissions."""
        visible = show_admin_areas(self.state.is_connected, self.state.access_level)
        self.__drawer.set_visibility(visible)
        if not visible:
            self.__drawer_open = False
        label = (
            self.state.translate("menu.title")
            + " / "
            + self.state.translate("server_info.title")
        )
        self.__tab.props(
            f'aria-label="{label}" title="{label}" aria-expanded={str(self.__drawer_open).lower()}'
        )
        self.__backdrop.set_visibility(self.__drawer_open)
        if self.__drawer_open:
            self.__drawer.classes(add="mf-open")
            self.__drawer_content.props(remove="inert")
        else:
            self.__drawer.classes(remove="mf-open")
            self.__drawer_content.props("inert")

    def render(self) -> None:
        """Redraws every area of the window and its browser title and icon."""
        ui.page_title(self.state.site_name)
        _set_site_icon(self.state.site_icon_url)
        self._update_drawer()
        self.__server_info.render()
        self.__connection.render()
        self.__banner.style(banner_style(self.state.config.site_banner))
        self.__menu.render()
        self.render_main()
        self.__signature = self.state.signature()
        self.__profile_revision = self.state.profile_revision

    def render_main(self) -> None:
        """Redraws the main area, according to the selected mode."""
        self.__main.clear()
        with self.__main:
            self.__home = None
            self.__users = None
            self.__settings = None
            self.__templates = None
            if self.state.mode is MainAreaMode.SERVER_SETTINGS:
                self.__settings = SettingsArea(self.state, self.render)
            elif self.state.mode is MainAreaMode.USER_MANAGEMENT:
                self.__users = UsersArea(self.state, self.render)
            elif self.state.mode is MainAreaMode.PLAYER_TEMPLATES:
                self.__templates = TemplatesArea(self.state, self.render)
            elif self.state.mode is MainAreaMode.GAME_TEMPLATES:
                self.__templates = TemplatesArea(
                    self.state, self.render, kind=TemplateKind.GAME
                )
            else:
                self.__home = HomeArea(
                    self.state, self.render, self.__group_game_filters
                )

    # ------------------------------------------------------------------ #
    # Automatic updates
    # ------------------------------------------------------------------ #
    async def _read_notifications(self) -> None:
        """Applies the notifications sent by the multiplayer server."""
        state = self.state
        if self._busy():
            return
        if self._reload_if_profile_changed():
            return
        messages: list[dict[str, Any]] = state.pending_notifications()
        if not messages:
            return

        shutdown = any(message.get("type") == "SERVER_SHUTDOWN" for message in messages)
        if shutdown:
            ui.notify(state.translate("connect.server_shutdown"), type="warning")
        # The values taken in a game, or by the games of a group, only concern
        # an open player or game creation form, which reads them from the
        # state by itself.
        if state.apply_notifications(messages):
            await self._refresh_and_redraw()

    async def _periodic_refresh(self) -> None:
        """Reloads the data of the server and detects a lost connection."""
        state = self.state
        if self._busy():
            return
        if self._reload_if_profile_changed():
            return
        if not state.is_connected:
            if state.groups or state.games or state.server_info is not None:
                ui.notify(state.translate("connect.lost"), type="negative")
                state.disconnect()
                self.render()
            return
        await self._refresh_and_redraw()

    async def _refresh_and_redraw(self) -> None:
        """Reloads the data of the server, redrawing only when it changed.

        Redrawing an area recreates its fields, so an unconditional redraw
        would clear what the user is currently typing. Nothing is redrawn
        while an action of the user waits for the server, because the redraw
        would delete the element that started it: the action redraws the
        window itself once it is over, and the next tick catches up otherwise.
        """
        state = self.state
        if self._busy():
            return
        await guarded(state, state.refresh)
        # Another page may have changed the server while the data were read:
        # redrawing would show the new server with the former page.
        if self._reload_if_profile_changed():
            return
        if not self._busy() and state.signature() != self.__signature:
            self.render()

    def _busy(self) -> bool:
        """Tells whether the window must not be refreshed or redrawn now.

        Returns:
            bool: `True` while an operation of this browser session runs, or
            while the frontend changes of server for any page.
        """
        return self.state.switching or operation_in_progress(self.__client_id)

    def _reload_if_profile_changed(self) -> bool:
        """Reloads the page when another page changed the server in use.

        The frontend has a single connection, so changing of server replaces
        the data shown by every open page. Everything these pages hold (open
        windows, partially filled forms, identifiers of the former server)
        is obsolete: reloading the page is the only reliable way to drop it.

        Returns:
            bool: `True` when the page is being reloaded.
        """
        if self.state.profile_revision == self.__profile_revision:
            return False
        self.__profile_revision = self.state.profile_revision
        ui.context.client.run_javascript(
            f"sessionStorage.setItem('{PROFILE_CHANGED_FLAG}', '1');"
        )
        self._reload_window()
        return True

    @staticmethod
    def _reload_window() -> None:
        """Asks the browser to load the page again."""
        ui.navigate.reload()

    async def _announce_profile_change(self) -> None:
        """Tells the user that the page was reloaded because of a new server."""
        try:
            flagged = await ui.context.client.run_javascript(
                f"(() => {{ const flag = sessionStorage.getItem('{PROFILE_CHANGED_FLAG}');"
                f" sessionStorage.removeItem('{PROFILE_CHANGED_FLAG}'); return flag; }})()"
            )
        except TimeoutError, RuntimeError:
            return
        if flagged:
            ui.notify(
                self.state.translate(
                    "connect.profile_changed", server=self.state.server_display_name
                ),
                type="info",
            )
