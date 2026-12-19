"""Fixtures shared by the tests of multiplayer-frontend.

The tests that exchange messages with a multiplayer server talk to a real
`multiplayer.server.GameServer`, started on a free TCP port in a background
thread running its own event loop. Nothing is mocked, so the tests check the
frontend against the actual protocol implementation.
"""

import asyncio
import socket
import threading
import time
import uuid
from collections.abc import AsyncIterator, Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any

import pytest
from multiplayer.save import SaveFormat
from multiplayer.server import GameServer
from nicegui import ElementFilter, ui
from nicegui.testing.user import User
from nicegui.testing.user_interaction import UserInteraction
from nicegui.testing.user_simulation import user_simulation

from multiplayer_frontend import constants
from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.config import FrontendConfig
from multiplayer_frontend.constants import languages_directory
from multiplayer_frontend.i18n import Translator
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui import PageView

# Credentials of the account every multiplayer server bootstraps.
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin"


class ServerHandle:
    """A running multiplayer server, together with its address.

    Attributes:
        server (GameServer): The running server.
        host (str): The address the server listens on.
        port (int): The TCP port the server listens on.
        loop (asyncio.AbstractEventLoop): The event loop running the server.
    """

    def __init__(
        self,
        server: GameServer,
        host: str,
        port: int,
        loop: asyncio.AbstractEventLoop,
    ):
        """Stores the description of the running server.

        Args:
            server (GameServer): The running server.
            host (str): The address the server listens on.
            port (int): The TCP port the server listens on.
            loop (asyncio.AbstractEventLoop): The event loop running it.
        """
        self.server: GameServer = server
        self.host: str = host
        self.port: int = port
        self.loop: asyncio.AbstractEventLoop = loop

    def run(self, coroutine: Coroutine[Any, Any, object]) -> object:
        """Runs a coroutine on the event loop of the server.

        Args:
            coroutine (Coroutine[Any, Any, object]): The coroutine to run.

        Returns:
            object: The value returned by the coroutine.
        """
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        return future.result(timeout=10)


def free_port() -> int:
    """Returns a TCP port currently free on the loopback interface.

    Returns:
        int: The number of the free port.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def unique_name(prefix: str) -> str:
    """Returns a name unique to the running process.

    The `multiplayer.game.User` class keeps a process-wide registry of the
    account names, so two tests cannot create the same account.

    Args:
        prefix (str): The prefix of the generated name.

    Returns:
        str: The generated name.
    """
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def start_server(**arguments: object) -> Iterator[ServerHandle]:
    """Starts a multiplayer server and stops it when the test ends.

    Args:
        **arguments: The keyword arguments passed to `GameServer`.

    Yields:
        ServerHandle: The running server and its address.
    """
    host = "127.0.0.1"
    port = free_port()
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, name="TestServerLoop", daemon=True)
    thread.start()

    server = GameServer(host=host, port=port, **arguments)  # type: ignore[arg-type]
    handle = ServerHandle(server, host, port, loop)
    handle.run(server.start())
    try:
        yield handle
    finally:
        try:
            handle.run(server.stop())
        finally:
            loop.call_soon_threadsafe(loop.stop)
            thread.join(timeout=5)
            loop.close()


SLOW_FIXTURES = frozenset(
    {
        "running_server",
        "persisting_server",
        "password_server",
        "discoverable_server",
        "ui_user",
    }
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Marks every test as `slow` or `fast`.

    A test is `slow` when it starts a real multiplayer server or drives the
    simulated browser, directly or through another fixture. The others are
    `fast`. Use `-m fast` for a quick check and `-m slow` for the rest.

    Args:
        items (list[pytest.Item]): The collected tests.
    """
    for item in items:
        fixtures = set(getattr(item, "fixturenames", ()))
        item.add_marker(pytest.mark.slow if fixtures & SLOW_FIXTURES else pytest.mark.fast)


