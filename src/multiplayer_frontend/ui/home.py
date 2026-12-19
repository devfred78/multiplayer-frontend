"""Main area in "Home" mode.

The organisation of this area depends on the access level of the frontend.
While the frontend is not connected to a multiplayer server, the area holds
the connection form and the search for a server on the local network. Once
connected, it shows the name of the server as a title, the buttons creating a
game or a group, the groups of the server and the games without a group. The
games created by the user are framed in gold.

Clicking a group opens an area below it holding its games, and clicking a
game opens an area below it holding its participants and the actions offered
on it.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..avatar_upload import UploadedAvatar
from ..constants import (
    AccessLevel,
    GameAction,
    GameState,
    ParticipationRole,
    UserRole,
)
from ..exceptions import AvatarUploadError
from ..models import (
    DiscoveredServer,
    GameSummary,
    GroupSummary,
    PlayerOption,
    PlayerRecord,
    UserAccount,
)
from ..state import ApplicationState
from ..viewmodel import (
    GameActionKind,
    GroupClickBehaviour,
    can_administer_group,
    displayed_player_options,
    game_action_enabled,
    game_actions,
    game_control_enabled,
    game_state_label_key,
    group_click_behaviour,
    home_sections,
    participation_marker_key,
    participation_role_label_key,
    visible_games,
)
from .components import (
    GAME_COLOR_CLASSES,
    ImagePicker,
    PasswordPicker,
    ask_password,
    capacity_label,
    confirm,
    editable_image,
    game_square,
    group_square,
    guarded,
    message_dialog,
    render_avatar,
)
from .game_form import GameFactoryFields
from .player_form import PlayerForm
from .profiles import ProfileList

logger = logging.getLogger(__name__)

# Value of the drop-down list of the game creation templates keeping the
# current template of a group, whose name is not known.
KEEP_CURRENT_TEMPLATE = "__current__"

# Translation key of the button performing each game action.
ACTION_LABELS: dict[GameActionKind, str] = {
    GameActionKind.PLAY: "game.play",
    GameActionKind.SPECTATE: "game.spectate",
    GameActionKind.MANAGE: "game.manage",
    GameActionKind.LEAVE: "game.leave",
    GameActionKind.DELETE: "game.delete",
}


def _player_option_text(state: ApplicationState, option: PlayerOption) -> str:
    """Describes a value chosen in the player creation form of a game.

    Args:
        state (ApplicationState): The state providing the localised texts.
        option (PlayerOption): The option and the value chosen for a player.

    Returns:
        str: The name of the option followed by the chosen value.
    """
    value = option.value
    if isinstance(value, bool):
        text = state.translate("common.yes" if value else "common.no")
    elif value is None:
        text = state.translate("common.none")
    else:
        text = str(value)
    return f"{option.name}: {text}"


class HomeArea:
    """Draws and redraws the main area in "Home" mode."""

    def __init__(
        self,
        state: ApplicationState,
        on_change: Callable[[], Any],
        group_game_filters: dict[str, set[str]] | None = None,
    ):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the area triggered a change.
            group_game_filters (dict[str, set[str]] | None): The active game
                filters per group, preserved across redraws. Defaults to `None`.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__group_game_filters: dict[str, set[str]] = (
            group_game_filters if group_game_filters is not None else {}
        )
        self.__container: ui.element = ui.column().classes("w-full gap-4")
        self.render()

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        sections = home_sections(
            state.access_level, state.is_connected, state.server_config
        )
        with self.__container:
            if sections.connection_form:
                self._render_connection_form()
                return

            if sections.title:
                ui.label(state.site_name).classes("text-2xl font-semibold")
                ui.label(
                    state.translate(
                        "home.access_level",
                        level=state.translate(
                            f"access_level.{state.access_level.name.lower()}"
                        ),
                    )
                ).classes("text-xs text-gray-500")

            with ui.row().classes("gap-2"):
                if sections.new_game_button:
                    ui.button(
                        state.translate("home.new_game"),
                        icon="add",
                        on_click=self._open_new_game_dialog,
                    ).props("color=primary")
                if sections.new_group_button:
                    ui.button(
                        state.translate("home.new_group"),
                        icon="create_new_folder",
                        on_click=self._open_new_group_dialog,
                    ).props("outline")
                ui.button(
                    state.translate("common.refresh"),
                    icon="refresh",
                    on_click=self._refresh,
                ).props("flat")

            if sections.groups:
                self._render_groups("home.server_groups", state.groups)
            if sections.orphan_games:
                self._render_games(
                    "home.orphan_games",
                    visible_games(state.orphan_games, state.show_finished_games),
                    warn_if_approximate=True,
                )

    # ------------------------------------------------------------------ #
    # Connection form
    # ------------------------------------------------------------------ #
    def _render_connection_form(self) -> None:
        """Draws the form used to connect to a multiplayer server."""
        state = self.__state
        stored = state.config.server
        ui.label(state.translate("connect.title")).classes("text-2xl font-semibold")
        with ui.column().classes("mf-panel gap-2 w-96"):
            host = ui.input(
                label=state.translate("connect.server_address"),
                value=stored.get("host") or "",
            ).classes("w-full")
            port = ui.number(
                label=state.translate("connect.server_port"),
                value=stored.get("port"),
                format="%d",
                min=1,
                max=65535,
            ).classes("w-full")
            password = ui.input(
                label=(
                    f"{state.translate('connect.server_password')} "
                    f"({state.translate('common.optional')})"
                ),
                password=True,
            ).classes("w-full")
            secure = ui.checkbox(
                state.translate("connect.use_tls"),
                value=bool(stored.get("use_tls", False)),
            )
            with ui.row().classes("gap-2"):
                ui.button(
                    state.translate("connect.connect"),
                    icon="login",
                    on_click=lambda: self._connect(
                        (host.value or "").strip(),
                        int(port.value) if port.value else 0,
                        bool(secure.value),
                        password.value or None,
                    ),
                ).props("color=primary")
                ui.button(
                    state.translate("connect.search"),
                    icon="travel_explore",
                    on_click=self._search_servers,
                ).props("outline")
        ProfileList(state, self.__on_change)

    async def _connect(
        self,
        host: str,
        port: int,
        use_tls: bool,
        password: str | None,
        name: str = "",
    ) -> None:
        """Connects the frontend to a multiplayer server.

        Args:
            host (str): The address typed or discovered.
            port (int): The TCP port typed or discovered.
            use_tls (bool): Whether the connection must be secured.
            password (str | None): The server password, when provided.
            name (str): The name advertised by the server, when known.
                Defaults to `""`.
        """
        state = self.__state
        if not host:
            ui.notify(state.translate("connect.address_required"), type="warning")
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.connect(
                host, port, use_tls=use_tls, password=password, name=name
            ),
            failure_key="connect.failed",
        )
        if succeeded:
            ui.notify(state.translate("connect.connected"), type="positive")
        self.__on_change()

    async def _search_servers(self) -> None:
        """Searches for servers on the local network and lists the answers."""
        state = self.__state
        notification = ui.notification(
            state.translate("connect.searching"), spinner=True, timeout=None
        )
        try:
            succeeded, servers = await guarded(state, state.discover)
        finally:
            notification.dismiss()
        if not succeeded:
            return
        if not servers:
            ui.notify(state.translate("connect.no_server_found"), type="warning")
            return
        self._open_discovery_dialog(servers)

    def _open_discovery_dialog(self, servers: list[DiscoveredServer]) -> None:
        """Opens the window listing the servers found on the local network.

        Args:
            servers (list[DiscoveredServer]): The servers found.
        """
        state = self.__state
        with ui.dialog() as dialog, ui.card().classes("w-[32rem]"):
            ui.label(state.translate("connect.servers_found")).classes(
                "text-lg font-medium"
            )
            with ui.column().classes("w-full gap-1"):
                with ui.row().classes("w-full text-xs font-medium text-gray-600"):
                    ui.label(state.translate("connect.column_name")).classes("w-40")
                    ui.label(state.translate("connect.column_address")).classes("w-32")
                    ui.label(state.translate("connect.column_port")).classes("w-16")
                    ui.label(state.translate("connect.column_tls")).classes("w-16")
                for server in servers:
                    row = ui.row().classes(
                        "w-full items-center cursor-pointer rounded p-1 "
                        "hover:bg-blue-100"
                    )
                    with row:
                        ui.label(server.name or state.translate("common.unknown")).classes(
                            "w-40 truncate"
                        )
                        ui.label(server.host).classes("w-32")
                        ui.label(str(server.port)).classes("w-16")
                        ui.label(
                            state.translate(
                                "common.yes" if server.use_tls else "common.no"
                            )
                        ).classes("w-16")
                        if server.password_required:
                            ui.icon("lock").tooltip(
                                state.translate("connect.password_prompt")
                            )
                        if (
                            server.instance_id
                            and state.config.profile_by_instance_id(server.instance_id)
                        ):
                            ui.icon("bookmark").tooltip(
                                state.translate("profiles.known_server")
                            )
                    row.on(
                        "click",
                        lambda _=None, chosen=server: self._connect_discovered(
                            dialog, chosen
                        ),
                    )
            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.close"), on_click=dialog.close
                ).props("flat")
        dialog.open()

    async def _connect_discovered(
        self, dialog: ui.dialog, server: DiscoveredServer
    ) -> None:
        """Connects the frontend to a server found on the local network.

        Args:
            dialog (ui.dialog): The window listing the discovered servers.
            server (DiscoveredServer): The chosen server.
        """
        state = self.__state
        password: str | None = None
        if server.password_required:
            password = await ask_password(
                state, state.translate("connect.password_prompt")
            )
            if password is None:
                return
        dialog.close()
        await self._connect(
            server.host, server.port, server.use_tls, password, server.name
        )

    # ------------------------------------------------------------------ #
    # Groups
    # ------------------------------------------------------------------ #
    def _render_groups(self, title_key: str, groups: list[GroupSummary]) -> None:
        """Draws a section holding group squares.

        Args:
            title_key (str): The translation key of the title of the section.
            groups (list[GroupSummary]): The groups to draw.
        """
        state = self.__state
        with ui.column().classes("w-full gap-2"):
            ui.label(state.translate(title_key)).classes(
                "text-lg font-medium text-gray-700"
            )
            if not groups:
                ui.label(state.translate("home.no_group")).classes(
                    "text-sm text-gray-500"
                )
                return
            with ui.row().classes("gap-3 flex-wrap"):
                for group in groups:
                    group_square(state, group, self._click_group)
            for group in groups:
                if group.group_id in state.open_groups:
                    self._render_group_games(group)

    def _group_administrators(self, group: GroupSummary) -> list[UserAccount]:
        """Returns the administrators of a group, as told by the server.

        Args:
            group (GroupSummary): The group.

        Returns:
            list[UserAccount]: The administrators assigned to the group.
        """
        state = self.__state
        admins = [user for user in state.users if group.group_id in user.managed_groups]
        me = state.session.user
        if (
            me is not None
            and group.group_id in state.managed_groups
            and all(user.username != me.username for user in admins)
        ):
            admins.insert(0, me)
        # Avoid duplicates while preserving order.
        seen: set[str] = set()
        unique: list[UserAccount] = []
        for user in admins:
            if user.username in seen:
                continue
            seen.add(user.username)
            unique.append(user)
        return unique

    def _filtered_group_games(self, group: GroupSummary) -> list[GameSummary]:
        """Returns the games of a group after applying the active filters.

        When no filter is active, every visible game is returned. When at
        least one filter is active, a game is kept when it matches at least
        one of the active filters.

        Args:
            group (GroupSummary): The opened group.

        Returns:
            list[GameSummary]: The games to display.
        """
        state = self.__state
        games = visible_games(
            state.games_of_group(group.group_id), state.shows_finished_games_in(group.group_id)
        )
        active = self.__group_game_filters.get(group.group_id, set())
        if not active:
            return games

        created_ids = set(state.created_game_ids())
        selected: list[GameSummary] = []
        for game in games:
            participation = state.participation(game.game_id)
            matches = False
            if "created" in active and game.game_id in created_ids:
                matches = True
            if "player" in active and participation is ParticipationRole.PLAYER:
                matches = True
            if "observer" in active and participation is ParticipationRole.OBSERVER:
                matches = True
            if matches:
                selected.append(game)
        return selected

    async def _delete_group_direct(self, group: GroupSummary) -> None:
        """Deletes a group, after confirmation.

        Args:
            group (GroupSummary): The group to delete.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("group.confirm_delete", name=group.name)
        ):
            return
        succeeded, _ = await guarded(state, lambda: state.delete_group(group.group_id))
        if succeeded:
            ui.notify(
                state.translate("group.deleted", name=group.name),
                type="positive",
            )
            self.__on_change()

    def _render_group_games(self, group: GroupSummary) -> None:
        """Draws the area holding the details and games of an opened group.

        The area shows the group identity and administrators, the actions
        available on the group, then the filtered table of its games.

        Args:
            group (GroupSummary): The opened group.
        """
        state = self.__state
        can_create = (
            state.access_level >= AccessLevel.PLAYER
            or state.server_config is None
            or state.server_config.unauthenticated_game_creation_allowed
        )
        can_edit = can_administer_group(
            state.access_level, group.group_id, state.managed_groups
        )
        can_delete = state.access_level >= AccessLevel.ADMIN
        admins = self._group_administrators(group)

        panel = ui.column().classes("mf-panel w-full gap-4").mark(
            state.translate("group.opened", name=group.name)
        )
        with panel:
            # First row: group icon (left) + name and administrators (right).
            with ui.row().classes("w-full gap-4 items-start flex-wrap"):
                illustration = state.assets.illustration_url(
                    state.config.group_illustration(group.group_id)
                )
                if can_edit:
                    editable_image(
                        illustration,
                        state.translate("group.illustration"),
                        "edit-group-image",
                        lambda: self._open_group_image(group),
                    )
                elif illustration:
                    ui.image(illustration).classes("rounded shrink-0").style(
                        "width: 11rem; height: 11rem;"
                    )
                else:
                    ui.icon("groups").classes("bg-gray-200 rounded text-gray-500").style(
                        "width: 11rem; height: 11rem; font-size: 4rem;"
                    )

                with ui.column().classes("gap-2"):
                    ui.label(group.name).classes("text-2xl font-semibold")
                    ui.label(state.translate("group.administrators")).classes(
                        "text-sm font-medium text-gray-600"
                    )
                    if admins:
                        with ui.column().classes("gap-1"):
                            for admin in admins:
                                with ui.row().classes("items-center gap-2"):
                                    render_avatar(
                                        state.assets,
                                        state.config.account_avatar(admin.username)
                                        or state.assets.default_avatar,
                                        is_admin=(admin.role == UserRole.SERVER_ADMIN),
                                        size=28,
                                    )
                                    ui.label(admin.username).classes("text-sm")
                    else:
                        ui.label(state.translate("group.no_administrator")).classes(
                            "text-sm text-gray-500"
                        )

            # Second row: actions.
            with ui.row().classes("gap-2 flex-wrap"):
                if can_create:
                    ui.button(
                        state.translate("group.create_game"),
                        icon="add",
                        on_click=lambda _=None, gid=group.group_id: self._open_new_game_dialog(gid),
                    ).props("color=primary")
                if can_edit:
                    ui.button(
                        state.translate("group.edit"),
                        icon="edit",
                        on_click=lambda _=None, g=group: self._open_group_management(g),
                    ).props("outline")
                if can_delete:
                    ui.button(
                        state.translate("group.delete"),
                        icon="delete",
                        on_click=lambda _=None, g=group: self._delete_group_direct(g),
                    ).props("color=negative outline")

            # Third row: games table with filters.
            games = visible_games(
                state.games_of_group(group.group_id), state.shows_finished_games_in(group.group_id)
            )
            filtered = self._filtered_group_games(group)
            with ui.column().classes("w-full gap-2"):
                ui.label(state.translate("group.games_table")).classes(
                    "text-lg font-medium text-gray-700"
                )
                with ui.row().classes("gap-4 items-center flex-wrap"):
                    active = self.__group_game_filters.setdefault(group.group_id, set())

                    def toggle_filter(key: str, value: bool, gid: str = group.group_id) -> None:
                        current = self.__group_game_filters.setdefault(gid, set())
                        if value:
                            current.add(key)
                        else:
                            current.discard(key)
                        self.__on_change()

                    ui.checkbox(
                        state.translate("group.filter_created"),
                        value="created" in active,
                        on_change=lambda e: toggle_filter("created", bool(e.value)),
                    )
                    ui.checkbox(
                        state.translate("group.filter_player"),
                        value="player" in active,
                        on_change=lambda e: toggle_filter("player", bool(e.value)),
                    )
                    ui.checkbox(
                        state.translate("group.filter_observer"),
                        value="observer" in active,
                        on_change=lambda e: toggle_filter("observer", bool(e.value)),
                    )

                self._finished_games_switch(group.group_id)
                if not filtered:
                    ui.label(
                        state.translate("group.no_game")
                        if games
                        else state.translate("home.no_game")
                    ).classes("text-sm text-gray-500")
                else:
                    self._render_games_table(filtered)

    async def _click_group(self, group: GroupSummary) -> None:
        """Handles a click on a group square.

        Args:
            group (GroupSummary): The clicked group.
        """
        state = self.__state
        if group.group_id in state.open_groups:
            state.open_groups.discard(group.group_id)
            self.__on_change()
            return

        behaviour = group_click_behaviour(
            group, authorized=not state.group_requires_password(group.group_id)
        )
        password: str | None = None
        if behaviour is GroupClickBehaviour.ASK_PASSWORD:
            password = await ask_password(
                state, state.translate("group.password_prompt", name=group.name)
            )
            if password is None:
                return
        await self._open_group(group, password)

    async def _open_group(self, group: GroupSummary, password: str | None) -> None:
        """Reads the games of a group and opens the area holding them.

        Args:
            group (GroupSummary): The group to open.
            password (str | None): The password of the group, when required.
        """
        state = self.__state
        succeeded, _ = await guarded(
            state,
            lambda: state.authorize_group(group.group_id, password),
            failure_key="group.wrong_password",
        )
        if succeeded:
            for opened_id in state.open_groups - {group.group_id}:
                for opened_game in state.games_of_group(opened_id):
                    state.open_games.discard(opened_game.game_id)
            state.open_groups = {group.group_id}
        self.__on_change()

    def _open_group_image(self, group: GroupSummary) -> None:
        """Choose an illustration only while authorized for this group."""
        state = self.__state
        group_id = group.group_id
        self._open_image_picker(
            "group", group.name, "group.illustration", "group.illustration_saved",
            state.config.group_illustration(group_id),
            lambda: state.group(group_id) is not None and can_administer_group(
                state.access_level, group_id, state.managed_groups
            ),
            lambda image: state.config.set_group_illustration(group_id, image),
        )

    def _can_edit_game_image(self, game_id: str) -> bool:
        """Check the current game and its current group on each access."""
        state = self.__state
        game = state.game(game_id)
        if game is None:
            return False
        if state.access_level >= AccessLevel.ADMIN or state.is_game_creator(game):
            return True
        group_id = game.group_id or state.group_of_game(game_id)
        return group_id is not None and can_administer_group(
            state.access_level, group_id, state.managed_groups
        )

    def _open_game_image(self, game: GameSummary) -> None:
        """Save a game override without changing the group illustration."""
        state = self.__state
        self._open_image_picker(
            "game", game.name, "new_game.illustration", "game.illustration_saved",
            state.illustration_of_game(game),
            lambda: self._can_edit_game_image(game.game_id),
            lambda image: state.config.set_game_illustration(game.game_id, image),
        )

    def _open_image_picker(
        self,
        kind: str,
        name: str,
        title_key: str,
        saved_key: str | None,
        current: str | UploadedAvatar | None,
        allowed: Callable[[], bool],
        store: Callable[[str], None] | None = None,
        draft: Callable[[str | UploadedAvatar], None] | None = None,
    ) -> None:
        """Recheck permissions before committing a selected illustration."""
        if not allowed():
            return
        state = self.__state
        with ui.dialog() as dialog, ui.card().classes("w-[30rem]"):
            dialog.on("hide", dialog.delete)
            ui.label(state.translate(title_key)).classes("text-lg font-medium")
            if name:
                ui.label(name).classes("text-sm text-gray-600")
            picker = ImagePicker(
                state, None, kind=kind,
                value=current if isinstance(current, str) else None,
                upload=current if isinstance(current, UploadedAvatar) else None,
            )

            def save() -> None:
                choice = picker.upload or picker.value
                if not allowed() or not choice or choice == current:
                    dialog.close()
                    return
                if draft:
                    draft(choice)
                elif store and saved_key:
                    try:
                        with state.assets.prepare_illustration(
                            choice, state.config.max_avatar_file_size
                        ) as reference:
                            if reference:
                                store(reference)
                    except AvatarUploadError as exc:
                        ui.notify(state.translate(exc.reason_key), type="negative")
                        return
                    ui.notify(state.translate(saved_key))
                dialog.close()
                if saved_key:
                    self.__on_change()

            with ui.row().classes("w-full justify-end"):
                ui.button(state.translate("common.cancel"), on_click=dialog.close).props("flat")
                action = "common.save" if saved_key else "common.confirm"
                ui.button(state.translate(action), on_click=save)
        dialog.open()

    def _draft_image(
        self, name: Callable[[], str], group: ui.select | None = None,
        *, initial: str | None = None, marker: str | None = None,
    ) -> Callable[[], str | UploadedAvatar | None]:
        """Preview the inherited image but submit only an explicit choice."""
        state = self.__state
        selected: str | UploadedAvatar | None = initial
        kind = "game" if group is not None else "group"
        title = "new_game.illustration" if group is not None else "new_group.illustration"

        def current() -> str | UploadedAvatar | None:
            if selected is None and group is not None and group.value:
                return state.config.group_illustration(group.value)
            return selected

        def source() -> str:
            image = current()
            if isinstance(image, UploadedAvatar):
                return image.data_url
            return state.assets.illustration_url(image, game=group is not None) or ""

        def refresh() -> None:
            preview.set_source(source())

        def choose(image: str | UploadedAvatar) -> None:
            nonlocal selected
            selected = image
            refresh()

        def open_picker() -> None:
            self._open_image_picker(
                kind, name(), title, None, current(),
                lambda: not preview.is_deleted, draft=choose,
            )

        label = state.translate(title)
        preview = editable_image(
            source(), label,
            marker or ("new-game-image" if group is not None else "new-group-image"),
            open_picker,
        )
        if group is not None:
            group.on_value_change(refresh)
        return lambda: selected

    def _open_group_management(self, group: GroupSummary) -> None:
        """Opens the window used to manage a group.

        Args:
            group (GroupSummary): The group to manage.
        """
        state = self.__state
        group_id = group.group_id

        def allowed() -> bool:
            return state.group(group_id) is not None and can_administer_group(
                state.access_level, group_id, state.managed_groups
            )

        if not allowed():
            return
        initial_admins = [user.username for user in self._group_administrators(group)]
        initial_image = state.config.group_illustration(group_id)
        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes("w-[38rem]"):
            dialog.on("hide", dialog.delete)
            ui.label(state.translate("group.manage_title", name=group.name)).classes(
                "text-lg font-medium"
            )
            with ui.row().classes("w-full items-start no-wrap gap-4"):
                selected_image = self._draft_image(
                    lambda: group.name, initial=initial_image, marker="manage-group-image"
                )
                with ui.column().classes("flex-1 min-w-0 gap-2"):
                    ui.label(group.name).classes("text-xl font-bold break-all").tooltip(
                        state.translate("group.rename_unavailable")
                    )
                    administrators = ui.select(
                        options=state.user_names(),
                        multiple=True,
                        value=initial_admins.copy(),
                        label=state.translate("new_group.administrators"),
                    ).classes("w-full").props("dense use-chips")
                    if state.access_level < AccessLevel.ADMIN:
                        administrators.disable()
                    game_template: ui.select | None = None
                    initial_template = ""
                    if state.supports_game_factory:
                        template_options = self._game_template_options()
                        if group.game_factory_template_id in template_options:
                            initial_template = group.game_factory_template_id or ""
                        elif group.has_game_factory:
                            # The template of the group was deleted, or the server
                            # does not tell which one it is: the group keeps its copy.
                            initial_template = KEEP_CURRENT_TEMPLATE
                            template_options = {
                                KEEP_CURRENT_TEMPLATE: state.translate(
                                    "group.game_template_current"
                                ),
                                **template_options,
                            }
                        game_template = ui.select(
                            options=template_options,
                            value=initial_template,
                            label=state.translate("group.game_template_field"),
                        ).classes("w-full").props("dense")
                        if group.games_count > 0:
                            game_template.disable()
                            ui.label(state.translate("group.game_template_locked")).classes(
                                "text-xs text-orange-700"
                            )
                        else:
                            ui.label(state.translate("group.game_template_hint")).classes(
                                "text-xs text-gray-500"
                            )

            async def apply() -> None:
                """Save the group draft while preserving other group assignments."""
                if not allowed():
                    dialog.close()
                    return
                if (
                    game_template is not None and game_template.enabled
                    and game_template.value != initial_template
                    and game_template.value != KEEP_CURRENT_TEMPLATE
                    and not await self._change_game_template(group, game_template.value or None)
                ):
                    return
                if password.value:
                    succeeded, _ = await guarded(
                        state, lambda: state.set_group_password(group_id, password.value)
                    )
                    if not succeeded:
                        return
                    ui.notify(state.translate("group.password_updated"), type="positive")
                chosen = set(administrators.value or [])
                previous = set(initial_admins)
                if state.access_level >= AccessLevel.ADMIN and chosen != previous:
                    succeeded, _ = await guarded(
                        state,
                        lambda: state.assign_group_administrators(
                            group_id, sorted(chosen - previous),
                            removed=tuple(sorted(previous - chosen)),
                        ),
                    )
                    if not succeeded:
                        return
                image = selected_image()
                if image and image != initial_image and allowed():
                    try:
                        with state.assets.prepare_illustration(
                            image, state.config.max_avatar_file_size
                        ) as reference:
                            if reference:
                                state.config.set_group_illustration(group_id, reference)
                    except AvatarUploadError as exc:
                        ui.notify(state.translate(exc.reason_key), type="negative")
                        return
                    ui.notify(state.translate("group.illustration_saved"))
                dialog.close()
                self.__on_change()

            async def remove_password() -> None:
                """Removes the password protection of the group."""
                succeeded_removal, _ = await guarded(
                    state, lambda: state.set_group_password(group.group_id, None)
                )
                if succeeded_removal:
                    ui.notify(
                        state.translate("group.password_updated"), type="positive"
                    )
                    dialog.close()
                    self.__on_change()

            async def delete() -> None:
                """Deletes the group, after confirmation."""
                if not await confirm(
                    state, state.translate("group.confirm_delete", name=group.name)
                ):
                    return
                succeeded_deletion, _ = await guarded(
                    state, lambda: state.delete_group(group.group_id)
                )
                if succeeded_deletion:
                    ui.notify(
                        state.translate("group.deleted", name=group.name),
                        type="positive",
                    )
                    dialog.close()
                    self.__on_change()

            with ui.row().classes("items-center gap-2"):
                password = PasswordPicker(
                    state,
                    state.translate(
                        "profile.change_password" if group.requires_password else "common.set_optional_password"
                    ),
                )
                if group.requires_password:
                    ui.button(
                        state.translate("group.remove_password"), on_click=remove_password
                    ).props("flat dense")
            with ui.row().classes("w-full items-center justify-end gap-2"):
                if state.access_level >= AccessLevel.ADMIN:
                    ui.button(state.translate("group.delete"), on_click=delete).props(
                        "outline color=negative dense"
                    ).classes("mr-auto")
                ui.button(state.translate("common.cancel"), on_click=dialog.close).props("flat")
                ui.button(state.translate("common.save"), on_click=apply).props("color=primary")
        dialog.open()

    async def _change_game_template(
        self, group: GroupSummary, template_id: str | None
    ) -> bool:
        """Replaces or removes the game creation template of a group.

        Args:
            group (GroupSummary): The managed group.
            template_id (str | None): The template to apply, or `None` to
                remove the template of the group.
        """
        state = self.__state
        group_password: str | None = None
        if state.group_requires_password(group.group_id):
            group_password = await ask_password(
                state, state.translate("group.password_prompt", name=group.name)
            )
            if group_password is None:
                return False
        succeeded, _ = await guarded(
            state,
            lambda: state.set_group_game_factory(
                group.group_id, template_id, group_password
            ),
            failure_key="group.game_template_failed",
        )
        if succeeded:
            ui.notify(
                state.translate(
                    "group.game_template_updated"
                    if template_id
                    else "group.game_template_removed"
                ),
                type="positive",
            )
        return succeeded

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    def _render_games(
        self,
        title_key: str,
        games: list[GameSummary],
        *,
        warn_if_approximate: bool = False,
    ) -> None:
        """Draws a collapsible section holding orphan games.

        Args:
            title_key (str): The translation key of the title of the section.
            games (list[GameSummary]): The games to draw.
            warn_if_approximate (bool): Whether to warn the user that the
                section may hold games of a group the frontend cannot read.
                Defaults to `False`.
        """
        state = self.__state
        expanded = bool(self.__state.orphan_games_expanded)
        with ui.column().classes("w-full gap-2"):
            with ui.row().classes("items-center gap-1"):
                ui.label(state.translate(title_key)).classes(
                    "text-lg font-medium text-gray-700 cursor-pointer"
                ).on("click", self._toggle_orphan_games)
                ui.button(
                    icon="expand_less" if expanded else "expand_more",
                    on_click=self._toggle_orphan_games,
                ).props("flat dense round").mark("home.orphan_games_toggle")
            if not expanded:
                return
            self._finished_games_switch(None)
            if warn_if_approximate and not state.orphan_games_exact:
                ui.label(state.translate("home.orphan_games_approximate")).classes(
                    "text-xs text-gray-500"
                )
            if not games:
                ui.label(state.translate("home.no_game")).classes(
                    "text-sm text-gray-500"
                )
                return
            self._render_games_table(games)

    def _finished_games_switch(self, group_id: str | None) -> None:
        """Render a switch scoped to this list, even when it is empty."""
        state = self.__state
        if not state.finished_games_switch_visible:
            return

        def change(show: bool) -> None:
            state.set_show_finished_games(show, group_id)
            self.__on_change()

        ui.switch(
            state.translate("home.show_finished_games"),
            value=state.shows_finished_games_in(group_id),
            on_change=lambda event: change(bool(event.value)),
        )

    def _toggle_orphan_games(self, *_: Any) -> None:
        """Shows or hides the orphan games list."""
        self.__state.orphan_games_expanded = not bool(self.__state.orphan_games_expanded)
        self.__on_change()

    def _render_games_table(self, games: list[GameSummary]) -> None:
        """Draws the table of games for the opened group.

        Args:
            games (list[GameSummary]): The games to display.
        """
        state = self.__state
        unlimited = state.translate("game.unlimited")

        def players_cell(game: GameSummary) -> str:
            minimum = game.min_players
            current = game.players_count
            maximum = unlimited if game.max_players is None else game.max_players
            return (
                f"<span>{minimum} &gt; </span>"
                f"<span class='mf-count-current'>{current}</span>"
                f"<span> &gt; {maximum}</span>"
            )

        def observers_cell(game: GameSummary) -> str:
            current = game.observers_count
            maximum = unlimited if game.max_observers is None else game.max_observers
            return (
                f"<span class='mf-count-current'>{current}</span>"
                f"<span> &gt; {maximum}</span>"
            )

        with ui.element("table").classes("mf-game-table"):
            with ui.element("thead"), ui.element("tr"):
                for key in (
                    "group.col_game",
                    "group.col_creator",
                    "group.col_players",
                    "group.col_observers",
                ):
                    with ui.element("th"):
                        ui.label(state.translate(key))
            with ui.element("tbody"):
                for game in games:
                    color_class = GAME_COLOR_CLASSES.get(game.color, "mf-game-green")
                    row = ui.element("tr").classes(f"mf-game-row {color_class}")
                    row.style("cursor: pointer;")
                    row.on("click", lambda _=None, g=game: self._click_game(g))
                    with row:
                        with ui.element("td"), ui.row().classes("items-center gap-2"):
                            illustration = state.assets.illustration_url(
                                state.illustration_of_game(game), game=True
                            )
                            if illustration:
                                ui.image(illustration).style(
                                    "width: 2rem; height: 2rem; object-fit: contain;"
                                )
                            else:
                                ui.icon("sports_esports").style("font-size: 1.5rem;")
                            ui.label(game.name).classes("mf-game-row-name")
                            if game.requires_password:
                                ui.icon("lock").style("font-size: 1.9rem;")
                            if game.state is GameState.PAUSING:
                                ui.icon("pause_circle").style(
                                    "font-size: 1.9rem;"
                                ).tooltip(state.translate("game.state_pausing"))
                        with ui.element("td"):
                            ui.label(game.creator or "")
                        with ui.element("td"):
                            ui.html(players_cell(game), sanitize=False).mark(
                                state.translate(
                                    "game.players",
                                    count=game.players_count,
                                    maximum=(
                                        str(game.max_players)
                                        if game.max_players is not None
                                        else state.translate("game.unlimited")
                                    ),
                                )
                            )
                        with ui.element("td"):
                            ui.html(observers_cell(game), sanitize=False)
                    if game.game_id in state.open_games:
                        with (
                            ui.element("tr").classes("mf-game-details-row"),
                            ui.element("td").props("colspan=4"),
                        ):
                            self._render_game_details(game)


    def _render_game_square(self, game: GameSummary) -> None:
        """Draws the square of a game, framed in gold when the user created it.

        Args:
            game (GameSummary): The game to draw.
        """
        state = self.__state
        role = state.participation(game.game_id)
        game_square(
            state,
            game,
            self._click_game,
            marker=(
                state.translate(participation_marker_key(role))
                if role is not None
                else None
            ),
            created=game.game_id in state.created_game_ids(),
        )

    async def _click_game(self, game: GameSummary) -> None:
        """Handles a click on a game square.

        Opening a game reads its participants, when the server lets the
        frontend see them.

        Args:
            game (GameSummary): The clicked game.
        """
        state = self.__state
        if game.game_id in state.open_games:
            state.open_games.discard(game.game_id)
        else:
            state.open_games = {game.game_id}
            await guarded(state, state.load_participants, game.game_id)
        self.__on_change()

    def _render_game_details(self, game: GameSummary) -> None:
        """Draws the area opened below a game.

        Args:
            game (GameSummary): The opened game.
        """
        state = self.__state
        group_id = game.group_id or state.group_of_game(game.game_id)
        participation = state.participation(game.game_id)
        actions = game_actions(
            game,
            state.access_level,
            state.server_config,
            is_creator=game.game_id in state.created_game_ids(),
            administers_group=(
                group_id is not None
                and can_administer_group(
                    state.access_level, group_id, state.managed_groups
                )
            ),
            participation=participation,
        )

        with ui.column().classes("mf-panel w-full gap-3"):
            # Line 1: icon on the left, name/state/counts on the right.
            with ui.row().classes("gap-4 items-center flex-wrap"):
                illustration = state.assets.illustration_url(
                    state.illustration_of_game(game), game=True
                )
                paused = game.state is GameState.PAUSING
                with ui.element("div").classes("relative shrink-0").style("width:4rem;height:4rem"):
                    image: ui.element
                    if self._can_edit_game_image(game.game_id):
                        image = editable_image(
                            illustration,
                            state.translate("new_game.illustration"),
                            "edit-game-image",
                            lambda: self._open_game_image(game),
                            classes="mf-game-image",
                        )
                    elif illustration:
                        image = ui.image(illustration).classes("w-full h-full")
                    else:
                        image = ui.icon("sports_esports", size="2.5rem").classes("w-full h-full")
                    if paused:
                        image.style("filter: brightness(45%)")
                        ui.icon("pause_circle", size="2.2rem").classes(
                            "absolute inset-0 m-auto text-white opacity-75 pointer-events-none mf-game-pause"
                        )
                with ui.column().classes("gap-1"):
                    with ui.row().classes("items-center gap-2"):
                        ui.label(game.name).classes("text-lg font-medium")
                        if game.requires_password:
                            ui.icon("lock").style(
                                "font-size: 1.4rem; color: #d4a017;"
                            )
                    with ui.row().classes("gap-3 flex-wrap items-center"):
                        ui.label(
                            f"{state.translate('game.state')}: "
                            f"{state.translate(game_state_label_key(game.state))}"
                        ).classes("text-sm")
                        ui.label(
                            f"{state.translate('group.col_players')}: "
                            f"{capacity_label(game.players_count, game.max_players)}"
                        ).classes("text-sm")
                        ui.label(
                            f"{state.translate('group.col_observers')}: "
                            f"{capacity_label(game.observers_count, game.max_observers)}"
                        ).classes("text-sm")
                    if game.min_players > 0:
                        ui.label(
                            state.translate("game.min_players", minimum=game.min_players)
                        ).classes("text-xs text-gray-500")
                    if game.has_player_factory:
                        ui.label(state.translate("game.player_form")).classes(
                            "text-xs text-gray-500"
                        )
                    if participation is ParticipationRole.PLAYER:
                        ui.label(state.translate("game.you_play")).classes("text-sm")
                    elif participation is ParticipationRole.OBSERVER:
                        ui.label(state.translate("game.you_spectate")).classes("text-sm")

            # Line 2: participants.
            self._render_participants(
                game, can_ban=GameActionKind.MANAGE in actions
            )

            # Line 3: action buttons.
            with ui.row().classes("gap-2 flex-wrap"):
                for action in actions:
                    button = ui.button(
                        state.translate(ACTION_LABELS[action]),
                        on_click=lambda _=None, chosen=action, target=game: (
                            self._perform(target, chosen)
                        ),
                    ).props(
                        "dense color=negative"
                        if action is GameActionKind.DELETE
                        else (
                            "dense color=primary"
                            if action is GameActionKind.PLAY
                            else "dense"
                        )
                    )
                    if not game_action_enabled(game, action):
                        button.disable()

    def _render_participants(self, game: GameSummary, *, can_ban: bool) -> None:
        """Draws the players and the spectators of a game.

        The participants are visible to everyone when the server allows it;
        otherwise, only to the server administrators, the administrators of
        the group of the game and its creator.

        Args:
            game (GameSummary): The game to describe.
            can_ban (bool): Whether the user may ban the participants, that
                is to say whether the user may manage the game.
        """
        state = self.__state
        participants = state.participants(game.game_id)
        if participants is None:
            ui.label(state.translate("game.participants_unavailable")).classes(
                "text-xs text-gray-500"
            )
            return
        if not participants:
            ui.label(state.translate("game.no_participant")).classes(
                "text-sm text-gray-500"
            )
            return
        with ui.column().classes("gap-1 w-full"):
            for player, role in participants:
                self._render_participant(game, player, role, can_ban=can_ban)

    def _render_participant(
        self, game: GameSummary, player: PlayerRecord, role: str, *, can_ban: bool
    ) -> None:
        """Draws one participant of a game, with their avatar, role and ban button.

        Args:
            game (GameSummary): The game the participant belongs to.
            player (PlayerRecord): The participant to draw.
            role (str): The role held by the participant in the game.
            can_ban (bool): Whether the ban button is offered.
        """
        state = self.__state
        is_admin = any(
            account.username == player.name and account.role == UserRole.SERVER_ADMIN
            for account in state.users
        )
        is_self = player.name == state.username
        with ui.row().classes("w-full items-center gap-2 no-wrap bg-gray-100 rounded px-2 py-1"):
            render_avatar(
                state.assets,
                state.config.account_avatar(player.name) or state.assets.default_avatar,
                size=32,
                is_admin=is_admin,
            )
            with ui.column().classes("grow gap-0"):
                ui.label(player.name)
                for option in displayed_player_options(player):
                    ui.label(_player_option_text(state, option)).classes(
                        "text-xs text-gray-600"
                    )
            ui.label(state.translate(participation_role_label_key(role))).classes(
                "text-sm text-gray-600"
            )
            if can_ban and not is_self:
                ui.button(
                    state.translate("game.ban"),
                    icon="block",
                    on_click=lambda _=None, target_player=player: self._kick_participant(
                        game, target_player
                    ),
                ).props("flat dense color=negative")

    async def _kick_participant(
        self, game: GameSummary, player: PlayerRecord
    ) -> None:
        """Bans a participant from the game, after confirmation.

        Args:
            game (GameSummary): The game from which to ban the participant.
            player (PlayerRecord): The participant to ban.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("game.confirm_kick", name=player.name)
        ):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.kick(game.game_id, player.player_id),
            failure_key="game.kick_failed",
        )
        if succeeded:
            ui.notify(state.translate("game.kicked"), type="positive")
        self.__on_change()

    async def _perform(self, game: GameSummary, action: GameActionKind) -> None:
        """Performs the action chosen on a game.

        Args:
            game (GameSummary): The game the action applies to.
            action (GameActionKind): The chosen action.
        """
        state = self.__state
        # The area holding the clicked button may be redrawn by a server
        # notification while the request is in flight, so the page layout is
        # captured now to open the game window once the game is joined.
        layout = ui.context.client.layout
        if action is GameActionKind.MANAGE:
            self._open_game_management(game)
            return
        if action is GameActionKind.DELETE:
            if game.state is GameState.PENDING:
                await self._delete_pending(game)
            else:
                await self._delete(game)
            return
        if action is GameActionKind.LEAVE:
            succeeded, _ = await guarded(
                state, lambda: state.leave_game(game.game_id)
            )
            if succeeded:
                ui.notify(state.translate("game.left", name=game.name))
            self.__on_change()
            return

        role = (
            ParticipationRole.PLAYER
            if action is GameActionKind.PLAY
            else ParticipationRole.OBSERVER
        )
        password: str | None = None
        if game.requires_password:
            password = await ask_password(
                state, state.translate("game.password_prompt", name=game.name)
            )
            if password is None:
                return
        if role is ParticipationRole.PLAYER and game.has_player_factory:
            await self._join_with_form(game, password, layout)
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.join_game(game.game_id, role, password),
            failure_key="game.join_failed",
        )
        if succeeded:
            with layout:
                self._announce_join(game, role)
        self.__on_change()

    async def _delete(self, game: GameSummary) -> None:
        """Deletes a finished game, after confirmation.

        Args:
            game (GameSummary): The finished game to delete.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("game.confirm_delete", name=game.name)
        ):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.delete_game(game.game_id),
            failure_key="game.delete_failed",
        )
        if succeeded:
            ui.notify(state.translate("game.deleted", name=game.name), type="positive")
        self.__on_change()

    async def _delete_pending(self, game: GameSummary) -> None:
        """Deletes a pending game, after confirmation.

        Args:
            game (GameSummary): The pending game to delete.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("game.confirm_delete_pending", name=game.name)
        ):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.delete_pending_game(game.game_id),
            failure_key="game.delete_failed",
        )
        if succeeded:
            ui.notify(state.translate("game.deleted", name=game.name), type="positive")
        self.__on_change()

    def _announce_join(self, game: GameSummary, role: ParticipationRole) -> None:
        """Opens the window replacing the module of the game, once joined.

        Args:
            game (GameSummary): The joined game.
            role (ParticipationRole): The role held in the game.
        """
        state = self.__state
        title_key = (
            "game.simulated_player_title"
            if role is ParticipationRole.PLAYER
            else "game.simulated_spectator_title"
        )
        message_dialog(
            state,
            state.translate(title_key),
            state.translate("game.simulated_body", name=game.name),
        )

    async def _join_with_form(
        self, game: GameSummary, password: str | None, layout: ui.element
    ) -> None:
        """Opens the player creation form of a game, to join it as a player.

        Args:
            game (GameSummary): The game to join.
            password (str | None): The password of the game, when required.
            layout (ui.element): The layout of the page, holding the form.
        """
        state = self.__state
        succeeded, factory = await guarded(
            state,
            lambda: state.game_factory(game.game_id, password),
            failure_key="game.join_failed",
        )
        if not succeeded:
            self.__on_change()
            return

        def joined() -> None:
            """Announces the game joined, then redraws the window."""
            self._announce_join(game, ParticipationRole.PLAYER)
            self.__on_change()

        with layout:
            PlayerForm(state, game, factory, password, joined)

    def _open_game_management(self, game: GameSummary) -> None:
        """Opens the window used to manage a game.

        Args:
            game (GameSummary): The game to manage.
        """
        state = self.__state

        with ui.dialog() as dialog, ui.card().classes("w-[30rem]"):
            ui.label(state.translate("game.manage_title", name=game.name)).classes(
                "text-lg font-medium"
            )

            with ui.row().classes("gap-2 flex-wrap"):
                for action, label_key in (
                    (GameAction.START, "game.start"),
                    (GameAction.PAUSE, "game.pause"),
                    (GameAction.RESUME, "game.resume"),
                ):
                    control = ui.button(
                        state.translate(label_key),
                        on_click=lambda _=None, chosen=action: self._control(
                            dialog, game, chosen
                        ),
                    ).props("dense outline")
                    if not game_control_enabled(
                        game.state, action, enough_players=game.has_enough_players
                    ):
                        control.disable()
                stop = ui.button(
                    state.translate("game.stop"),
                    on_click=lambda _=None: self._stop(dialog, game),
                ).props("dense color=negative")
                if not game_control_enabled(game.state, GameAction.STOP):
                    stop.disable()

            if game.state is GameState.PENDING and not game.has_enough_players:
                ui.label(
                    state.translate(
                        "game.not_enough_players",
                        minimum=game.min_players,
                        count=game.players_count,
                    )
                ).classes("text-sm text-orange-700")

            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.close"), on_click=dialog.close
                ).props("flat")
        dialog.open()

    async def _control(
        self, dialog: ui.dialog, game: GameSummary, action: GameAction
    ) -> None:
        """Starts, pauses or resumes a game.

        Args:
            dialog (ui.dialog): The management window of the game.
            game (GameSummary): The game to control.
            action (GameAction): The action to perform.
        """
        state = self.__state
        succeeded, _ = await guarded(
            state,
            lambda: state.control_game(game.game_id, action),
            failure_key="game.control_failed",
        )
        if succeeded:
            ui.notify(
                state.translate("game.controlled", action=action.value),
                type="positive",
            )
            dialog.close()
        self.__on_change()

    async def _stop(self, dialog: ui.dialog, game: GameSummary) -> None:
        """Stops a game, after confirmation.

        Args:
            dialog (ui.dialog): The management window of the game.
            game (GameSummary): The game to stop.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("game.confirm_stop", name=game.name)
        ):
            return
        await self._control(dialog, game, GameAction.STOP)

    # ------------------------------------------------------------------ #
    # Creation forms
    # ------------------------------------------------------------------ #
    def _open_new_game_dialog(self, group_id: str | None = None) -> None:
        """Opens the window used to create a game.

        When the chosen group was created with a game creation template, the
        standard fields are replaced by the fields built from the options of
        that template, the illustration of the game excepted: the server only
        keeps the values of the template when it creates the game.

        Args:
            group_id (str | None): The group the created game must belong to.
                When provided, the form is fixed to that group. Defaults to
                `None`. Ignored when it is not a string (NiceGUI click event).
        """
        if not isinstance(group_id, str):
            group_id = None
        state = self.__state
        fixed_group_id = group_id
        orphan_allowed = (
            state.server_config is None or state.server_config.orphan_games_allowed
        )
        options: dict[str, str] = {
            group_item.group_id: group_item.name for group_item in state.groups
        }
        if fixed_group_id:
            # The game is created from inside a group: it must belong to it.
            options = {
                gid: name for gid, name in options.items() if gid == fixed_group_id
            }
            if not options:
                fixed_group = state.group(fixed_group_id)
                options = {
                    fixed_group_id: (
                        fixed_group.name if fixed_group is not None else fixed_group_id
                    )
                }
        elif orphan_allowed:
            options[""] = state.translate("new_game.no_group")
        # The form of the template of the chosen group, once read, and a
        # counter telling apart the successive readings of the forms.
        current: dict[str, Any] = {"fields": None, "loading": 0}

        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes("w-[46rem]"):
            dialog.on("hide", dialog.delete)
            ui.label(state.translate("new_game.title")).classes("text-lg font-medium")
            template: ui.select | None = None
            with ui.row().classes("w-full items-start no-wrap gap-4"):
                illustration = ui.column().classes("shrink-0")
                with ui.column().classes("flex-1 min-w-0 gap-2"):
                    name = ui.input(label=state.translate("new_game.name")).props(
                        "dense input-class='text-xl font-bold'"
                    ).classes("w-full")
                    group = ui.select(
                        options=options,
                        value=fixed_group_id or next(iter(options), ""),
                        label=state.translate("new_game.group"),
                        on_change=lambda event: load_form(event.value or ""),
                    ).classes("w-full").props("dense")
                    if fixed_group_id:
                        group.disable()
                    if state.supports_player_factory and state.factory_templates:
                        template_options = {"": state.translate("new_game.no_player_template")}
                        template_options.update({
                            item.template_id: item.name
                            for item in sorted(state.factory_templates, key=lambda item: item.name.lower())
                        })
                        template = ui.select(
                            options=template_options,
                            value="",
                            label=state.translate("new_game.player_template"),
                        ).classes("w-full").props("dense")
                        template.tooltip(state.translate("new_game.player_template_hint"))
                    factory_area = ui.column().classes("w-full gap-2")
                    factory_area.set_visibility(False)

                def draft_name() -> str:
                    fields = current["fields"]
                    if fields is not None:
                        return fields.game_name() or ""
                    return (name.value or "") if name.visible else ""

                with illustration:
                    selected_image = self._draft_image(draft_name, group)

            with ui.column().classes("w-full gap-3") as standard:
                with ui.element("div").classes("grid grid-cols-1 sm:grid-cols-3 w-full gap-3"):
                    min_players = ui.number(
                        label=state.translate("new_game.min_players"), value=0, min=0, format="%d",
                    ).classes("w-full min-w-0").props("dense")
                    max_players = ui.number(
                        label=state.translate("new_game.max_players"), value=4, min=0, format="%d",
                    ).classes("w-full min-w-0").props("dense")
                    max_observers = ui.number(
                        label=state.translate("new_game.max_observers"), value=10, min=0, format="%d",
                    ).classes("w-full min-w-0").props("dense")
                turn_based = ui.checkbox(state.translate("new_game.turn_based"))
                password = PasswordPicker(state, state.translate("common.set_optional_password"))

            def uses_game_form(group_id: str) -> bool:
                """Tells whether the games of a group are created from a form.

                Args:
                    group_id (str): The identifier of the chosen group.

                Returns:
                    bool: `True` when the group holds a game creation form.
                """
                chosen = state.group(group_id) if group_id else None
                return (
                    chosen is not None
                    and chosen.has_game_factory
                    and state.supports_game_factory
                )

            def show_retry(message_key: str, group_id: str) -> None:
                """Replaces the form of the template by a retry button.

                Args:
                    message_key (str): The translation key of the message
                        explaining why the form is not displayed.
                    group_id (str): The identifier of the chosen group.
                """
                factory_area.clear()
                with factory_area:
                    ui.label(state.translate(message_key)).classes(
                        "text-sm text-orange-700"
                    )
                    ui.button(
                        state.translate("game_form.load"),
                        icon="refresh",
                        on_click=lambda: load_form(group_id),
                    ).props("outline dense")

            async def load_form(group_id: str) -> None:
                """Reads the form of the chosen group and displays it.

                Args:
                    group_id (str): The identifier of the chosen group, `""`
                        for an orphan game.
                """
                current["loading"] += 1
                reading = current["loading"]
                current["fields"] = None
                factory_area.clear()
                custom = uses_game_form(group_id)
                name.set_visibility(not custom)
                if template is not None:
                    template.set_visibility(not custom)
                standard.set_visibility(not custom)
                factory_area.set_visibility(custom)
                if not custom:
                    return
                group_password: str | None = None
                if state.group_requires_password(group_id):
                    chosen = state.group(group_id)
                    group_password = await ask_password(
                        state,
                        state.translate(
                            "group.password_prompt",
                            name=chosen.name if chosen is not None else group_id,
                        ),
                    )
                    if group_password is None:
                        if reading == current["loading"]:
                            show_retry("game_form.password_required", group_id)
                        return
                with factory_area:
                    ui.label(state.translate("game_form.loading")).classes(
                        "text-sm text-gray-500"
                    )
                succeeded, factory = await guarded(
                    state,
                    lambda: state.group_game_factory(group_id, group_password),
                    failure_key="game_form.read_failed",
                )
                if dialog.is_deleted or reading != current["loading"]:
                    # Another group was chosen meanwhile.
                    return
                if not succeeded:
                    show_retry("game_form.unavailable", group_id)
                    return
                factory_area.clear()
                with factory_area:
                    current["fields"] = GameFactoryFields(state, factory)

            async def create_from_form() -> None:
                """Creates the game from the form of the template of its group."""
                fields: GameFactoryFields | None = current["fields"]
                if fields is None:
                    ui.notify(state.translate("game_form.not_ready"), type="warning")
                    return
                values = fields.values()
                if values is None:
                    return
                group_id = group.value or ""
                chosen = state.group(group_id)
                title = fields.game_name()
                succeeded, _ = await guarded(
                    state,
                    lambda: state.create_game(
                        # The server names the game from the form: the name
                        # sent alongside is only required by the protocol.
                        title or (chosen.name if chosen is not None else group_id),
                        group_id=group_id,
                        illustration=selected_image(),
                        game_factory_values=values,
                    ),
                    failure_key="new_game.failed",
                )
                if succeeded:
                    ui.notify(
                        state.translate("new_game.created", name=title)
                        if title
                        else state.translate("new_game.created_from_form"),
                        type="positive",
                    )
                    dialog.close()
                    self.__on_change()
                    return
                # A value may have been taken meanwhile: the form is read again
                # so that it shows the values still available.
                await load_form(group_id)

            async def create() -> None:
                """Creates the game with the values of the area."""
                if uses_game_form(group.value or ""):
                    await create_from_form()
                    return
                title = (name.value or "").strip()
                if not title:
                    ui.notify(state.translate("new_game.name_required"), type="warning")
                    return
                minimum = int(min_players.value) if min_players.value else 0
                maximum = int(max_players.value) if max_players.value else None
                # A negative value is reported by the creation itself.
                if maximum is not None and 0 <= maximum < minimum:
                    ui.notify(
                        state.translate("new_game.min_above_max"), type="warning"
                    )
                    return
                group_password: str | None = None
                if group.value and state.group_requires_password(group.value):
                    chosen = state.group(group.value)
                    group_password = await ask_password(
                        state,
                        state.translate(
                            "group.password_prompt",
                            name=chosen.name if chosen is not None else group.value,
                        ),
                    )
                    if group_password is None:
                        return
                factory_template_id = (
                    template.value or None if template is not None else None
                )
                succeeded, _ = await guarded(
                    state,
                    lambda: state.create_game(
                        title,
                        group_id=group.value or None,
                        group_password=group_password,
                        password=password.value or None,
                        illustration=selected_image(),
                        min_players=minimum,
                        max_players=maximum,
                        max_observers=int(max_observers.value)
                        if max_observers.value
                        else None,
                        turn_based=bool(turn_based.value),
                        factory_template_id=factory_template_id,
                    ),
                    failure_key="new_game.failed",
                )
                if succeeded:
                    ui.notify(
                        state.translate("new_game.created", name=title),
                        type="positive",
                    )
                    dialog.close()
                self.__on_change()

            with ui.row().classes("w-full justify-end"):
                ui.button(state.translate("common.cancel"), on_click=dialog.close).props("flat")
                ui.button(state.translate("common.create"), on_click=create).props("color=primary")
            if uses_game_form(group.value or ""):
                ui.timer(0, lambda: load_form(group.value or ""), once=True)
        dialog.open()

    def _open_new_group_dialog(self) -> None:
        """Keep group creation independent of home page refreshes."""
        state = self.__state
        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes("w-[38rem]"):
            dialog.on("hide", dialog.delete)
            ui.label(state.translate("new_group.title")).classes("text-lg font-medium")
            with ui.row().classes("w-full items-start no-wrap gap-4"):
                illustration = ui.column().classes("shrink-0")
                with ui.column().classes("flex-1 min-w-0 gap-2"):
                    name = ui.input(label=state.translate("new_group.name")).props(
                        "dense input-class='text-xl font-bold'"
                    ).classes("w-full")
                    administrators = ui.select(
                        options=state.user_names(),
                        multiple=True,
                        label=state.translate("new_group.administrators"),
                        value=[state.username] if state.username else [],
                    ).classes("w-full").props("dense use-chips")
                    administrators.tooltip(state.translate("new_group.administrators_hint"))
                    game_template = ui.select(
                        options=self._game_template_options(),
                        value="",
                        label=state.translate("new_group.game_template"),
                    ).classes("w-full").props("dense")
                    game_template.tooltip(state.translate("new_group.game_template_hint"))
                    if not state.supports_game_factory or not state.game_factory_templates:
                        game_template.disable()
                with illustration:
                    selected_image = self._draft_image(lambda: name.value or "")

            password = PasswordPicker(state, state.translate("common.set_optional_password"))

            async def create() -> None:
                """Create the group and assign its administrators."""
                title = (name.value or "").strip()
                if not title:
                    ui.notify(
                        state.translate("new_group.name_required"), type="warning"
                    )
                    return
                template_id = game_template.value or None
                succeeded, group_id = await guarded(
                    state,
                    lambda: state.create_group(
                        title,
                        password=password.value or None,
                        illustration=selected_image(),
                        game_factory_template_id=template_id,
                    ),
                    failure_key="new_group.failed",
                )
                if succeeded:
                    chosen = list(administrators.value or [])
                    if group_id and chosen:
                        await guarded(
                            state,
                            lambda: state.assign_group_administrators(
                                group_id, chosen
                            ),
                        )
                    dialog.close()
                    ui.notify(
                        state.translate("new_group.created", name=title),
                        type="positive",
                    )
                    self.__on_change()

            with ui.row().classes("w-full justify-end"):
                ui.button(state.translate("common.cancel"), on_click=dialog.close).props("flat")
                ui.button(state.translate("common.create"), on_click=create).props("color=primary")
        dialog.open()

    def _game_template_options(self) -> dict[str, str]:
        """Returns the choices of a drop-down list of game creation templates.

        Returns:
            dict[str, str]: The "None" choice, under the empty value, then the
            game creation templates of the server sorted by name, indexed by
            identifier.
        """
        state = self.__state
        options: dict[str, str] = {"": state.translate("new_group.no_game_template")}
        options.update(
            {
                item.template_id: item.name
                for item in sorted(
                    state.game_factory_templates, key=lambda item: item.name.lower()
                )
            }
        )
        return options

    # ------------------------------------------------------------------ #
    # Miscellaneous
    # ------------------------------------------------------------------ #
    async def _refresh(self) -> None:
        """Reloads the data of the server and redraws the window."""
        await guarded(self.__state, self.__state.refresh)
        self.__on_change()
