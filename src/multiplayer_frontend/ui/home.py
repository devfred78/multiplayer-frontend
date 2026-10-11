"""Main area in "Home" mode.

The organisation of this area depends on the access level of the frontend.
While the frontend is not connected to a multiplayer server, the area holds
the connection form and the search for a server on the local network. Once
connected, it shows the name of the server as a title, the buttons creating a
game or a group, the groups, and the games the user created or takes part in.

Clicking a group opens an area below it holding its games, and clicking a
game opens an area below it holding its participants and the actions offered
on it.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import AccessLevel, GameAction, ParticipationRole, UserRole
from ..models import DiscoveredServer, GameSummary, GroupSummary, PlayerRecord
from ..state import ApplicationState
from ..viewmodel import (
    GameActionKind,
    GroupClickBehaviour,
    administered_groups,
    can_administer_group,
    created_games,
    game_actions,
    game_state_label_key,
    group_click_behaviour,
    home_sections,
    participating_games,
    participation_marker_key,
    participation_role_label_key,
)
from .components import (
    ImagePicker,
    ask_password,
    capacity_label,
    confirm,
    game_square,
    group_square,
    guarded,
    message_dialog,
    render_avatar,
)

logger = logging.getLogger(__name__)

# Translation key of the button performing each game action.
ACTION_LABELS: dict[GameActionKind, str] = {
    GameActionKind.PLAY: "game.play",
    GameActionKind.SPECTATE: "game.spectate",
    GameActionKind.MANAGE: "game.manage",
    GameActionKind.LEAVE: "game.leave",
}


class HomeArea:
    """Draws and redraws the main area in "Home" mode."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the area triggered a change.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__show_new_game: bool = False
        self.__show_new_group: bool = False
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
                ui.label(state.server_display_name).classes(
                    "text-2xl font-semibold"
                )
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
                        on_click=self._toggle_new_game,
                    ).props("color=primary")
                if sections.new_group_button:
                    ui.button(
                        state.translate("home.new_group"),
                        icon="create_new_folder",
                        on_click=self._toggle_new_group,
                    ).props("outline")
                ui.button(
                    state.translate("common.refresh"),
                    icon="refresh",
                    on_click=self._refresh,
                ).props("flat")

            if self.__show_new_game:
                self._render_new_game_form()
            if self.__show_new_group:
                self._render_new_group_form()

            if sections.administered_groups:
                self._render_groups(
                    "home.administered_groups",
                    administered_groups(state.groups, state.managed_groups),
                )
            if sections.groups:
                self._render_groups("home.server_groups", state.groups)
            if sections.created_games:
                self._render_games(
                    "home.my_games",
                    created_games(state.games, state.created_game_ids()),
                )
            if sections.participating_games:
                self._render_participations()
            if sections.orphan_games:
                self._render_games(
                    "home.orphan_games",
                    state.orphan_games,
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
            for group in groups:
                with ui.column().classes("gap-2"):
                    with ui.row().classes("gap-3 flex-wrap"):
                        group_square(state, group, self._click_group)
                    if group.group_id in state.open_groups:
                        self._render_group_games(group)

    def _render_group_games(self, group: GroupSummary) -> None:
        """Draws the area holding the games of an opened group.

        Args:
            group (GroupSummary): The opened group.
        """
        state = self.__state
        with ui.column().classes("mf-panel w-full gap-2"):
            ui.label(state.translate("group.opened", name=group.name)).classes(
                "font-medium"
            )
            games = state.games_of_group(group.group_id)
            if not games:
                ui.label(state.translate("home.no_game")).classes(
                    "text-sm text-gray-500"
                )
                return
            with ui.row().classes("gap-3 flex-wrap"):
                for game in games:
                    with ui.column().classes("gap-2"):
                        game_square(state, game, self._click_game)
                        if game.game_id in state.open_games:
                            self._render_game_details(game)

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
            group,
            state.access_level,
            state.managed_groups,
            authorized=state.is_group_authorized(group.group_id),
        )
        if behaviour is GroupClickBehaviour.CHOOSE:
            self._open_group_choice_dialog(group)
            return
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
            state.open_groups.add(group.group_id)
        self.__on_change()

    def _open_group_choice_dialog(self, group: GroupSummary) -> None:
        """Opens the window offering to manage or to join a group.

        Args:
            group (GroupSummary): The clicked group.
        """
        state = self.__state
        with ui.dialog() as dialog, ui.card():
            ui.label(group.name).classes("text-lg font-medium")
            with ui.row().classes("gap-2"):

                def manage() -> None:
                    """Opens the management window of the group."""
                    dialog.close()
                    self._open_group_management(group)

                async def join() -> None:
                    """Opens the area holding the games of the group."""
                    dialog.close()
                    await self._open_group(group, state.group_password(group.group_id))

                ui.button(
                    state.translate("group.manage"), on_click=manage
                ).props("outline")
                ui.button(
                    state.translate("group.join"), on_click=join
                ).props("color=primary")
        dialog.open()

    def _open_group_management(self, group: GroupSummary) -> None:
        """Opens the window used to manage a group.

        Args:
            group (GroupSummary): The group to manage.
        """
        state = self.__state
        candidates = state.user_names()

        with ui.dialog() as dialog, ui.card().classes("w-[30rem]"):
            ui.label(
                state.translate("group.manage_title", name=group.name)
            ).classes("text-lg font-medium")

            ui.input(
                label=state.translate("group.name"), value=group.name
            ).classes("w-full").props("disable").tooltip(
                state.translate("group.rename_unavailable")
            )

            password = ui.input(
                label=state.translate("group.password"), password=True
            ).classes("w-full")
            ui.label(state.translate("group.password_hint")).classes(
                "text-xs text-gray-500"
            )

            ui.label(state.translate("group.illustration")).classes(
                "text-sm text-gray-600"
            )
            illustration = ImagePicker(
                state,
                state.translate("group.illustration"),
                state.assets.illustrations,
                state.config.group_illustration(group.group_id),
            )

            ui.separator()
            ui.label(state.translate("group.ban_user")).classes(
                "text-sm text-gray-600"
            )
            ui.label(state.translate("group.ban_local_only")).classes(
                "text-xs text-gray-500"
            )
            ban_target = ui.select(
                options=candidates,
                label=state.translate("group.ban_user"),
                with_input=True,
            ).classes("w-full")
            banned = state.config.banned_users(group.group_id)
            if banned:
                unban_target = ui.select(
                    options=list(banned),
                    label=state.translate("group.unban_user"),
                ).classes("w-full")
            else:
                unban_target = None
                ui.label(state.translate("group.no_banned_user")).classes(
                    "text-xs text-gray-500"
                )

            async def apply() -> None:
                """Applies the changes made in the window."""
                if password.value:
                    succeeded_password, _ = await guarded(
                        state,
                        lambda: state.set_group_password(
                            group.group_id, password.value
                        ),
                    )
                    if succeeded_password:
                        ui.notify(
                            state.translate("group.password_updated"), type="positive"
                        )
                if illustration.value:
                    state.config.set_group_illustration(
                        group.group_id, illustration.value
                    )
                    ui.notify(state.translate("group.illustration_saved"))
                if ban_target.value:
                    state.config.ban_user(group.group_id, ban_target.value)
                    ui.notify(
                        state.translate("group.banned", username=ban_target.value)
                    )
                if unban_target is not None and unban_target.value:
                    state.config.unban_user(group.group_id, unban_target.value)
                    ui.notify(
                        state.translate("group.unbanned", username=unban_target.value)
                    )
                dialog.close()
                await guarded(state, state.refresh)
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

            with ui.row().classes("justify-between w-full items-center"):
                if state.access_level >= AccessLevel.ADMIN:
                    ui.button(
                        state.translate("group.delete"), on_click=delete
                    ).props("outline color=negative dense")
                with ui.row().classes("gap-2"):
                    if group.requires_password:
                        ui.button(
                            state.translate("group.remove_password"),
                            on_click=remove_password,
                        ).props("flat dense")
                    ui.button(
                        state.translate("common.cancel"), on_click=dialog.close
                    ).props("flat")
                    ui.button(
                        state.translate("common.save"), on_click=apply
                    ).props("color=primary")
        dialog.open()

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
        """Draws a section holding game squares.

        Args:
            title_key (str): The translation key of the title of the section.
            games (list[GameSummary]): The games to draw.
            warn_if_approximate (bool): Whether to warn the user that the
                section may hold games of a group the frontend cannot read.
                Defaults to `False`.
        """
        state = self.__state
        with ui.column().classes("w-full gap-2"):
            ui.label(state.translate(title_key)).classes(
                "text-lg font-medium text-gray-700"
            )
            if warn_if_approximate and not state.orphan_games_exact:
                ui.label(state.translate("home.orphan_games_approximate")).classes(
                    "text-xs text-gray-500"
                )
            if not games:
                ui.label(state.translate("home.no_game")).classes(
                    "text-sm text-gray-500"
                )
                return
            for game in games:
                with ui.column().classes("gap-2"):
                    with ui.row().classes("gap-3 flex-wrap"):
                        game_square(state, game, self._click_game)
                    if game.game_id in state.open_games:
                        self._render_game_details(game)

    def _render_participations(self) -> None:
        """Draws the section holding the games the user takes part in."""
        state = self.__state
        entries = participating_games(
            state.games, state.config.participations(state.username)
        )
        with ui.column().classes("w-full gap-2"):
            ui.label(state.translate("home.participating_games")).classes(
                "text-lg font-medium text-gray-700"
            )
            if not entries:
                ui.label(state.translate("home.no_game")).classes(
                    "text-sm text-gray-500"
                )
                return
            for game, role in entries:
                with ui.column().classes("gap-2"):
                    with ui.row().classes("gap-3 flex-wrap"):
                        game_square(
                            state,
                            game,
                            self._click_game,
                            marker=state.translate(participation_marker_key(role)),
                        )
                    if game.game_id in state.open_games:
                        self._render_game_details(game)

    def _click_game(self, game: GameSummary) -> None:
        """Handles a click on a game square.

        Args:
            game (GameSummary): The clicked game.
        """
        state = self.__state
        if game.game_id in state.open_games:
            state.open_games.discard(game.game_id)
        else:
            state.open_games.add(game.game_id)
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

        with ui.column().classes("mf-panel w-full gap-2"):
            with ui.row().classes("gap-4 items-center"):
                ui.label(
                    f"{state.translate('game.state')}: "
                    f"{state.translate(game_state_label_key(game.state))}"
                )
                ui.label(
                    f"{state.translate('game.participants')}: "
                    f"{capacity_label(game.players_count, game.max_players)} / "
                    f"{capacity_label(game.observers_count, game.max_observers)}"
                ).classes("text-sm text-gray-600")
            if participation is ParticipationRole.PLAYER:
                ui.label(state.translate("game.you_play")).classes("text-sm")
            elif participation is ParticipationRole.OBSERVER:
                ui.label(state.translate("game.you_spectate")).classes("text-sm")

            self._render_participants(game)

            with ui.row().classes("gap-2"):
                for action in actions:
                    ui.button(
                        state.translate(ACTION_LABELS[action]),
                        on_click=lambda _=None, chosen=action, target=game: (
                            self._perform(target, chosen)
                        ),
                    ).props("dense" if action is not GameActionKind.PLAY else "dense color=primary")

    def _render_participants(self, game: GameSummary) -> None:
        """Draws the players and the spectators of a game.

        Args:
            game (GameSummary): The game to describe.
        """
        state = self.__state
        if state.access_level < AccessLevel.ADMIN:
            ui.label(state.translate("game.participants_unavailable")).classes(
                "text-xs text-gray-500"
            )
            return
        participants = state.participants(game.game_id)
        if not participants:
            ui.label(state.translate("game.no_participant")).classes(
                "text-sm text-gray-500"
            )
            return
        with ui.column().classes("gap-1 w-full max-w-xl"):
            for player, role in participants:
                self._render_participant(game, player, role)

    def _render_participant(
        self, game: GameSummary, player: PlayerRecord, role: str
    ) -> None:
        """Draws one participant of a game, with their avatar, role and ban button.

        Args:
            game (GameSummary): The game the participant belongs to.
            player (PlayerRecord): The participant to draw.
            role (str): The role held by the participant in the game.
        """
        state = self.__state
        is_admin = any(
            account.username == player.name and account.role == UserRole.SERVER_ADMIN
            for account in state.users
        )
        is_self = player.name == state.username
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            render_avatar(
                state.assets,
                state.config.account_avatar(player.name) or state.assets.default_avatar,
                size=32,
                is_admin=is_admin,
            )
            ui.label(player.name).classes("grow")
            ui.label(state.translate(participation_role_label_key(role))).classes(
                "text-sm text-gray-600"
            )
            if not is_self:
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
        succeeded, _ = await guarded(
            state,
            lambda: state.join_game(game.game_id, role, password),
            failure_key="game.join_failed",
        )
        if succeeded:
            title_key = (
                "game.simulated_player_title"
                if role is ParticipationRole.PLAYER
                else "game.simulated_spectator_title"
            )
            with layout:
                message_dialog(
                    state,
                    state.translate(title_key),
                    state.translate("game.simulated_body", name=game.name),
                )
        self.__on_change()

    def _open_game_management(self, game: GameSummary) -> None:
        """Opens the window used to manage a game.

        Args:
            game (GameSummary): The game to manage.
        """
        state = self.__state
        participants = state.participants(game.game_id)
        options = {player.player_id: player.name for player, _ in participants}

        with ui.dialog() as dialog, ui.card().classes("w-[30rem]"):
            ui.label(state.translate("game.manage_title", name=game.name)).classes(
                "text-lg font-medium"
            )

            ui.label(state.translate("game.kick")).classes("text-sm text-gray-600")
            target = (
                ui.select(options=options).classes("w-full")
                if options
                else ui.input(label=state.translate("game.kick_target")).classes(
                    "w-full"
                )
            )
            reason = ui.input(label=state.translate("game.kick_reason")).classes(
                "w-full"
            )

            async def kick() -> None:
                """Bans the chosen player or spectator from the game."""
                if not target.value:
                    return
                succeeded, _ = await guarded(
                    state,
                    lambda: state.kick(
                        game.game_id, target.value, reason.value or None
                    ),
                    failure_key="game.kick_failed",
                )
                if succeeded:
                    ui.notify(state.translate("game.kicked"), type="positive")
                    dialog.close()
                    self.__on_change()

            ui.button(state.translate("game.kick"), on_click=kick).props(
                "outline color=negative dense"
            )

            ui.separator()
            with ui.row().classes("gap-2 flex-wrap"):
                for action, label_key in (
                    (GameAction.START, "game.start"),
                    (GameAction.PAUSE, "game.pause"),
                    (GameAction.RESUME, "game.resume"),
                ):
                    ui.button(
                        state.translate(label_key),
                        on_click=lambda _=None, chosen=action: self._control(
                            dialog, game, chosen
                        ),
                    ).props("dense outline")
                ui.button(
                    state.translate("game.stop"),
                    on_click=lambda _=None: self._stop(dialog, game),
                ).props("dense color=negative")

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
    def _toggle_new_game(self) -> None:
        """Shows or hides the area used to create a game.

        Only this area is redrawn: redrawing the whole window would rebuild
        it from scratch and forget that the creation area is shown.
        """
        self.__show_new_game = not self.__show_new_game
        self.render()

    def _toggle_new_group(self) -> None:
        """Shows or hides the area used to create a group.

        Only this area is redrawn: redrawing the whole window would rebuild
        it from scratch and forget that the creation area is shown.
        """
        self.__show_new_group = not self.__show_new_group
        self.render()

    def _render_new_game_form(self) -> None:
        """Draws the area holding the options of a new game."""
        state = self.__state
        orphan_allowed = (
            state.server_config is None or state.server_config.orphan_games_allowed
        )
        options: dict[str, str] = {
            group.group_id: group.name for group in state.groups
        }
        if orphan_allowed:
            options[""] = state.translate("new_game.no_group")

        with ui.column().classes("mf-panel w-full gap-2"):
            ui.label(state.translate("new_game.title")).classes("text-lg font-medium")
            with ui.row().classes("gap-3 flex-wrap items-end"):
                group = ui.select(
                    options=options,
                    value=next(iter(options), ""),
                    label=state.translate("new_game.group"),
                ).classes("w-64")
                name = ui.input(label=state.translate("new_game.name")).classes("w-64")
                password = ui.input(
                    label=(
                        f"{state.translate('new_game.password')} "
                        f"({state.translate('common.optional')})"
                    ),
                    password=True,
                ).classes("w-48")
                max_players = ui.number(
                    label=state.translate("new_game.max_players"),
                    value=4,
                    min=0,
                    format="%d",
                ).classes("w-40")
                max_observers = ui.number(
                    label=state.translate("new_game.max_observers"),
                    value=10,
                    min=0,
                    format="%d",
                ).classes("w-40")
                turn_based = ui.checkbox(state.translate("new_game.turn_based"))
            illustration = ImagePicker(
                state,
                state.translate("new_game.illustration"),
                state.assets.illustrations,
            )

            async def create() -> None:
                """Creates the game with the values of the area."""
                title = (name.value or "").strip()
                if not title:
                    ui.notify(state.translate("new_game.name_required"), type="warning")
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
                succeeded, _ = await guarded(
                    state,
                    lambda: state.create_game(
                        title,
                        group_id=group.value or None,
                        group_password=group_password,
                        password=password.value or None,
                        illustration=illustration.value,
                        max_players=int(max_players.value)
                        if max_players.value
                        else None,
                        max_observers=int(max_observers.value)
                        if max_observers.value
                        else None,
                        turn_based=bool(turn_based.value),
                    ),
                    failure_key="new_game.failed",
                )
                if succeeded:
                    ui.notify(
                        state.translate("new_game.created", name=title),
                        type="positive",
                    )
                    self.__show_new_game = False
                self.__on_change()

            ui.button(
                state.translate("common.create"), on_click=create
            ).props("color=primary")

    def _render_new_group_form(self) -> None:
        """Draws the area holding the options of a new group."""
        state = self.__state
        with ui.column().classes("mf-panel w-full gap-2"):
            ui.label(state.translate("new_group.title")).classes("text-lg font-medium")
            with ui.row().classes("gap-3 flex-wrap items-end"):
                name = ui.input(label=state.translate("new_group.name")).classes(
                    "w-64"
                )
                password = ui.input(
                    label=(
                        f"{state.translate('new_group.password')} "
                        f"({state.translate('common.optional')})"
                    ),
                    password=True,
                ).classes("w-48")
                administrators = ui.select(
                    options=state.user_names(),
                    multiple=True,
                    label=state.translate("new_group.administrators"),
                    value=[state.username] if state.username else [],
                ).classes("w-64").props("use-chips")
            ui.label(state.translate("new_group.administrators_hint")).classes(
                "text-xs text-gray-500"
            )
            illustration = ImagePicker(
                state,
                state.translate("new_group.illustration"),
                state.assets.illustrations,
            )

            async def create() -> None:
                """Creates the group with the values of the area."""
                title = (name.value or "").strip()
                if not title:
                    ui.notify(
                        state.translate("new_group.name_required"), type="warning"
                    )
                    return
                succeeded, group_id = await guarded(
                    state,
                    lambda: state.create_group(
                        title,
                        password=password.value or None,
                        illustration=illustration.value,
                    ),
                    failure_key="new_group.failed",
                )
                if succeeded:
                    ui.notify(
                        state.translate("new_group.created", name=title),
                        type="positive",
                    )
                    chosen = list(administrators.value or [])
                    if group_id and chosen:
                        await guarded(
                            state,
                            lambda: state.assign_group_administrators(
                                group_id, chosen
                            ),
                        )
                    self.__show_new_group = False
                self.__on_change()

            ui.button(
                state.translate("common.create"), on_click=create
            ).props("color=primary")

    # ------------------------------------------------------------------ #
    # Miscellaneous
    # ------------------------------------------------------------------ #
    async def _refresh(self) -> None:
        """Reloads the data of the server and redraws the window."""
        await guarded(self.__state, self.__state.refresh)
        self.__on_change()