@pytest.fixture(autouse=True)
def no_server_name_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disables the discovery request asking its name to a server.

    Without it, every connection to a test server, which is not discoverable,
    would wait for the discovery answer that never comes. The tests of that
    request enable it again.

    Args:
        monkeypatch (pytest.MonkeyPatch): The patching fixture.
    """
    monkeypatch.setattr(constants, "SERVER_NAME_DISCOVERY_TIMEOUT", 0.0)


@pytest.fixture
def restart_completed(
    running_server: ServerHandle, monkeypatch: pytest.MonkeyPatch
) -> threading.Event:
    """Observe the deferred restart so teardown cannot close the loop mid-start."""
    completed = threading.Event()
    restart = running_server.server.restart

    async def observe_restart() -> None:
        """Signal completion only after the real server has started again."""
        await restart()
        completed.set()

    monkeypatch.setattr(running_server.server, "restart", observe_restart)
    return completed


@pytest.fixture
def running_server(tmp_path: Path) -> Iterator[ServerHandle]:
    """Provides a multiplayer server without any server password.

    Persistence stays disabled, but a path in the temporary directory is
    already assigned so tests may enable it through the settings without
    writing into the working directory.

    Yields:
        ServerHandle: The running server and its address.
    """
    yield from start_server(
        name="Test server", persistence_path=tmp_path / "server.json"
    )


@pytest.fixture
def persisting_server(tmp_path: Path) -> Iterator[ServerHandle]:
    """Provides a multiplayer server configured with JSON persistence.

    Args:
        tmp_path (Path): The temporary directory of the test.

    Yields:
        ServerHandle: The running server and its address.
    """
    save_file = tmp_path / "multiplayer.json"
    yield from start_server(
        name="Persisting server",
        persistence_mode=SaveFormat.JSON,
        persistence_path=save_file,
    )


@pytest.fixture
def password_server() -> Iterator[ServerHandle]:
    """Provides a multiplayer server protected by a server password.

    Yields:
        ServerHandle: The running server and its address.
    """
    yield from start_server(name="Protected server", password="server-secret")


@pytest.fixture
def config_path(tmp_path: Path) -> Path:
    """Provides the path of a configuration file inside a temporary directory.

    Args:
        tmp_path (Path): The temporary directory of the test.

    Returns:
        Path: The path of the primary configuration file to use.
    """
    return tmp_path / "frontend.json"


@pytest.fixture
def server_config_path(config_path: Path) -> Path:
    """Provides the path of the server connection file."""
    return config_path.with_name("frontend-server.json")


@pytest.fixture
def settings_config_path(config_path: Path) -> Path:
    """Provides the path of the local preferences file."""
    return config_path.with_name("frontend-settings.json")


@pytest.fixture
def data_config_path(config_path: Path) -> Path:
    """Provides the path of the accounts, groups and games file."""
    return config_path.with_name("frontend-data.json")


@pytest.fixture
def config(config_path: Path) -> FrontendConfig:
    """Provides a fresh frontend configuration.

    Args:
        config_path (Path): The path of the configuration file.

    Returns:
        FrontendConfig: The loaded configuration.
    """
    return FrontendConfig(config_path)


@pytest.fixture
def translator() -> Translator:
    """Provides a translator reading the catalogues of the package.

    Returns:
        Translator: The translator, selecting English.
    """
    return Translator("en", languages_directory())


@pytest.fixture
def session() -> Iterator[FrontendSession]:
    """Provides a session, disconnected when the test ends.

    Yields:
        FrontendSession: The session to use.
    """
    created = FrontendSession()
    try:
        yield created
    finally:
        created.disconnect()


@pytest.fixture
def connected_session(
    running_server: ServerHandle, session: FrontendSession
) -> FrontendSession:
    """Provides a session connected to a multiplayer server.

    Args:
        running_server (ServerHandle): The running server.
        session (FrontendSession): The session to connect.

    Returns:
        FrontendSession: The connected session, at the `BASE` access level.
    """
    session.connect(running_server.host, running_server.port)
    return session


@pytest.fixture
def admin_session(connected_session: FrontendSession) -> FrontendSession:
    """Provides a session authenticated as the server administrator.

    Args:
        connected_session (FrontendSession): The connected session.

    Returns:
        FrontendSession: The session, at the `ADMIN` access level.
    """
    connected_session.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    return connected_session


@pytest.fixture
def state_factory(
    config_path: Path, translator: Translator, request: pytest.FixtureRequest
) -> Callable[[FrontendSession | None], ApplicationState]:
    """Provides a builder of application states using temporary files.

    Args:
        config_path (Path): The path of the configuration file.
        translator (Translator): The translator to use.
        request: Registers cleanup for sessions created by this factory.

    Returns:
        Callable[[FrontendSession | None], ApplicationState]: A callable
        building a state, optionally around a given session.
    """

    def build(session: FrontendSession | None = None) -> ApplicationState:
        """Builds an application state.

        Args:
            session (FrontendSession | None): The session to use. When
                `None`, an empty session is created.

        Returns:
            ApplicationState: The built state.
        """
        if session is None:
            session = FrontendSession()
            request.addfinalizer(session.disconnect)
        return ApplicationState(
            config=FrontendConfig(config_path),
            translator=translator,
            assets=AssetLibrary(),
            session=session,
        )

    return build


# ---------------------------------------------------------------------- #
# User interface
# ---------------------------------------------------------------------- #
@pytest.fixture
def ui_state(
    state_factory: Callable[[FrontendSession | None], ApplicationState],
) -> Iterator[ApplicationState]:
    """Provides the state displayed by a simulated browser.

    The state is built disconnected: a test connects it, or authenticates a
    user, before opening the page, so that the page shows that situation.

    Args:
        state_factory (Callable[[FrontendSession | None], ApplicationState]):
            The builder of application states.

    Yields:
        ApplicationState: The state, disconnected when the test ends.
    """
    built = state_factory(None)
    try:
        yield built
    finally:
        built.disconnect()


@pytest.fixture
async def ui_user(ui_state: ApplicationState) -> AsyncIterator[User]:
    """Provides a simulated browser showing the window of the frontend.

    The page is not opened yet: the test calls `await ui_user.open("/")` once
    the state is prepared.

    Args:
        ui_state (ApplicationState): The state displayed by the window.

    Yields:
        User: The simulated user, driving the NiceGUI page without a browser.
    """
    async with user_simulation(root=lambda: PageView(ui_state)) as simulated:
        yield simulated


def _visible(user: User, kind: type[ui.element] = ui.element) -> list[Any]:
    """Returns the elements of a kind the user can currently see.

    The elements of a hidden area are left out, and so are the elements of a
    closed window: NiceGUI keeps a closed dialog in the page, only hidden.

    Args:
        user (User): The simulated user.
        kind (type[ui.element]): The kind of the elements. Defaults to every
            kind of element.

    Returns:
        list[Any]: The visible elements, possibly empty.
    """
    with user:
        return [
            element
            for element in ElementFilter(kind=kind, only_visible=True, local_scope=False)
            if not any(
                isinstance(ancestor, ui.dialog) and not ancestor.value
                for ancestor in (element, *element.ancestors())
            )
        ]


def _buttons(user: User, label: str) -> list[Any]:
    """Returns the visible buttons whose text is exactly a label.

    Args:
        user (User): The simulated user.
        label (str): The text of the buttons.

    Returns:
        list[Any]: The matching buttons, possibly empty.
    """
    return [element for element in _visible(user, ui.button) if element.text == label]


def _fields(user: User, label: str) -> list[Any]:
    """Returns the visible input fields whose label is exactly a text.

    Args:
        user (User): The simulated user.
        label (str): The label of the fields.

    Returns:
        list[Any]: The matching fields, possibly empty.
    """
    return [
        element
        for element in _visible(user)
        if element.props.get("label") == label and hasattr(element, "value")
    ]


def _click_target(element: Any) -> Any:
    """Returns the closest element handling the clicks made on an element.

    Args:
        element (Any): The element clicked by the user.

    Returns:
        Any: The element itself or its closest ancestor listening to the
        `click` event, or `None` when no ancestor listens to it.
    """
    while element is not None:
        if any(
            listener.type == "click"
            for listener in element._event_listeners.values()
        ):
            return element
        slot = element.parent_slot
        element = slot.parent if slot is not None else None
    return None


def _areas(user: User, text: str) -> list[Any]:
    """Returns the visible clickable areas holding a text.

    Args:
        user (User): The simulated user.
        text (str): The text written inside the areas.

    Returns:
        list[Any]: The matching areas, possibly empty.
    """
    return [
        target
        for element in _visible(user, ui.label)
        if element.text == text and (target := _click_target(element)) is not None
    ]


async def _newest(
    find: Callable[[], list[Any]], description: str, timeout: float = 10.0
) -> Any:
    """Waits until an element is displayed and returns the newest one.

    The interface reacts to a click from an asynchronous handler, so the
    element a test looks for may only appear a few loop iterations later.
    When several elements match, the newest one is the one on top of the
    window, for example inside the dialog that just opened.

    Args:
        find (Callable[[], list[Any]]): The callable listing the matches.
        description (str): The description of the element, used in the
            failure message.
        timeout (float): The maximum waiting time, in seconds. Defaults to
            ten seconds.

    Returns:
        Any: The match with the highest identifier.
    """
    deadline = time.monotonic() + timeout
    while not (found := find()):
        assert time.monotonic() < deadline, f"No {description} is displayed."
        await asyncio.sleep(0.02)
    return max(found, key=lambda element: element.id)


async def button_enabled(user: User, label: str) -> bool:
    """Whether the newest button whose text is exactly a label is enabled.

    Args:
        user (User): The simulated user.
        label (str): The text of the button.

    Returns:
        bool: `False` when the button is displayed greyed out.
    """
    target = await _newest(lambda: _buttons(user, label), f"button '{label}'")
    return bool(target.enabled)


async def press(user: User, label: str) -> None:
    """Clicks the button whose text is exactly a label.

    Args:
        user (User): The simulated user.
        label (str): The text of the button.
    """
    target = await _newest(lambda: _buttons(user, label), f"button '{label}'")
    UserInteraction(user, {target}, None).click()


async def click_on(user: User, text: str) -> None:
    """Clicks the clickable area holding a text.

    This targets the squares of the groups and of the games, the rows of the
    discovered servers and the rows of the language list.

    Args:
        user (User): The simulated user.
        text (str): The text written inside the area.
    """
    target = await _newest(lambda: _areas(user, text), f"area showing '{text}'")
    UserInteraction(user, {target}, None).click()


async def click_image(user: User, source: str) -> None:
    """Clicks the picture displaying an image.

    Args:
        user (User): The simulated user.
        source (str): The URL of the image.
    """
    target = await _newest(
        lambda: [
            element
            for element in _visible(user, ui.image)
            if element.source == source
        ],
        f"picture of '{source}'",
    )
    UserInteraction(user, {target}, None).click()


async def tick(user: User, text: str) -> None:
    """Clicks the checkbox whose text is exactly a label.

    Args:
        user (User): The simulated user.
        text (str): The text of the checkbox.
    """
    target = await _newest(
        lambda: [
            element
            for element in _visible(user, ui.checkbox)
            if element.text == text
        ],
        f"checkbox '{text}'",
    )
    UserInteraction(user, {target}, None).click()


async def toggle_switch(user: User, text: str) -> None:
    """Clicks the switch whose text is exactly a label.

    Args:
        user (User): The simulated user.
        text (str): The text of the switch.
    """
    target = await _newest(
        lambda: [element for element in _visible(user, ui.switch) if element.text == text],
        f"switch '{text}'",
    )
    UserInteraction(user, {target}, None).click()


async def toggle_orphan_games(user: User) -> None:
    """Expands or collapses the orphan games section.

    Args:
        user (User): The simulated user.
    """
    target = await _newest(
        lambda: [
            element
            for element in _visible(user, ui.button)
            if "home.orphan_games_toggle" in (getattr(element, "_markers", None) or [])
        ],
        "orphan games toggle",
    )
    for listener in target._event_listeners.values():
        handler = listener.handler
        result = handler()
        if hasattr(result, "__await__"):
            await result


async def toggle_persistence_mode(user: User) -> None:
    """Clicks the persistence mode switch, located by its dedicated class.

    Args:
        user (User): The simulated user.
    """
    target = await _newest(
        lambda: [
            element
            for element in _visible(user, ui.switch)
            if "mf-persistence-mode" in element.classes
        ],
        "persistence mode switch",
    )
    UserInteraction(user, {target}, None).click()


async def fill(user: User, label: str, value: object) -> None:
    """Replaces the value of the input field whose label is a text.

    Args:
        user (User): The simulated user.
        label (str): The label of the field.
        value (object): The new value of the field.
    """
    target = await _newest(lambda: _fields(user, label), f"field '{label}'")
    with user:
        target.value = value


async def value_of(user: User, label: str) -> object:
    """Returns the value of the input field whose label is a text.

    Args:
        user (User): The simulated user.
        label (str): The label of the field.

    Returns:
        object: The current value of the field.
    """
    target = await _newest(lambda: _fields(user, label), f"field '{label}'")
    return target.value


async def wait_for_button(user: User, label: str) -> None:
    """Waits until a button whose text is exactly a label is displayed.

    This is how a test knows that a window opened by an asynchronous handler
    is on screen, before filling its fields.

    Args:
        user (User): The simulated user.
        label (str): The text of the button.
    """
    await _newest(lambda: _buttons(user, label), f"button '{label}'")


def shows_button(user: User, label: str) -> bool:
    """Whether a button whose text is exactly a label is displayed.

    Args:
        user (User): The simulated user.
        label (str): The text of the button.

    Returns:
        bool: `True` when such a button is visible.
    """
    return bool(_buttons(user, label))


async def eventually(condition: Callable[[], bool], timeout: float = 10.0) -> None:
    """Waits until a condition holds, letting the event loop run meanwhile.

    The interface delegates every request to a worker thread, so the effect
    of a click is only visible after a few iterations of the event loop.

    Args:
        condition (Callable[[], bool]): The condition to wait for.
        timeout (float): The maximum waiting time, in seconds. Defaults to
            ten seconds.
    """
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "The expected condition never held."
        await asyncio.sleep(0.02)


async def notified(user: User, message: str, timeout: float = 10.0) -> None:
    """Waits until the user received a notification containing a text.

    Args:
        user (User): The simulated user.
        message (str): The text expected in a notification.
        timeout (float): The maximum waiting time, in seconds. Defaults to
            ten seconds.
    """
    await eventually(lambda: user.notify.contains(message), timeout)


def failure(state: ApplicationState, key: str) -> str:
    """Returns the fixed beginning of a failure message.

    Every failure message ends with the reason given by the server, so only
    the text written before that reason can be predicted.

    Args:
        state (ApplicationState): The state providing the localised texts.
        key (str): The translation key of the failure message.

    Returns:
        str: The beginning of the message.
    """
    return state.translate(key, reason="").strip()
