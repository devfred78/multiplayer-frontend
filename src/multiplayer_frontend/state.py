"""State shared by the whole user interface.

`ApplicationState` gathers the objects the interface needs — the stored
characteristics of the frontend, the translated texts, the images and the
session talking to the multiplayer server — and exposes the operations the
interface triggers, such as connecting to a server, logging in, listing the
groups and the games, or creating a game.

Every operation is blocking, exactly like the underlying session, and none of
them touches the graphical toolkit. The interface runs them in a worker thread
and refreshes itself once they return.
"""

import dataclasses
import logging
import socket
import threading
from pathlib import Path
from typing import Any

from . import constants
from .assets import AssetLibrary
from .avatar_upload import (
    UploadedAvatar,
    UserAvatarStore,
    is_uploaded_avatar,
    parse_reference,
)
from .config import DEFAULT_SITE_NAME, FrontendConfig
from .constants import (
    FACTORY_UPDATE_NOTIFICATION,
    GAME_CREATION_FACTORY_UPDATE_NOTIFICATION,
    GAME_DELETED_NOTIFICATION,
    AccessLevel,
    GameAction,
    MainAreaMode,
    ParticipationRole,
    ServerAction,
    TemplateKind,
    UserRole,
)
from .exceptions import ServerCommunicationError
from .i18n import Translator
from .models import (
    DiscoveredServer,
    GameFactory,
    GameSummary,
    GroupGameFactory,
    GroupSummary,
    OptionDefinition,
    OptionValue,
    PlayerRecord,
    PlayerTemplate,
    ServerConfig,
    ServerInfo,
    TemplateSummary,
    UserAccount,
)
from .session import FrontendSession
from .site_icon import SiteIconStore, preset_reference
from .viewmodel import show_finished_games_switch, visible_groups

logger = logging.getLogger(__name__)

# Icon selected when the preferences do not name one.
DEFAULT_SITE_ICON_REFERENCE = preset_reference("dice")


class ApplicationState:
    """Holds and updates everything the user interface displays.

    Attributes:
        config (FrontendConfig): The stored characteristics of the frontend.
        translator (Translator): The provider of the localised texts.
        assets (AssetLibrary): The available avatars and illustrations.
        avatar_store (UserAvatarStore): The images uploaded by the users.
        site_icon_store (SiteIconStore): The personal icon of the site.
        session (FrontendSession): The dialogue with the multiplayer server.
        mode (MainAreaMode): The mode currently selected in the menu area.
        groups (list[GroupSummary]): The groups published by the server.
        games (list[GameSummary]): Every game published by the server.
        games_by_group (dict[str, list[GameSummary]]): The games of each group
            the frontend was able to list.
        orphan_games (list[GameSummary]): The games belonging to no known
            group.
        server_info (ServerInfo | None): The status of the server, when the
            access level allows reading it.
        server_config (ServerConfig | None): The configuration of the server,
            when the access level allows reading it.
        connected_users (int | None): The number of users connected to the
            server, when the access level allows reading it.
        open_groups (set[str]): The identifiers of the groups whose games are
            displayed.
        open_games (set[str]): The identifiers of the games whose details are
            displayed.
        factory_templates (list[TemplateSummary]): The player creation
            templates published by the server, when it offers them.
        factory_revision (int): A counter increased each time the server
            announces that the values taken in a game changed, so that an
            open player creation form knows when to update its choices.
        game_factory_templates (list[TemplateSummary]): The game creation
            templates published by the server, when it offers them.
        group_factory_revision (int): A counter increased each time the
            server announces that the values taken by the games of a group
            changed, so that an open game creation form knows when to update
            its choices.
    """

    def __init__(
        self,
        config: FrontendConfig | None = None,
        translator: Translator | None = None,
        assets: AssetLibrary | None = None,
        session: FrontendSession | None = None,
    ):
        """Initializes the state, loading the stored characteristics.

        Args:
            config (FrontendConfig | None): The stored characteristics. When
                `None`, they are loaded from the default location. Defaults to
                `None`.
            translator (Translator | None): The provider of the localised
                texts. When `None`, one is built for the stored language.
                Defaults to `None`.
            assets (AssetLibrary | None): The image library. When `None`, one
                is built for the default images directory. Defaults to `None`.
            session (FrontendSession | None): The dialogue with the server.
                When `None`, an empty session is created. Defaults to `None`.

        Raises:
            ConfigurationError: If the stored characteristics or the English
                language catalogue cannot be loaded.
        """
        self.config: FrontendConfig = (
            config if config is not None else FrontendConfig()
        )
        self.translator: Translator = (
            translator if translator is not None else Translator(self.config.language)
        )
        self.assets: AssetLibrary = assets if assets is not None else AssetLibrary()
        self.avatar_store: UserAvatarStore = UserAvatarStore(self.assets.root)
        self.site_icon_store: SiteIconStore = SiteIconStore(self.assets.root)
        self.session: FrontendSession = (
            session if session is not None else FrontendSession()
        )
        self.mode: MainAreaMode = MainAreaMode.HOME
        self.groups: list[GroupSummary] = []
        self.games: list[GameSummary] = []
        self.games_by_group: dict[str, list[GameSummary]] = {}
        self.orphan_games: list[GameSummary] = []
        self.orphan_games_exact: bool = True
        self.server_info: ServerInfo | None = None
        self.server_config: ServerConfig | None = None
        self.connected_users: int | None = None
        self.users: list[UserAccount] = []
        self.players: list[PlayerRecord] = []
        self.open_groups: set[str] = set()
        self.orphan_games_expanded: bool = False
        self.open_games: set[str] = set()
        self.__guest_games: set[str] = set()
        self.factory_templates: list[TemplateSummary] = []
        self.factory_revision: int = 0
        self.game_factory_templates: list[TemplateSummary] = []
        self.group_factory_revision: int = 0
        # Counter increased each time the frontend starts using the data of
        # another server profile. Every open page compares it with the value
        # it noted, and reloads itself when they differ.
        self.profile_revision: int = 0
        self.__connected_profile: str | None = None
        # Serializes the connections, which replace the data every page shows.
        self.__switch_lock: threading.RLock = threading.RLock()
        self.__switching: bool = False
        # The browser pages currently open, which all share this state.
        self.__pages: set[str] = set()
        # Values taken by the games of the groups whose game creation form was
        # read, indexed by group then by option identifier.
        self.__group_factory_exclusions: dict[
            str, dict[str, tuple[OptionValue, ...]]
        ] = {}
        self.__group_passwords: dict[str, str] = {}
        # Participants of the opened games, read for a client below the ADMIN
        # level; `None` when the server does not let the frontend see them.
        self.__game_participants: dict[str, list[tuple[PlayerRecord, str]] | None] = {}
        # Values taken in the games whose player creation form was read,
        # indexed by game then by option identifier.
        self.__factory_exclusions: dict[str, dict[str, tuple[OptionValue, ...]]] = {}

    # ------------------------------------------------------------------ #
    # Shorthands
    # ------------------------------------------------------------------ #
    def translate(self, key: str, **arguments: Any) -> str:
        """Returns a localised text.

        Args:
            key (str): The key of the text to return.
            **arguments: The values to substitute in the text.

        Returns:
            str: The localised text.
        """
        return self.translator.translate(key, **arguments)

    @property
    def access_level(self) -> AccessLevel:
        """The current access level of the frontend.

        Returns:
            AccessLevel: The level granted by the server.
        """
        return self.session.access_level

    @property
    def username(self) -> str | None:
        """The name of the authenticated user.

        Returns:
            str | None: The account name, or `None` when no user is
            authenticated.
        """
        return self.session.username

    @property
    def role(self) -> UserRole | None:
        """The role of the authenticated user.

        Returns:
            UserRole | None: The role, or `None` when no user is
            authenticated.
        """
        return self.session.role

    @property
    def managed_groups(self) -> tuple[str, ...]:
        """The groups assigned to the authenticated user.

        The authentication response does not carry the administered groups,
        but every client may now list all the accounts with those groups.

        Returns:
            tuple[str, ...]: The identifiers of the administered groups.
        """
        user = self.session.user
        if user is None:
            return ()
        for account in self.users:
            if account.username == user.username:
                return account.managed_groups
        return user.managed_groups

    @property
    def is_connected(self) -> bool:
        """Whether the frontend is connected to a multiplayer server.

        Returns:
            bool: `True` when a connection is open.
        """
        return self.session.is_connected

    @property
    def finished_games_switch_visible(self) -> bool:
        """Whether the switch showing the finished games is displayed.

        Returns:
            bool: `True` for an authenticated user connected to a server.
        """
        return show_finished_games_switch(self.is_connected, self.access_level)

    @property
    def show_finished_games(self) -> bool:
        """Whether to show finished games in the orphan section."""
        return self.shows_finished_games_in(None)

    def shows_finished_games_in(self, group_id: str | None) -> bool:
        """Return the authenticated account's choice for this section."""
        return self.finished_games_switch_visible and self.config.account_show_finished_games(
            self.username, group_id
        )

    def set_show_finished_games(self, show: bool, group_id: str | None = None) -> None:
        """Change only the selected section, defaulting to orphan games."""
        if self.finished_games_switch_visible:
            self.config.set_account_show_finished_games(self.username, show, group_id)

    @property
    def supports_player_factory(self) -> bool:
        """Whether the server offers the player creation templates.

        Returns:
            bool: `True` when the server announced the `player_factory`
            protocol feature.
        """
        return self.session.supports_player_factory

    @property
    def supports_game_factory(self) -> bool:
        """Whether the server offers the game creation templates.

        Returns:
            bool: `True` when the server announced the `game_factory`
            protocol feature.
        """
        return self.session.supports_game_factory

    def supports_templates(self, kind: TemplateKind) -> bool:
        """Whether the server offers a kind of creation templates.

        Args:
            kind (TemplateKind): The kind of templates.

        Returns:
            bool: `True` when the server announced the matching feature.
        """
        if kind is TemplateKind.GAME:
            return self.supports_game_factory
        return self.supports_player_factory

    def templates(self, kind: TemplateKind) -> list[TemplateSummary]:
        """Returns the creation templates of a kind published by the server.

        Args:
            kind (TemplateKind): The kind of templates.

        Returns:
            list[TemplateSummary]: The cached templates of that kind.
        """
        if kind is TemplateKind.GAME:
            return self.game_factory_templates
        return self.factory_templates

    def template_name(self, kind: TemplateKind, template_id: str | None) -> str | None:
        """Returns the name of a creation template, when it is still known.

        Args:
            kind (TemplateKind): The kind of the template.
            template_id (str | None): The identifier of the template.

        Returns:
            str | None: The name of the template, or `None` when the
            identifier is empty or the template is no longer published.
        """
        if not template_id:
            return None
        for template in self.templates(kind):
            if template.template_id == template_id:
                return template.name
        return None

    @property
    def server_display_name(self) -> str:
        """The name to display for the server the frontend talks to.

        The protocol only exposes the name of the server to an administrator,
        so the name advertised on the local network, then the name stored in
        the configuration file, are used as fallbacks.

        Returns:
            str: The name of the server, or its address when no name is known.
        """
        if self.server_info is not None and self.server_info.name:
            return self.server_info.name
        if self.session.server_name:
            return self.session.server_name
        stored = self.config.server.get("name")
        if isinstance(stored, str) and stored:
            return stored
        return f"{self.session.host}:{self.session.port}"

    @property
    def default_site_name(self) -> str:
        """The name used in the browser when no name is configured.

        It is the name of the connected multiplayer server, or `frontend`
        when there is no connection.

        Returns:
            str: The automatic name of the site.
        """
        if self.is_connected:
            return self.server_display_name
        return DEFAULT_SITE_NAME

    @property
    def site_name(self) -> str:
        """The name shown on the home page and in the browser tab.

        The name configured in the frontend preferences takes precedence.
        When it is empty, the name of the connected multiplayer server is
        used, and `frontend` when the frontend is disconnected.

        Returns:
            str: The effective name of the site.
        """
        return self.config.site_name or self.default_site_name

    @property
    def site_icon_file(self) -> Path | None:
        """The local file of the icon shown in the browser, when it exists.

        Returns:
            Path | None: The file of the configured icon, or of the default
            dice icon, or `None` when no icon file is available.
        """
        reference = self.config.site_icon or DEFAULT_SITE_ICON_REFERENCE
        return self.assets.site_icon_file(reference)

    @property
    def site_icon_url(self) -> str | None:
        """The versioned URL of the icon shown in the browser.

        Returns:
            str | None: The URL of the configured icon, or of the default
            dice icon, or `None` when no icon file is available.
        """
        reference = self.config.site_icon or DEFAULT_SITE_ICON_REFERENCE
        return self.assets.site_icon_url(reference)

    def set_site_icon(
        self, reference: str, upload: UploadedAvatar | None = None
    ) -> None:
        """Stores the icon chosen in the frontend settings.

        A personal icon is written to the images directory before its
        reference is saved. Selecting another icon removes the previous
        personal image, unless another profile still uses it, so only the
        copies in use are kept on disk. The icon belongs to the profile of the
        server in use.

        Args:
            reference (str): The reference of the selected icon, or an empty
                string for the default icon.
            upload (UploadedAvatar | None): The cropped personal icon, when
                one was just uploaded. Defaults to `None`.
        """
        previous = self.config.site_icon
        profile_id = self.config.active_profile_id
        shared = bool(previous) and self.config.site_icon_used_elsewhere(
            previous, profile_id
        )
        if upload is not None:
            reference = self.site_icon_store.store(
                upload,
                previous,
                self.config.max_avatar_file_size,
                profile_id,
                keep_previous=shared,
            )
        self.config.site_icon = reference
        if reference != previous and not shared:
            self.site_icon_store.delete(previous)

    @property
    def avatar(self) -> str | None:
        """The avatar chosen by the current user.

        Returns:
            str | None: The file name of the avatar, or `None` when none is
            available.
        """
        return self.config.account_avatar(self.username) or self.assets.default_avatar

    def _apply_avatar(
        self,
        username: str | None,
        avatar: str | None,
        upload: UploadedAvatar | None = None,
    ) -> None:
        """Stores the avatar chosen for an account.

        An uploaded image is written under the UUID of the account and
        replaces the file previously stored for it. When the account goes back
        to a catalog avatar, its uploaded image is removed as well, so that no
        unused file is left on the disk.

        Args:
            username (str | None): The account concerned.
            avatar (str | None): The avatar value chosen in the interface. It
                is ignored when an image was uploaded.
            upload (UploadedAvatar | None): The image uploaded for the
                account, when one was selected. Defaults to `None`.

        Raises:
            AvatarUploadError: If the uploaded image is invalid or cannot be
                written.
        """
        previous = self.config.account_avatar(username)
        if upload is not None:
            avatar = self.avatar_store.store(
                upload,
                self.config.account_uuid(username),
                previous,
                self.config.max_avatar_file_size,
            )
        elif is_uploaded_avatar(avatar) and avatar != previous:
            parsed = parse_reference(avatar)
            owner = parsed[0] if parsed is not None else None
            path = self.avatar_store.path(avatar)
            if owner is not None and path is not None:
                # An image inherited from another account, typically the guest
                # creating their own account, must belong to the new account.
                content_type = (
                    "image/jpeg" if path.suffix == ".jpg" else "image/png"
                )
                copied = UploadedAvatar(
                    path.name, content_type, path.read_bytes()
                )
                avatar = self.avatar_store.store(
                    copied,
                    self.config.account_uuid(username),
                    previous,
                    self.config.max_avatar_file_size,
                )
        elif avatar is not None and is_uploaded_avatar(previous):
            self.avatar_store.delete(previous)
        if avatar:
            self.config.set_account_avatar(username, avatar)

    def group_password(self, group_id: str) -> str | None:
        """Returns the password already accepted for a group.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            str | None: The password accepted during this session, or `None`
            when none was needed or accepted yet.
        """
        return self.__group_passwords.get(group_id)

    def is_group_authorized(self, group_id: str) -> bool:
        """Whether the frontend may already read the games of a group.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            bool: `True` when the group is not protected or its password was
            already accepted.
        """
        return group_id in self.games_by_group

    # ------------------------------------------------------------------ #
    # Language
    # ------------------------------------------------------------------ #
    def set_language(self, code: str) -> None:
        """Selects the language of the user interface.

        The choice is stored both as the current language and as the language
        of the current user, so that it is restored on the next connection.

        Args:
            code (str): The language code to select.

        Raises:
            ValueError: If the language is not one of the available languages.
        """
        self.config.set_account_language(self.username, code)
        self.translator.language = code

    # ------------------------------------------------------------------ #
    # Connection
    # ------------------------------------------------------------------ #
    def connect(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool = False,
        password: str | None = None,
        name: str = "",
    ) -> None:
        """Connects the frontend to a multiplayer server and loads its data.

        A successful connection is stored in the configuration file so that
        the frontend reconnects to the same server when it restarts. When the
        name of the server is not known, it is asked through a short discovery
        request, since the protocol only reveals it to an administrator.

        The configuration, the accounts, the groups and the games stored by
        the frontend belong to a server profile. The profile is recognised by
        the permanent identifier of the server, so that it is found again
        whatever the address used to reach the server; a profile is created
        the first time a server is used.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether to secure the connection with TLS 1.3.
                Defaults to `False`.
            password (str | None): The server password, when required.
                Defaults to `None`.
            name (str): The name advertised by the server, when known.
                Defaults to `""`.

        Raises:
            ValueError: If the address or the port is invalid.
            ServerCommunicationError: If the connection fails.
        """
        with self.__switch_lock:
            self.__switching = True
            try:
                self._connect(
                    host, port, use_tls=use_tls, password=password, name=name
                )
            finally:
                self.__switching = False

    def _connect(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool,
        password: str | None,
        name: str,
    ) -> None:
        """Connects to a server, selects its profile and loads its data.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether to secure the connection with TLS 1.3.
            password (str | None): The server password, when required.
            name (str): The name advertised by the server, when known.

        Raises:
            ValueError: If the address or the port is invalid.
            ServerCommunicationError: If the connection fails.
        """
        # The data of the previous server must never remain visible: the
        # session drops the former connection before opening the new one, so
        # the data read from it are forgotten at once, even if the new
        # connection fails.
        self._clear_server_data()
        self.session.connect(host, port, use_tls=use_tls, password=password, name=name)
        if not name:
            name = self._discovered_name(host, port)
            if name:
                self.session.server_name = name
        self._select_profile(host, port, use_tls=use_tls, name=name, password=password)
        if self.config.active_profile_id != self.__connected_profile:
            self.__connected_profile = self.config.active_profile_id
            self.profile_revision += 1
        self.config.remember_server(
            host, port, use_tls=use_tls, name=name, password=password
        )
        self.refresh()

    @property
    def switching(self) -> bool:
        """Whether a connection to a server is being established.

        While it is `True`, the data shown by the pages are being replaced, so
        they must neither refresh nor redraw themselves.

        Returns:
            bool: `True` during `connect` and `switch_profile`.
        """
        return self.__switching

    def page_opened(self, page_id: str) -> None:
        """Records that a browser page now displays this state.

        Args:
            page_id (str): The identifier of the page.
        """
        self.__pages.add(page_id)

    def page_closed(self, page_id: str) -> None:
        """Records that a browser page was closed.

        Args:
            page_id (str): The identifier of the page.
        """
        self.__pages.discard(page_id)

    def other_pages(self, page_id: str) -> int:
        """Counts the pages, other than one, that share this state.

        Changing the server concerns all of them, since the frontend has a
        single connection.

        Args:
            page_id (str): The identifier of the page asking.

        Returns:
            int: The number of other open pages.
        """
        return len(self.__pages - {page_id})

    def switch_profile(self, profile_id: str) -> None:
        """Connects the frontend to the server of a known profile.

        The connection, the accounts, the groups and the games of the current
        server are dropped, then those of the profile are used. The profile
        stores the address and the server password, so nothing has to be typed
        again. The pages that share this state reload themselves.

        Args:
            profile_id (str): The identifier of the profile to use.

        Raises:
            ValueError: If there is no such profile.
            ServerCommunicationError: If the server cannot be reached.
        """
        profile = self.config.profile(profile_id)
        stored = self.config.profile_server(profile_id)
        password = stored.get("password")
        self.connect(
            profile.host,
            profile.port,
            use_tls=profile.use_tls,
            password=password if isinstance(password, str) else None,
            name=profile.name,
        )

    def rename_profile(self, profile_id: str, label: str) -> None:
        """Changes the name shown for a server profile.

        Args:
            profile_id (str): The identifier of the profile.
            label (str): The new name. An empty string restores the name of
                the server.

        Raises:
            ValueError: If there is no such profile.
        """
        self.config.rename_profile(profile_id, label)

    def delete_profile(self, profile_id: str, *, delete_data: bool = True) -> None:
        """Forgets a server profile and, by default, what is stored for it.

        The data of the multiplayer server itself are not affected. The
        uploaded avatars of the accounts of the profile, and its personal site
        icon, are deleted with it.

        Args:
            profile_id (str): The identifier of the profile.
            delete_data (bool): Whether to delete the accounts, groups, games
                and avatars stored for the profile. Defaults to `True`.

        Raises:
            ValueError: If there is no such profile, or if it is the one in
                use.
        """
        identifiers = (
            self.config.profile_account_uuids(profile_id) if delete_data else ()
        )
        icon = ""
        if delete_data:
            icon = str(self.config.profile_settings(profile_id).get("site_icon") or "")
            if self.config.site_icon_used_elsewhere(icon, profile_id):
                icon = ""
        self.config.delete_profile(profile_id, delete_data=delete_data)
        for identifier in identifiers:
            self.avatar_store.delete_user(identifier)
        self.site_icon_store.delete(icon)

    def _select_profile(
        self,
        host: str,
        port: int,
        *,
        use_tls: bool,
        name: str,
        password: str | None,
    ) -> None:
        """Activates the profile of the server the session is connected to.

        The profile is looked for by the permanent identifier of the server
        first. Failing that, a profile of the same address which does not
        belong to any identified server yet is taken over, which is how the
        data stored before the identifiers existed are kept. A server which
        announces no identifier is recognised by its address only. Otherwise,
        a profile is created, unless the active one has never been used, in
        which case it is taken over.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.
            use_tls (bool): Whether the connection is secured with TLS 1.3.
            name (str): The name of the server, when known.
            password (str | None): The server password, when required.
        """
        config = self.config
        instance_id = self.session.server_instance_id
        profile = config.profile_by_instance_id(instance_id) if instance_id else None
        if profile is None:
            profile = config.profile_by_address(
                host, port, unbound_only=instance_id is not None
            )
        if profile is None and config.active_profile_is_pristine:
            profile = config.active_profile
        if profile is None:
            profile = config.create_profile(
                host,
                port,
                use_tls=use_tls,
                name=name,
                password=password,
                instance_id=instance_id,
            )
        elif instance_id is not None and profile.instance_id is None:
            config.bind_profile(profile.id, instance_id)
        config.activate_profile(profile.id)

    def _discovered_name(self, host: str, port: int) -> str:
        """Asks its name to a server through a discovery request.

        Args:
            host (str): The address of the server.
            port (int): The TCP port of the server.

        Returns:
            str: The name advertised by the server, or `""` when it does not
            answer, for example because it is not discoverable.
        """
        timeout = constants.SERVER_NAME_DISCOVERY_TIMEOUT
        if timeout <= 0:
            return ""
        address = self._resolved(host)
        for server in self.session.discover(timeout=0, step_timeout=timeout):
            if port not in (server.port, server.unencrypted_port):
                continue
            if server.name and self._resolved(server.host) == address:
                return server.name
        logger.debug("The server %s:%s did not advertise its name.", host, port)
        return ""

    @staticmethod
    def _resolved(host: str) -> str:
        """Returns the IP address of a host, to compare two server addresses.

        Args:
            host (str): A host name or an IP address.

        Returns:
            str: The IPv4 address of the host, or the host itself when it
            cannot be resolved.
        """
        try:
            return socket.gethostbyname(host)
        except OSError:
            return host

    def reconnect_last_server(self) -> bool:
        """Connects the frontend to the last server it was connected to.

        This is called when the frontend starts, so that the user does not
        have to fill the connection form again.

        Returns:
            bool: `True` when the connection succeeded, `False` when no
            server is stored or the stored server could not be reached.
        """
        stored = self.config.server
        host = stored.get("host")
        port = stored.get("port")
        if not isinstance(host, str) or not host or not isinstance(port, int):
            return False
        password = stored.get("password")
        try:
            self.connect(
                host,
                port,
                use_tls=bool(stored.get("use_tls", False)),
                password=password if isinstance(password, str) else None,
                name=stored.get("name") if isinstance(stored.get("name"), str) else "",
            )
        except (ValueError, ServerCommunicationError) as exc:
            logger.info("The stored server %s:%s is not reachable: %s", host, port, exc)
            return False
        else:
            return True

    def disconnect(self) -> None:
        """Disconnects the frontend from the multiplayer server."""
        self.session.disconnect()
        self._clear_server_data()

    def _clear_server_data(self) -> None:
        """Forgets every piece of data read from the multiplayer server."""
        self.groups = []
        self.games = []
        self.games_by_group = {}
        self.orphan_games = []
        self.orphan_games_exact = True
        self.server_info = None
        self.server_config = None
        self.connected_users = None
        self.users = []
        self.players = []
        self.open_groups = set()
        self.open_games = set()
        self.__guest_games.clear()
        self.factory_templates = []
        self.game_factory_templates = []
        self.__group_passwords = {}
        self.__game_participants = {}
        self.__factory_exclusions = {}
        self.__group_factory_exclusions = {}
        self.orphan_games_expanded = False
        # The revisions only increase, so that a page which noted a revision
        # of the previous server redraws whatever the new one is.
        self.factory_revision += 1
        self.group_factory_revision += 1
        self.mode = MainAreaMode.HOME

    def discover(self) -> list[DiscoveredServer]:
        """Searches for multiplayer servers on the local network.

        Returns:
            list[DiscoveredServer]: The servers found, possibly empty.
        """
        return self.session.discover()

    # ------------------------------------------------------------------ #
    # Authentication
    # ------------------------------------------------------------------ #
    def login(self, username: str, password: str) -> None:
        """Authenticates a user and reloads the data of the server.

        The language stored for the account becomes the language of the
        interface, as required by the specifications.

        Args:
            username (str): The name of the account.
            password (str): The password of the account.

        Raises:
            ValueError: If the name or the password is empty.
            ServerCommunicationError: If the credentials are refused.
        """
        self.session.login(username, password)
        language = self.config.account_language(username)
        if language is not None:
            self.config.language = language
            self.translator.language = language
        self.refresh()

    def logout(self) -> None:
        """Ends the authenticated session and reloads the data of the server.

        Raises:
            ServerCommunicationError: If the server refuses the request.
        """
        self.session.logout()
        self.refresh()

    def create_account(
        self,
        username: str,
        password: str,
        *,
        email: str | None = None,
        language: str | None = None,
        avatar: str | None = None,
        avatar_upload: UploadedAvatar | None = None,
        role: UserRole | None = None,
    ) -> str:
        """Creates a user account and stores its interface customisations.

        The account itself is managed by the multiplayer server; only the
        language and the avatar are stored by the frontend. The language of
        the account does not change the language of the interface, since the
        account is not logged in by its creation.

        Args:
            username (str): The name of the account to create.
            password (str): The password of the account to create.
            email (str | None): The email address of the account. Defaults to
                `None`.
            language (str | None): The language chosen for the account.
                Defaults to `None`.
            avatar (str | None): The avatar chosen for the account. Defaults
                to `None`.
            avatar_upload (UploadedAvatar | None): An image uploaded as the
                avatar of the account, when one was selected. It takes
                precedence over `avatar`. Defaults to `None`.
            role (UserRole | None): The role of the account, which only a
                server administrator may choose. When `None`, the server
                applies the `PLAYER` role. Defaults to `None`.

        Returns:
            str: The name of the created account.

        Raises:
            ValueError: If the name or the password is empty.
            ServerCommunicationError: If the server refuses the creation.
        """
        created = self.session.create_account(
            username, password, email=email or None, role=role
        )
        if email:
            self.config.set_account_email(created, email)
        if language:
            self.config.set_account_language(created, language, select=False)
        self._apply_avatar(created, avatar, avatar_upload)
        if self.access_level >= AccessLevel.ADMIN:
            # The administrator sees the list of every account: show the new one.
            self._refresh_accounts()
        return created

    def update_profile(
        self,
        *,
        password: str | None = None,
        email: str | None = None,
        language: str | None = None,
        avatar: str | None = None,
        avatar_upload: UploadedAvatar | None = None,
    ) -> None:
        """Updates the profile of the authenticated user.

        The password and the email address are sent to the multiplayer
        server; the language and the avatar are stored by the frontend.

        Args:
            password (str | None): The new password. Defaults to `None`.
            email (str | None): The new email address. Defaults to `None`.
            language (str | None): The new language. Defaults to `None`.
            avatar (str | None): The new avatar. Defaults to `None`.
            avatar_upload (UploadedAvatar | None): An image uploaded as the
                new avatar, when one was selected. It takes precedence over
                `avatar`. Defaults to `None`.

        Raises:
            ServerCommunicationError: If the server refuses the update.
            AvatarUploadError: If the uploaded image is invalid or cannot be
                written.
        """
        if password or email is not None:
            self.session.update_profile(password=password or None, email=email)
            if email is not None:
                self.config.set_account_email(self.username, email)
        if language:
            self.set_language(language)
        self._apply_avatar(self.username, avatar, avatar_upload)

    def update_account(
        self,
        username: str,
        *,
        password: str | None = None,
        email: str | None = None,
        role: UserRole | None = None,
        language: str | None = None,
        avatar: str | None = None,
        avatar_upload: UploadedAvatar | None = None,
    ) -> None:
        """Updates any account, on behalf of a server administrator.

        The password, email and role are sent to the multiplayer server; the
        language and the avatar are stored by the frontend. The protocol
        offers no way to rename an account.

        Args:
            username (str): The account to update.
            password (str | None): The new password. Defaults to `None`,
                which keeps the current one.
            email (str | None): New address, or None to keep the current one.
            role (UserRole | None): The new role. Defaults to `None`, which
                keeps the current one.
            language (str | None): The new language. Defaults to `None`.
            avatar (str | None): The new avatar. Defaults to `None`.
            avatar_upload (UploadedAvatar | None): An image uploaded as the
                new avatar, when one was selected. It takes precedence over
                `avatar`. Defaults to `None`.

        Raises:
            ValueError: If the administrator tries to change their own role,
                which could leave the server without any administrator.
            ServerCommunicationError: If the server refuses the update.
            AvatarUploadError: If the uploaded image is invalid or cannot be
                written.
        """
        if role is not None and username == self.username and role != self.role:
            raise ValueError("A server administrator cannot change their own role.")
        if password or email is not None or role is not None:
            self.session.update_profile(
                username=username, password=password or None, email=email, role=role
            )
            if email is not None:
                self.config.set_account_email(username, email)
        if language:
            if username == self.username:
                self.set_language(language)
            else:
                self.config.set_account_language(username, language, select=False)
        self._apply_avatar(username, avatar, avatar_upload)
        self._refresh_accounts()

    def delete_account(self, username: str) -> None:
        """Deletes an account, on behalf of a server administrator.

        The customisations stored by the frontend for the account are
        forgotten together with it.

        Args:
            username (str): The account to delete.

        Raises:
            ValueError: If the account name is empty.
            ServerCommunicationError: If the server refuses the deletion, for
                example when the administrator tries to delete their own
                account.
        """
        self.session.delete_account(username)
        section = self.config.data.get("accounts", {})
        details = section.get(username) if isinstance(section, dict) else None
        identifier = details.get("uuid") if isinstance(details, dict) else None
        if isinstance(identifier, str):
            self.avatar_store.delete_user(identifier)
        self.config.forget_account(username)
        self._refresh_accounts()

    # ------------------------------------------------------------------ #
    # Reading the data of the server
    # ------------------------------------------------------------------ #
    def refresh(self) -> None:
        """Reloads from the multiplayer server everything the interface shows.

        Failures are logged and leave the previous data in place instead of
        raising, so that a transient error does not empty the interface.
        """
        if not self.is_connected:
            self._clear_server_data()
            return

        self._refresh_server_state()
        self._refresh_accounts()
        if self.access_level < AccessLevel.ADMIN:
            self.mode = MainAreaMode.HOME
        self._refresh_groups()
        self._refresh_games()
        self._refresh_participants()
        self._synchronize_participations()
        self._refresh_factory_templates()

    def _refresh_factory_templates(self) -> None:
        """Reloads the player and game creation templates published by the server.

        The player creation templates are offered when a game is created, the
        game creation templates when a group is created or managed, and both
        are managed by a server administrator, so they are cached here
        instead of being requested from the drawing code.
        """
        if not self.supports_player_factory:
            self.factory_templates = []
        else:
            try:
                self.factory_templates = self.session.list_factory_templates()
            except ServerCommunicationError as exc:
                logger.info(
                    "The player creation templates could not be listed: %s", exc
                )
        if not self.supports_game_factory:
            self.game_factory_templates = []
            return
        try:
            self.game_factory_templates = self.session.list_factory_templates(
                kind=TemplateKind.GAME
            )
        except ServerCommunicationError as exc:
            logger.info("The game creation templates could not be listed: %s", exc)

    def _synchronize_participations(self) -> None:
        """Aligns the games of the session players with the known participants.

        A player of the session takes part in a single game. The participants
        published by the server reveal the games of the players attached at
        the login, joined during a former connection, and the games a player
        no longer takes part in, for example after a ban: the session is told
        about both, so that each game can be left and each player is only
        used for one game.
        """
        for game in self.games:
            self._synchronize_participation(game.game_id)

    def _synchronize_participation(self, game_id: str) -> None:
        """Aligns the participation of the session in a game with the server.

        Args:
            game_id (str): The identifier of the game.
        """
        own = set(self.session.player_ids)
        participants = self.participants(game_id)
        if not own or participants is None:
            return
        found = self._own_participation(participants, own)
        if found is not None:
            self.session.remember_participation(game_id, *found)
        elif self.session.player_of_game(game_id) is not None:
            self.session.forget_participation(game_id)

    @staticmethod
    def _own_participation(
        participants: list[tuple[PlayerRecord, str]], own: set[str]
    ) -> tuple[str, ParticipationRole] | None:
        """Finds a player of the session among the participants of a game.

        Args:
            participants (list[tuple[PlayerRecord, str]]): The participants of
                the game, with their role.
            own (set[str]): The identifiers of the players of the session.

        Returns:
            tuple[str, ParticipationRole] | None: The player of the session
            and its role, or `None` when no player of the session takes part
            in the game.
        """
        for player, role in participants:
            if player.player_id not in own:
                continue
            try:
                return player.player_id, ParticipationRole(role)
            except ValueError:
                logger.debug("Unknown participation role '%s'.", role)
        return None

    def _refresh_server_state(self) -> None:
        """Reloads the status and the configuration of the server."""
        if self.access_level >= AccessLevel.ADMIN:
            try:
                self.server_info = self.session.server_info()
                self.server_config = self.session.get_server_config()
            except ServerCommunicationError as exc:
                logger.warning("The server status could not be read: %s", exc)
            else:
                self.connected_users = self.server_info.connected_clients
                if self.server_info.name:
                    self.config.update_server_name(self.server_info.name)
            return

        self.connected_users = None

    def _refresh_accounts(self) -> None:
        """Reloads the user accounts and the players known by the server.

        The interface reads those lists while it draws itself, so they are
        cached here instead of being requested from the drawing code. Every
        client may read all the accounts, including their role and the groups
        they administer. The number of connected users comes from the list of
        connected users when the server status is not available.
        """
        self.users = []
        self.players = []
        try:
            self.users = self.session.list_all_users()
        except ServerCommunicationError as exc:
            logger.info("The accounts could not be listed: %s", exc)
        if self.access_level >= AccessLevel.ADMIN:
            try:
                self.players = self.session.list_all_players()
            except ServerCommunicationError as exc:
                logger.info("The players could not be listed: %s", exc)
        elif self.access_level >= AccessLevel.PLAYER:
            try:
                self.connected_users = len(self.session.list_users())
            except ServerCommunicationError as exc:
                logger.info("The connected users could not be listed: %s", exc)

    def _refresh_groups(self) -> None:
        """Reloads the groups published by the server."""
        try:
            groups = self.session.list_groups()
        except ServerCommunicationError as exc:
            logger.warning("The groups could not be listed: %s", exc)
            return
        bans = {
            group.group_id: self.config.banned_users(group.group_id) for group in groups
        }
        self.groups = visible_groups(groups, self.username, bans)

    def _refresh_games(self) -> None:
        """Reloads the games published by the server, group by group.

        A server restored from its persistence file may list stale copies of
        the games of a group, whose players, spectators and state never
        change. The summary found in the list of every game is therefore
        preferred to the one found in the list of a group.
        """
        try:
            self.games = self.session.list_games()
        except ServerCommunicationError as exc:
            logger.warning("The games could not be listed: %s", exc)
            return

        latest = {game.game_id: game for game in self.games}
        listed: dict[str, list[GameSummary]] = {}
        grouped_identifiers: set[str] = set()
        exact = True
        for group in self.groups:
            password = self.__group_passwords.get(group.group_id)
            readable = not group.requires_password or password is not None
            if not readable and not self._administers(group.group_id):
                exact = exact and group.games_count == 0
                continue
            try:
                games = self.session.list_games(group.group_id, password)
            except ServerCommunicationError as exc:
                logger.info(
                    "The games of the group '%s' could not be listed: %s",
                    group.group_id,
                    exc,
                )
                exact = exact and group.games_count == 0
                continue
            listed[group.group_id] = [
                dataclasses.replace(latest[game.game_id], group_id=group.group_id)
                if game.game_id in latest
                else game
                for game in games
            ]
            grouped_identifiers.update(game.game_id for game in games)

        self.games_by_group = listed
        self.orphan_games = [
            game for game in self.games if game.game_id not in grouped_identifiers
        ]
        self.orphan_games_exact = exact

    def _administers(self, group_id: str) -> bool:
        """Whether the frontend administers a group.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            bool: `True` when the group may be administered.
        """
        if self.access_level >= AccessLevel.ADMIN:
            return True
        return (
            self.access_level >= AccessLevel.GROUP_ADMIN
            and group_id in self.managed_groups
        )

    def authorize_group(self, group_id: str, password: str | None) -> None:
        """Checks the password of a group and reads its games.

        Args:
            group_id (str): The identifier of the group to open.
            password (str | None): The password of the group, or `None` when
                the group is not protected.

        Raises:
            ServerCommunicationError: If the password is refused or the games
                cannot be listed.
        """
        games = self.session.list_games(group_id, password)
        if password:
            self.__group_passwords[group_id] = password
        self.games_by_group[group_id] = games
        grouped = {
            game.game_id
            for games_of_group in self.games_by_group.values()
            for game in games_of_group
        }
        self.orphan_games = [game for game in self.games if game.game_id not in grouped]
        for game in games:
            if game.game_id not in self.__game_participants:
                self.load_participants(game.game_id)
        try:
            self.session.subscribe_group(group_id, password)
        except ServerCommunicationError as exc:
            logger.info("The group '%s' could not be followed: %s", group_id, exc)

    def games_of_group(self, group_id: str) -> list[GameSummary]:
        """Returns the games of a group already read from the server.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            list[GameSummary]: The games of the group, empty when the group
            was never opened.
        """
        return self.games_by_group.get(group_id, [])

    def game(self, game_id: str) -> GameSummary | None:
        """Returns a game by identifier.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            GameSummary | None: The game, or `None` when it is unknown.
        """
        for candidate in self.games:
            if candidate.game_id == game_id:
                return candidate
        return None

    def group(self, group_id: str) -> GroupSummary | None:
        """Returns a group by identifier.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            GroupSummary | None: The group, or `None` when it is unknown.
        """
        for candidate in self.groups:
            if candidate.group_id == group_id:
                return candidate
        return None

    def group_of_game(self, game_id: str) -> str | None:
        """Returns the group owning a game, when it is known.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            str | None: The identifier of the group, or `None` when the game
            is orphan or its group was never opened.
        """
        for group_id, games in self.games_by_group.items():
            if any(game.game_id == game_id for game in games):
                return group_id
        return None

    def participants(self, game_id: str) -> list[tuple[PlayerRecord, str]] | None:
        """Returns the players and spectators of a game.

        A server administrator reads them from the list of all players. Below
        that level, they are read game by game, which the server only allows
        to the administrators of the group of the game and to its creator,
        unless the participants are visible to everyone. The list comes from
        the data loaded by the last refresh, or by `load_participants`.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            list[tuple[PlayerRecord, str]] | None: Each participant with the
            role it holds in the game, or `None` when the frontend is not
            allowed to see them, or did not read them yet.
        """
        cached = self.__game_participants.get(game_id)
        if cached is not None:
            return cached
        if self.access_level < AccessLevel.ADMIN:
            return None
        participants: list[tuple[PlayerRecord, str]] = []
        for player in self.players:
            for participation in player.games:
                if participation.game_id == game_id:
                    participants.append((player, participation.role.value))
        return participants

    def load_participants(self, game_id: str) -> None:
        """Reads the players and spectators of a game from the server.

        The list is read for every access level, so that the values chosen in
        the player creation form of the game are available to a server
        administrator too. A refusal of the server is not an error: it means
        that the participants are only visible to the server administrators,
        the administrators of the group of the game and its creator.

        Args:
            game_id (str): The identifier of the game.
        """
        try:
            participants = self.session.list_game_participants(game_id)
        except ServerCommunicationError as exc:
            logger.debug("The participants of '%s' are not visible: %s", game_id, exc)
            self.__game_participants[game_id] = None
        else:
            self.__game_participants[game_id] = participants
            self._synchronize_participation(game_id)

    def _refresh_participants(self) -> None:
        """Reloads the participants of the opened games and opened groups."""
        known = {game.game_id for game in self.games}
        self.__game_participants = {}
        for game_id in sorted(self.open_games & known):
            self.load_participants(game_id)
        for group_id in sorted(self.open_groups):
            for game in self.games_of_group(group_id):
                if game.game_id in known and game.game_id not in self.__game_participants:
                    self.load_participants(game.game_id)

    def user_names(self) -> list[str]:
        """Returns the names of the user accounts known by the server.

        The names come from the accounts loaded by the last refresh: every
        account registered on the server is readable by every client.

        Returns:
            list[str]: The account names, possibly empty.
        """
        return [user.username for user in self.users]

    def assign_group_administrators(self, group_id: str, usernames: list[str]) -> None:
        """Assigns the administrators of a group.

        The protocol assigns the administered groups account by account, and
        replaces the whole set each time, so the groups already administered
        by each account are preserved here. An account that does not
        administer groups yet also receives the `GROUP_ADMIN` role, without
        which the assignment would have no effect.

        Args:
            group_id (str): The identifier of the group.
            usernames (list[str]): The names of the accounts administering
                the group.

        Raises:
            ServerCommunicationError: If the server refuses an update, which
                happens below the `ADMIN` access level.
        """
        if not group_id or not usernames:
            return
        accounts = {account.username: account for account in self.users}
        for username in usernames:
            account = accounts.get(username)
            if account is None:
                logger.info("The account '%s' is unknown to the server.", username)
                continue
            groups = tuple(sorted(set(account.managed_groups) | {group_id}))
            role = (
                account.role
                if account.role in (UserRole.GROUP_ADMIN, UserRole.SERVER_ADMIN)
                else UserRole.GROUP_ADMIN
            )
            self.session.set_group_administration(username, groups, role)
        self.refresh()

    # ------------------------------------------------------------------ #
    # Groups and games
    # ------------------------------------------------------------------ #
    def create_group(
        self,
        name: str,
        *,
        password: str | None = None,
        illustration: str | UploadedAvatar | None = None,
        game_factory_template_id: str | None = None,
    ) -> str:
        """Creates a group and stores its illustration.

        The illustration is sent to the server as a custom attribute and
        stored in the configuration file, because the protocol never returns
        the attributes of a group.

        Args:
            name (str): The name of the group to create.
            password (str | None): The password protecting the group.
                Defaults to `None`.
            illustration (str | UploadedAvatar | None): The illustration of the group.
                Defaults to `None`.
            game_factory_template_id (str | None): The game creation template
                building the form filled to create each game of the group.
                Defaults to `None`, for a group without such a form.

        Returns:
            str: The identifier of the created group.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the creation.
        """
        with self.assets.prepare_illustration(
            illustration, self.config.max_avatar_file_size
        ) as reference:
            attributes = {"illustration": reference} if reference else None
            group_id = self.session.create_group(
                name,
                password=password,
                attributes=attributes,
                game_factory_template_id=game_factory_template_id or None,
            )
            if group_id and reference:
                self.config.set_group_illustration(group_id, reference)
        self.refresh()
        return group_id

    def delete_group(self, group_id: str) -> None:
        """Deletes a group and forgets its local metadata.

        Args:
            group_id (str): The identifier of the group to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        self.session.delete_group(group_id)
        self.config.forget_group(group_id)
        self.open_groups.discard(group_id)
        self.games_by_group.pop(group_id, None)
        self.refresh()

    def set_group_password(self, group_id: str, password: str | None) -> bool:
        """Sets, changes or removes the password protecting a group.

        Args:
            group_id (str): The identifier of the group.
            password (str | None): The new password, or `None` to remove the
                protection.

        Returns:
            bool: `True` when the group is password-protected afterwards.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the change.
        """
        protected = self.session.set_group_password(group_id, password)
        if password:
            self.__group_passwords[group_id] = password
        else:
            self.__group_passwords.pop(group_id, None)
        self.refresh()
        return protected

    def set_group_game_factory(
        self,
        group_id: str,
        template_id: str | None,
        group_password: str | None = None,
    ) -> bool:
        """Replaces or removes the game creation template of a group.

        Args:
            group_id (str): The identifier of the group.
            template_id (str | None): The game creation template to apply, or
                `None` to remove the template of the group.
            group_password (str | None): The password of the group. When
                `None`, the password already accepted for that group during
                this session is used. Defaults to `None`.

        Returns:
            bool: `True` when the group has a game creation form afterwards.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the change, for
                example when the group already holds games.
        """
        password = group_password or self.__group_passwords.get(group_id)
        has_factory = self.session.set_group_game_factory(
            group_id, template_id, group_password=password
        )
        if group_password:
            self.__group_passwords[group_id] = group_password
        self.__group_factory_exclusions.pop(group_id, None)
        self.refresh()
        return has_factory

    def group_game_factory(
        self, group_id: str, group_password: str | None = None
    ) -> GroupGameFactory:
        """Reads the game creation form of a group.

        The values already taken by the games of the group are remembered,
        and kept up to date by the `GAME_CREATION_FACTORY_UPDATED`
        notifications the server sends afterwards (see
        `apply_notifications`).

        Args:
            group_id (str): The identifier of the group.
            group_password (str | None): The password of the group. When
                `None`, the password already accepted for that group during
                this session is used. Defaults to `None`.

        Returns:
            GroupGameFactory: The options of the form.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request.
        """
        factory = self.session.get_group_game_factory(
            group_id,
            group_password=group_password or self.__group_passwords.get(group_id),
        )
        if group_password:
            self.__group_passwords[group_id] = group_password
        # A session follows the form of a single group at a time.
        self.__group_factory_exclusions = {
            group_id: {
                entry.option.option_id: entry.exclusions for entry in factory.options
            }
        }
        return factory

    def group_factory_exclusions(
        self, group_id: str
    ) -> dict[str, tuple[OptionValue, ...]]:
        """Returns the values already taken by the games of a group.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            dict[str, tuple[OptionValue, ...]]: The values held by the games
            of the group, indexed by option identifier, as known from the
            last reading of the form and the notifications received since.
        """
        return dict(self.__group_factory_exclusions.get(group_id, {}))

    def group_requires_password(self, group_id: str) -> bool:
        """Whether a group still needs its password to be used.

        The server waives the group password of the listing requests for an
        administrator, but never for a game creation, so the interface asks
        for it as soon as it does not know it.

        Args:
            group_id (str): The identifier of the group.

        Returns:
            bool: `True` when the group is protected and its password is
            unknown to this session.
        """
        group = self.group(group_id)
        if group is None or not group.requires_password:
            return False
        return group_id not in self.__group_passwords

    def create_game(
        self,
        name: str,
        *,
        group_id: str | None = None,
        group_password: str | None = None,
        password: str | None = None,
        illustration: str | UploadedAvatar | None = None,
        min_players: int = 0,
        max_players: int | None = None,
        max_observers: int | None = None,
        turn_based: bool = False,
        factory_template_id: str | None = None,
        game_factory_values: dict[str, OptionValue] | None = None,
    ) -> str:
        """Creates a game and remembers that the current user created it.

        When `game_factory_values` is given, the game is created from the
        game creation form of its group: the server then only keeps the
        illustration among the other characteristics.

        Args:
            name (str): The name of the game to create.
            group_id (str | None): The group owning the game, or `None` for
                an orphan game. Defaults to `None`.
            group_password (str | None): The password of the group. When
                `None`, the password already accepted for that group during
                this session is used. Defaults to `None`.
            password (str | None): The password protecting the game. Defaults
                to `None`.
            illustration (str | UploadedAvatar | None): The illustration of the game. Defaults
                to `None`.
            min_players (int): The minimum number of players required to
                start the game, `0` for no minimum. Defaults to `0`.
            max_players (int | None): The maximum number of players. Defaults
                to `None`.
            max_observers (int | None): The maximum number of spectators.
                Defaults to `None`.
            turn_based (bool): Whether the game is turn-based. Defaults to
                `False`.
            factory_template_id (str | None): The player creation template
                building the form filled by each player joining the game.
                Defaults to `None`, for a game without such a form.
            game_factory_values (dict[str, OptionValue] | None): The values
                chosen in the game creation form of the group, indexed by
                option identifier. Defaults to `None`, for a group without
                such a form.

        Returns:
            str: The identifier of the created game.

        Raises:
            ValueError: If the name is empty, if the minimum or a maximum is
                negative, or if form values are given without a group.
            ServerCommunicationError: If the server refuses the creation.
        """
        with self.assets.prepare_illustration(
            illustration, self.config.max_avatar_file_size
        ) as reference:
            attributes = {"illustration": reference} if reference else None
            game_id = self.session.create_game(
                name,
                group_id=group_id or None,
                group_password=(
                    group_password or self.__group_passwords.get(group_id or "")
                ),
                password=password,
                min_players=min_players,
                max_players=max_players,
                max_observers=max_observers,
                turn_based=turn_based,
                attributes=attributes,
                factory_template_id=factory_template_id or None,
                game_factory_values=game_factory_values,
            )
            if game_id:
                if self.username is None:
                    self.__guest_games.add(game_id)
                self.config.add_created_game(self.username, game_id)
                if reference:
                    self.config.set_game_illustration(game_id, reference)
        self.refresh()
        return game_id

    def join_game(
        self,
        game_id: str,
        role: ParticipationRole,
        password: str | None = None,
    ) -> None:
        """Joins a game as a player or as a spectator.

        A player of the multiplayer server takes part in a single game, so
        the session joins each game through a distinct player, named after
        the authenticated account.

        Args:
            game_id (str): The identifier of the game to join.
            role (ParticipationRole): The role to hold in the game.
            password (str | None): The password of the game. Defaults to
                `None`.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request.
        """
        group_id = self.group_of_game(game_id)
        self.session.join_game(
            game_id,
            role,
            password=password,
            group_password=self.__group_passwords.get(group_id or ""),
            player_name=self.username,
        )
        self.refresh()

    def game_factory(self, game_id: str, password: str | None = None) -> GameFactory:
        """Reads the player creation form of a game.

        The values already taken in the game are remembered, and kept up to
        date by the `GAME_FACTORY_UPDATED` notifications the server sends
        afterwards (see `apply_notifications`).

        Args:
            game_id (str): The identifier of the game.
            password (str | None): The password of the game. Defaults to
                `None`.

        Returns:
            GameFactory: The options of the form.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request.
        """
        group_id = self.group_of_game(game_id)
        factory = self.session.get_game_factory(
            game_id,
            password=password,
            group_password=self.__group_passwords.get(group_id or ""),
        )
        self.__factory_exclusions[game_id] = {
            entry.option.option_id: entry.exclusions for entry in factory.options
        }
        return factory

    def factory_exclusions(self, game_id: str) -> dict[str, tuple[OptionValue, ...]]:
        """Returns the values already taken in a game, option by option.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            dict[str, tuple[OptionValue, ...]]: The values held by the
            players of the game, indexed by option identifier, as known from
            the last reading of the form and the notifications received since.
        """
        return dict(self.__factory_exclusions.get(game_id, {}))

    def join_game_with_factory(
        self,
        game_id: str,
        values: dict[str, OptionValue],
        password: str | None = None,
    ) -> None:
        """Joins a game as a player created from its player creation form.

        Args:
            game_id (str): The identifier of the game to join.
            values (dict[str, OptionValue]): The values chosen in the form,
                indexed by option identifier.
            password (str | None): The password of the game. Defaults to
                `None`.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the player.
        """
        group_id = self.group_of_game(game_id)
        self.session.join_game_with_factory(
            game_id,
            values,
            password=password,
            group_password=self.__group_passwords.get(group_id or ""),
        )
        self.__factory_exclusions.pop(game_id, None)
        self.refresh()

    def leave_game(self, game_id: str) -> None:
        """Leaves a game previously joined.

        The game is left through the player of the session taking part in
        it, found in the participants published by the server when the
        session does not know it yet.

        Args:
            game_id (str): The identifier of the game to leave.

        Raises:
            ValueError: If the identifier is empty or no player of the session
                takes part in the game.
            ServerCommunicationError: If the server refuses the request.
        """
        player_id = self.session.player_of_game(game_id)
        if player_id is None:
            participants = self.participants(game_id)
            found = (
                self._own_participation(participants, set(self.session.player_ids))
                if participants is not None
                else None
            )
            player_id = found[0] if found is not None else None
        self.session.leave_game(game_id, player_id)
        self.refresh()

    def participations(self) -> dict[str, ParticipationRole]:
        """Returns the games the current user takes part in.

        Returns:
            dict[str, ParticipationRole]: The role held in each game by a
            player of the session, indexed by game identifier.
        """
        return self.session.participations()

    def control_game(self, game_id: str, action: GameAction) -> None:
        """Starts, pauses, resumes or stops a game.

        Args:
            game_id (str): The identifier of the game.
            action (GameAction): The action to perform.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the action.
        """
        self.session.control_game(game_id, action)
        self.refresh()

    def delete_game(self, game_id: str) -> None:
        """Deletes a finished game and forgets the local data about it.

        Args:
            game_id (str): The identifier of the finished game to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        self.session.delete_game(game_id)
        self.session.forget_participation(game_id)
        self.open_games.discard(game_id)
        self.config.remove_created_game(self.username, game_id)
        self.refresh()

    def delete_pending_game(self, game_id: str) -> None:
        """Deletes a pending game and forgets the local data about it.

        Args:
            game_id (str): The identifier of the pending game to delete.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        self.session.delete_pending_game(game_id)
        self.session.forget_participation(game_id)
        self.open_games.discard(game_id)
        self.config.remove_created_game(self.username, game_id)
        self.refresh()

    def kick(self, game_id: str, target_id: str, reason: str | None = None) -> None:
        """Bans a player or a spectator from a game.

        Args:
            game_id (str): The identifier of the game.
            target_id (str): The identifier of the participant to remove.
            reason (str | None): The reason of the exclusion. Defaults to
                `None`.

        Raises:
            ValueError: If an identifier is empty.
            ServerCommunicationError: If the server refuses the exclusion.
        """
        self.session.kick(game_id, target_id, reason)
        self.refresh()

    def participation(self, game_id: str) -> ParticipationRole | None:
        """Returns the role held by the current user in a game.

        The user takes part in each game through a distinct player of the
        session. When the participants of the game are known, they are
        authoritative: the server attaches the active players of an
        authenticated user to each of its connections, so a game joined
        before the frontend lost the memory of its participations (another
        browser session, a change of user, a restart of the frontend) is
        still recognized, and a participant banned by an administrator is no
        longer seen as taking part in the game. Otherwise, the games joined
        through the current connection are used.

        Args:
            game_id (str): The identifier of the game.

        Returns:
            ParticipationRole | None: The role, or `None` when the user does
            not take part in the game.
        """
        own = set(self.session.player_ids)
        participants = self.participants(game_id)
        if participants is not None:
            if own:
                found = self._own_participation(participants, own)
                if found is not None:
                    return found[1]
            else:
                username = self.username
                if username:
                    for player, role in participants:
                        if player.name == username:
                            try:
                                return ParticipationRole(role)
                            except ValueError:
                                logger.debug("Unknown participation role '%s'.", role)
            return None
        if not own:
            return None
        return self.session.participations().get(game_id)

    def created_game_ids(self) -> tuple[str, ...]:
        """Returns the games created by the current user.

        Returns:
            tuple[str, ...]: The identifiers of the created games.
        """
        return self.config.created_games(self.username)

    def is_game_creator(self, game: GameSummary) -> bool:
        """Match a named creator or an anonymous game created in this session."""
        if game.creator:
            return self.username == game.creator
        return self.username is None and game.game_id in self.__guest_games

    def illustration_of_game(self, game: GameSummary) -> str | None:
        """Returns the illustration to display for a game.

        A game with no illustration of its own inherits the illustration of
        its group, as required by the specifications.

        Args:
            game (GameSummary): The game to illustrate.

        Returns:
            str | None: The file name of the illustration, or `None` when
            none is available.
        """
        own = self.config.game_illustration(game.game_id)
        if own:
            return own
        group_id = game.group_id or self.group_of_game(game.game_id)
        if group_id:
            return self.config.group_illustration(group_id)
        return None

    # ------------------------------------------------------------------ #
    # Player and game creation templates
    # ------------------------------------------------------------------ #
    def factory_template(
        self, template_id: str, kind: TemplateKind = TemplateKind.PLAYER
    ) -> PlayerTemplate:
        """Reads the complete definition of a player or game creation template.

        Args:
            template_id (str): The identifier of the template.
            kind (TemplateKind): The kind of the template. Defaults to a
                player creation template.

        Returns:
            PlayerTemplate: The template, with its options.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the request.
        """
        return self.session.get_factory_template(template_id, kind=kind)

    def save_factory_template(
        self,
        template_id: str | None,
        name: str,
        options: list[OptionDefinition],
        kind: TemplateKind = TemplateKind.PLAYER,
    ) -> str:
        """Creates a player or game creation template, or replaces one.

        Args:
            template_id (str | None): The identifier of the template to
                replace, or `None` to create a new template.
            name (str): The name of the template.
            options (list[OptionDefinition]): The complete list of options.
            kind (TemplateKind): The kind of the template. Defaults to a
                player creation template.

        Returns:
            str: The identifier of the template.

        Raises:
            ValueError: If the name is empty.
            ServerCommunicationError: If the server refuses the template, for
                example when an option is invalid.
        """
        name = name.strip()
        if not name:
            raise ValueError("A template name is required to save a template.")
        if template_id:
            self.session.update_factory_template(
                template_id, name=name, options=options, kind=kind
            )
        else:
            template_id = self.session.create_factory_template(
                name, options, kind=kind
            )
        self._refresh_factory_templates()
        return template_id

    def delete_factory_template(
        self, template_id: str, kind: TemplateKind = TemplateKind.PLAYER
    ) -> None:
        """Deletes a player or game creation template.

        Args:
            template_id (str): The identifier of the template.
            kind (TemplateKind): The kind of the template. Defaults to a
                player creation template.

        Raises:
            ValueError: If the identifier is empty.
            ServerCommunicationError: If the server refuses the deletion.
        """
        self.session.delete_factory_template(template_id, kind=kind)
        self._refresh_factory_templates()

    # ------------------------------------------------------------------ #
    # Server administration
    # ------------------------------------------------------------------ #
    def save_server_settings(
        self,
        *,
        name: str | None = None,
        server_password: str | None = None,
        user_registration_enabled: bool | None = None,
        orphan_games_allowed: bool | None = None,
        unauthenticated_game_creation_allowed: bool | None = None,
        unauthenticated_player_join_allowed: bool | None = None,
        unauthenticated_observer_join_allowed: bool | None = None,
        participants_visible_to_all: bool | None = None,
        finished_game_deletion_allowed: bool | None = None,
        finished_game_deletion_authority: int | None = None,
        pending_game_deletion_allowed: bool | None = None,
        pending_game_deletion_authority: int | None = None,
        persistence_enabled: bool | None = None,
        persistence_periodicity: int | None = None,
        persistence_on_change: bool | None = None,
    ) -> tuple[str, ...]:
        """Sends the modified server settings to the multiplayer server.

        Setting the name or the password of the server makes the server
        disconnect every client, including this frontend: the settings are
        applied, but the frontend goes back to its connection form.

        Args:
            name (str | None): The new name of the server. Defaults to `None`.
            server_password (str | None): The new server password. Defaults to
                `None`.
            user_registration_enabled (bool | None): Whether account creation
                is allowed. Defaults to `None`.
            orphan_games_allowed (bool | None): Whether games without a group
                are allowed. Defaults to `None`.
            unauthenticated_game_creation_allowed (bool | None): Whether a
                basic connection may create a game. Defaults to `None`.
            unauthenticated_player_join_allowed (bool | None): Whether a basic
                connection may join a game as a player. Defaults to `None`.
            unauthenticated_observer_join_allowed (bool | None): Whether a
                basic connection may join a game as a spectator. Defaults to
                `None`.
            participants_visible_to_all (bool | None): Whether every client
                may see the participants of a game. Defaults to `None`.
            finished_game_deletion_allowed (bool | None): Whether finished
                games may be deleted. Defaults to `None`.
            finished_game_deletion_authority (int | None): Who may delete a
                finished game when deletion is allowed. Defaults to `None`.
            pending_game_deletion_allowed (bool | None): Whether pending games
                may be deleted. Defaults to `None`.
            pending_game_deletion_authority (int | None): Who may delete a
                pending game when deletion is allowed. Defaults to `None`.
            persistence_enabled (bool | None): Whether the server persists its
                data. Defaults to `None`.
            persistence_periodicity (int | None): The periodicity of automatic
                persistence in seconds. Defaults to `None`.
            persistence_on_change (bool | None): Whether the server saves its
                persistent data immediately after every change. Defaults to
                `None`.

        Returns:
            tuple[str, ...]: The names of the settings actually applied.

        Raises:
            ValueError: If no setting is provided.
            ServerCommunicationError: If the server refuses the update.
        """
        updated = self.session.set_server_config(
            name=name,
            server_password=server_password,
            user_registration_enabled=user_registration_enabled,
            orphan_games_allowed=orphan_games_allowed,
            unauthenticated_game_creation_allowed=(
                unauthenticated_game_creation_allowed
            ),
            unauthenticated_player_join_allowed=unauthenticated_player_join_allowed,
            unauthenticated_observer_join_allowed=(
                unauthenticated_observer_join_allowed
            ),
            participants_visible_to_all=participants_visible_to_all,
            finished_game_deletion_allowed=finished_game_deletion_allowed,
            finished_game_deletion_authority=finished_game_deletion_authority,
            pending_game_deletion_allowed=pending_game_deletion_allowed,
            pending_game_deletion_authority=pending_game_deletion_authority,
            persistence_enabled=persistence_enabled,
            persistence_periodicity=persistence_periodicity,
            persistence_on_change=persistence_on_change,
        )
        if name:
            self.config.update_server_name(name)
        if not self.is_connected:
            # The name and the password of the server disconnect every client,
            # so the frontend goes back to the connection form.
            self._clear_server_data()
            return updated
        try:
            self.server_config = self.session.get_server_config()
        except ServerCommunicationError as exc:
            logger.info("The server configuration could not be re-read: %s", exc)
        return updated

    def restart_server(self) -> None:
        """Asks the multiplayer server to restart.

        Raises:
            ServerCommunicationError: If the server refuses the request.
        """
        self.session.control_server(ServerAction.RESTART)

    def save_persistence(self) -> None:
        """Asks the multiplayer server to immediately persist its data.

        Raises:
            ServerCommunicationError: If the server refuses the request.
        """
        self.session.save_persistence()

    # ------------------------------------------------------------------ #
    # Change detection
    # ------------------------------------------------------------------ #
    def signature(self) -> tuple[Any, ...]:
        """Returns a value summarizing everything the interface displays.

        The interface compares the value returned before and after a periodic
        refresh, and only redraws itself when the two differ. Without that
        comparison, a redraw would clear the fields the user is typing in.

        Returns:
            tuple[Any, ...]: A hashable summary of the displayed data.
        """
        return (
            self.is_connected,
            self.access_level,
            self.username,
            self.show_finished_games,
            self.translator.language,
            self.mode,
            self.config.site_name,
            self.config.site_banner,
            self.config.site_icon,
            self.site_icon_url,
            self.server_display_name,
            self.connected_users,
            tuple(
                (
                    group.group_id,
                    group.name,
                    group.games_count,
                    self.shows_finished_games_in(group.group_id),
                    group.requires_password,
                    group.has_game_factory,
                    group.game_factory_template_id,
                )
                for group in self.groups
            ),
            tuple(
                (
                    game.game_id,
                    game.name,
                    game.state,
                    game.players_count,
                    game.observers_count,
                )
                for game in self.games
            ),
            tuple(sorted(self.games_by_group)),
            tuple(sorted(self.open_groups)),
            tuple(sorted(self.open_games)),
            tuple(
                (
                    game_id,
                    None
                    if (participants := self.participants(game_id)) is None
                    else tuple(
                        (player.player_id, player.name, role)
                        for player, role in participants
                    ),
                )
                for game_id in sorted(self.open_games)
            ),
            self.server_config,
            tuple(self.factory_templates),
            tuple(self.game_factory_templates),
        )

    # ------------------------------------------------------------------ #
    # Notifications
    # ------------------------------------------------------------------ #
    def pending_notifications(self) -> list[dict[str, Any]]:
        """Returns the notifications received from the server.

        Returns:
            list[dict[str, Any]]: The pending notification messages.
        """
        return self.session.pop_notifications()

    def apply_notifications(self, messages: list[dict[str, Any]]) -> bool:
        """Applies the notifications that only update the cached data.

        A `GAME_FACTORY_UPDATED` notification gives the new values taken in
        a game whose player creation form is open, and a
        `GAME_CREATION_FACTORY_UPDATED` notification the new values taken by
        the games of a group whose game creation form is open: they are
        stored, without any request to the server, for the form to update its
        choices. A `GAME_DELETED` notification also releases the local data
        attached to the game before the server data is reloaded.

        Args:
            messages (list[dict[str, Any]]): The notifications received.

        Returns:
            bool: `True` when another notification requires the data of the
            server to be reloaded.
        """
        reload = False
        for message in messages:
            kind = message.get("type")
            if kind == FACTORY_UPDATE_NOTIFICATION:
                if self._store_exclusions(
                    message, "game_id", self.__factory_exclusions
                ):
                    self.factory_revision += 1
            elif kind == GAME_CREATION_FACTORY_UPDATE_NOTIFICATION:
                if self._store_exclusions(
                    message, "group_id", self.__group_factory_exclusions
                ):
                    self.group_factory_revision += 1
            elif kind == GAME_DELETED_NOTIFICATION:
                payload = message.get("payload")
                if isinstance(payload, dict):
                    game_id = payload.get("game_id")
                    if isinstance(game_id, str):
                        self.session.forget_participation(game_id)
                        self.open_games.discard(game_id)
                        self.config.remove_created_game(self.username, game_id)
                reload = True
            else:
                reload = True
        return reload

    @staticmethod
    def _store_exclusions(
        message: dict[str, Any],
        identifier_field: str,
        cache: dict[str, dict[str, tuple[OptionValue, ...]]],
    ) -> bool:
        """Stores the values taken announced by a factory notification.

        Args:
            message (dict[str, Any]): The notification received.
            identifier_field (str): The field of the payload holding the
                identifier of the game or of the group.
            cache (dict[str, dict[str, tuple[OptionValue, ...]]]): The values
                taken, indexed by game or group then by option identifier.

        Returns:
            bool: `True` when the notification was well-formed and stored.
        """
        payload = message.get("payload")
        if not isinstance(payload, dict):
            return False
        owner_id = payload.get(identifier_field)
        options = payload.get("options")
        if not isinstance(owner_id, str) or not isinstance(options, list):
            return False
        known = cache.setdefault(owner_id, {})
        for option in options:
            if not isinstance(option, dict):
                continue
            option_id = option.get("option_id")
            exclusions = option.get("exclusions")
            if isinstance(option_id, str) and isinstance(exclusions, list):
                known[option_id] = tuple(
                    item
                    for item in exclusions
                    if isinstance(item, (bool, int, float, str))
                )
        return True
