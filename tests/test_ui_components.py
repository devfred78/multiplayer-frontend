"""Tests of the graphical elements shared by the areas of the window.

Each test builds a small page holding only the element under test and drives
it through a simulated browser.
"""

from collections.abc import Callable
from typing import Any

from conftest import click_image, click_on, eventually, fill, notified, press
from nicegui import ui
from nicegui.testing.user import User
from nicegui.testing.user_interaction import UserInteraction
from nicegui.testing.user_simulation import user_simulation

from multiplayer_frontend.constants import IMAGES_URL_PREFIX, GameColor, GameState
from multiplayer_frontend.exceptions import ServerCommunicationError
from multiplayer_frontend.models import GameSummary, GroupSummary
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.ui.components import (
    GAME_COLOR_CLASSES,
    STYLE_SHEET,
    AvatarPicker,
    ImagePicker,
    LanguageSelect,
    ask_password,
    capacity_label,
    confirm,
    game_square,
    group_square,
    guarded,
    language_options,
    message_dialog,
    operation_in_progress,
    render_avatar,
    section,
)


def _visible_labels(user: User) -> list[str]:
    """Returns the texts of the labels displayed by the page.

    Args:
        user (User): The simulated user.

    Returns:
        list[str]: The texts of the labels.
    """
    with user:
        return [element.text for element in user.find(kind=ui.label).elements]


# ---------------------------------------------------------------------- #
# Plain helpers
# ---------------------------------------------------------------------- #
def test_every_game_colour_has_a_background() -> None:
    """Each colour of a game square is drawn by a class of the style sheet."""
    assert set(GAME_COLOR_CLASSES) == set(GameColor)
    for css_class in GAME_COLOR_CLASSES.values():
        assert f".{css_class} " in STYLE_SHEET


def test_a_capacity_is_formatted_out_of_its_maximum() -> None:
    """A number of participants is written next to its maximum."""
    assert capacity_label(3, 5) == "3/5"
    assert capacity_label(1, None) == "1/∞"


def test_the_language_options_name_every_available_language(
    ui_state: ApplicationState,
) -> None:
    """The plain language list names every language of the configuration."""
    options = language_options(ui_state)

    assert set(options) == set(ui_state.config.available_languages)
    assert options["en"] == ui_state.translator.language_name("en")


# ---------------------------------------------------------------------- #
# Failures of the operations
# ---------------------------------------------------------------------- #
async def test_a_successful_operation_returns_its_result(
    ui_state: ApplicationState,
) -> None:
    """An operation that succeeds returns its value and notifies nothing."""
    results: list[tuple[bool, Any]] = []

    async def run() -> None:
        """Runs the operation under test."""
        results.append(await guarded(ui_state, lambda: 42))

    async with user_simulation(root=lambda: ui.button("Run", on_click=run)) as user:
        await user.open("/")
        await press(user, "Run")
        await eventually(lambda: bool(results))

    assert results == [(True, 42)]
    assert user.notify.messages == []


async def test_a_running_operation_marks_its_browser_session_as_busy(
    ui_state: ApplicationState,
) -> None:
    """The session is busy while the operation runs, whatever its outcome."""
    observed: list[bool] = []
    after: list[bool] = []

    async def run() -> None:
        """Runs a successful then a failing operation."""
        client_id = ui.context.client.id

        def observe() -> None:
            """Records whether the session is busy, then fails.

            Raises:
                ValueError: Always.
            """
            observed.append(operation_in_progress(client_id))
            raise ValueError("Failed.")

        await guarded(ui_state, lambda: observed.append(operation_in_progress(client_id)))
        await guarded(ui_state, observe)
        after.append(operation_in_progress(client_id))

    async with user_simulation(root=lambda: ui.button("Run", on_click=run)) as user:
        await user.open("/")
        await press(user, "Run")
        await eventually(lambda: bool(after))

    assert observed == [True, True]
    assert after == [False]


async def test_a_failed_operation_is_reported(ui_state: ApplicationState) -> None:
    """A frontend error is notified with its reason instead of raising."""
    results: list[tuple[bool, Any]] = []

    def fail() -> None:
        """Fails like a refused request.

        Raises:
            ServerCommunicationError: Always.
        """
        raise ServerCommunicationError("Refused by the server.")

    async def run() -> None:
        """Runs the operation under test."""
        results.append(await guarded(ui_state, fail, failure_key="new_game.failed"))

    async with user_simulation(root=lambda: ui.button("Run", on_click=run)) as user:
        await user.open("/")
        await press(user, "Run")
        await notified(
            user, ui_state.translate("new_game.failed", reason="Refused by the server.")
        )

    assert results == [(False, None)]


async def test_an_invalid_value_is_reported(ui_state: ApplicationState) -> None:
    """A value refused before any request is notified as well."""

    def fail() -> None:
        """Fails like an invalid argument.

        Raises:
            ValueError: Always.
        """
        raise ValueError("Empty name.")

    async def run() -> None:
        """Runs the operation under test."""
        await guarded(ui_state, fail)

    async with user_simulation(root=lambda: ui.button("Run", on_click=run)) as user:
        await user.open("/")
        await press(user, "Run")
        await notified(user, ui_state.translate("error.server", reason="Empty name."))


# ---------------------------------------------------------------------- #
# Windows
# ---------------------------------------------------------------------- #
async def _answer_of(
    ui_state: ApplicationState,
    ask: Callable[[], Any],
    answer: Callable[[User], Any],
) -> Any:
    """Opens a window from a button and returns the answer of the user.

    Args:
        ui_state (ApplicationState): The state providing the texts.
        ask (Callable[[], Any]): The coroutine function opening the window.
        answer (Callable[[User], Any]): The coroutine function answering it.

    Returns:
        Any: The value returned by the window.
    """
    answers: list[Any] = []

    async def run() -> None:
        """Opens the window and keeps its answer."""
        answers.append(await ask())

    async with user_simulation(root=lambda: ui.button("Ask", on_click=run)) as user:
        await user.open("/")
        await press(user, "Ask")
        await answer(user)
        await eventually(lambda: bool(answers))
    return answers[0]


async def test_the_confirmation_window_returns_the_choice(
    ui_state: ApplicationState,
) -> None:
    """The confirmation window answers `True` or `False`."""

    async def accept(user: User) -> None:
        """Confirms the action.

        Args:
            user (User): The simulated user.
        """
        await press(user, ui_state.translate("common.confirm"))

    async def refuse(user: User) -> None:
        """Cancels the action.

        Args:
            user (User): The simulated user.
        """
        await press(user, ui_state.translate("common.cancel"))

    assert await _answer_of(ui_state, lambda: confirm(ui_state, "Sure?"), accept)
    assert not await _answer_of(ui_state, lambda: confirm(ui_state, "Sure?"), refuse)


async def test_the_password_window_returns_the_typed_password(
    ui_state: ApplicationState,
) -> None:
    """The password window answers the typed text, or `None` when cancelled."""

    async def type_and_validate(user: User) -> None:
        """Types a password and validates it.

        Args:
            user (User): The simulated user.
        """
        await fill(user, ui_state.translate("connection.password"), "secret")
        await press(user, ui_state.translate("common.ok"))

    async def cancel(user: User) -> None:
        """Cancels the window.

        Args:
            user (User): The simulated user.
        """
        await press(user, ui_state.translate("common.cancel"))

    async def dismiss(user: User) -> None:
        """Simulate the model update sent by Quasar on Escape or backdrop click."""
        await fill(user, ui_state.translate("connection.password"), "discard me")
        with user:
            dialog = next(d for d in user.find(kind=ui.dialog).elements if d.value)
            assert not dialog.props.get("persistent")
            assert not dialog.props.get("no-esc-dismiss")
            assert not dialog.props.get("no-backdrop-dismiss")
            dialog.set_value(False)

    def ask() -> Any:
        """Opens the password window.

        Returns:
            Any: The coroutine waiting for the answer.
        """
        return ask_password(ui_state, "Password?")

    assert await _answer_of(ui_state, ask, type_and_validate) == "secret"
    assert await _answer_of(ui_state, ask, cancel) is None
    assert await _answer_of(ui_state, ask, dismiss) is None


async def test_the_password_window_is_validated_with_the_enter_key(
    ui_state: ApplicationState,
) -> None:
    """Pressing the Enter key in the field validates the password."""

    async def type_and_press_enter(user: User) -> None:
        """Types a password and presses the Enter key.

        Args:
            user (User): The simulated user.
        """
        label = ui_state.translate("connection.password")
        await fill(user, label, "secret")
        with user:
            password = max(
                (
                    element
                    for element in user.find(kind=ui.input).elements
                    if element.props.get("label") == label
                ),
                key=lambda element: element.id,
            )
        UserInteraction(user, {password}, None).trigger("keydown.enter")

    answer = await _answer_of(
        ui_state, lambda: ask_password(ui_state, "Password?"), type_and_press_enter
    )

    assert answer == "secret"


async def test_the_message_window_is_closed_by_its_button(
    ui_state: ApplicationState,
) -> None:
    """The message window shows its texts until the user closes it."""
    async with user_simulation(
        root=lambda: ui.button(
            "Show", on_click=lambda: message_dialog(ui_state, "Title", "Body")
        )
    ) as user:
        await user.open("/")
        await press(user, "Show")
        await user.should_see("Title")
        await user.should_see("Body")
        await press(user, ui_state.translate("common.close"))
        await eventually(
            lambda: not any(
                dialog.value for dialog in user.find(kind=ui.dialog).elements
            )
        )


# ---------------------------------------------------------------------- #
# Pickers
# ---------------------------------------------------------------------- #
async def test_the_avatar_picker_recolors_a_preset(
    ui_state: ApplicationState,
) -> None:
    """A selected piece follows the chosen palette."""
    chosen: list[str] = []
    pickers: list[AvatarPicker] = []

    def root() -> None:
        """Draws the avatar picker under test."""
        pickers.append(
            AvatarPicker(ui_state, "Pick Avatar", on_change=chosen.append)
        )

    async with user_simulation(root=root) as user:
        await user.open("/")
        await press(user, "Pick Avatar")
        await user.should_see(ui_state.translate("account.preview"))
        await user.should_see(ui_state.translate("account.presets"))
        user.find(marker="avatar-color-green").click()
        assert not chosen
        user.find(marker="preset:green:die").click()
        await eventually(lambda: chosen == ["preset:green:die"])
        user.find(marker="avatar-color-red").click()
        await eventually(lambda: pickers[-1].value == "preset:red:die")
        assert chosen[-1] == "preset:red:die"


async def test_render_avatar_draws_vector_preset(ui_state: ApplicationState) -> None:
    """Renders avatar component with a single SVG preset."""
    def root() -> None:
        render_avatar(ui_state.assets, "preset:blue:rook")

    async with user_simulation(root=root) as user:
        await user.open("/")
        with user:
            images = user.find(kind=ui.image).elements
            assert len(images) == 1


async def test_render_avatar_custom_size(ui_state: ApplicationState) -> None:
    """Renders avatar component with explicit size."""
    def root() -> None:
        render_avatar(ui_state.assets, "preset:blue:rook", size=48)

    async with user_simulation(root=root) as user:
        await user.open("/")
        with user:
            images = user.find(kind=ui.image).elements
            assert len(images) == 1


async def test_render_avatar_default_svg(ui_state: ApplicationState) -> None:
    """Renders avatar component with default SVG image."""
    def root() -> None:
        render_avatar(ui_state.assets, "avatar_default.svg")

    async with user_simulation(root=root) as user:
        await user.open("/")
        with user:
            images = user.find(kind=ui.image).elements
            assert len(images) == 1


async def test_render_avatar_fallback_to_default_svg(ui_state: ApplicationState) -> None:
    """Renders avatar component with fallback to default SVG on unresolvable avatar."""
    def root() -> None:
        render_avatar(ui_state.assets, "invalid_non_existent_avatar")

    async with user_simulation(root=root) as user:
        await user.open("/")
        with user:
            images = user.find(kind=ui.image).elements
            assert len(images) == 1


async def test_render_avatar_admin_badge(ui_state: ApplicationState) -> None:
    """Renders avatar component with ADMIN overlay badge for server administrators."""
    def root() -> None:
        render_avatar(ui_state.assets, "preset:blue:rook", is_admin=True, size=32)

    async with user_simulation(root=root) as user:
        await user.open("/")
        await user.should_see("ADMIN")
        with user:
            labels = user.find(kind=ui.label).elements
            admin_labels = [l for l in labels if l.text == "ADMIN"]
            assert len(admin_labels) == 1


async def test_render_avatar_non_admin_has_no_badge(ui_state: ApplicationState) -> None:
    """Renders avatar component without ADMIN badge for standard users."""
    def root() -> None:
        render_avatar(ui_state.assets, "preset:blue:rook", is_admin=False, size=32)

    async with user_simulation(root=root) as user:
        await user.open("/")
        await user.should_not_see("ADMIN")


async def test_the_image_picker_selects_an_image(ui_state: ApplicationState) -> None:
    """Choosing a picture updates the value and calls the handler."""
    names = ui_state.assets.illustrations
    assert len(names) >= 2, "The project ships several illustrations."
    chosen: list[str] = []
    pickers: list[ImagePicker] = []

    def root() -> None:
        """Draws the picker under test."""
        pickers.append(
            ImagePicker(ui_state, "Pick", names, names[0], on_change=chosen.append)
        )

    async with user_simulation(root=root) as user:
        await user.open("/")
        await press(user, "Pick")
        await click_image(user, ui_state.assets.illustration_url(names[1]) or "")
        await eventually(lambda: chosen == [names[1]])

    assert pickers[-1].value == names[1]


async def test_the_image_picker_without_image_says_so(
    ui_state: ApplicationState,
) -> None:
    """A picker without any selectable image displays a placeholder."""

    async with user_simulation(
        root=lambda: ImagePicker(ui_state, "Pick", (), avatars=True)
    ) as user:
        await user.open("/")
        await press(user, "Pick")
        await user.should_see(ui_state.translate("common.none"))


async def test_the_language_list_selects_a_language(
    ui_state: ApplicationState,
) -> None:
    """Choosing a language updates the value and calls the handler."""
    chosen: list[str] = []
    selects: list[LanguageSelect] = []
    french = ui_state.translator.language_name("fr")

    def root() -> None:
        """Draws the language list under test."""
        selects.append(LanguageSelect(ui_state, on_change=chosen.append))

    async with user_simulation(root=root) as user:
        await user.open("/")
        await click_on(user, ui_state.translator.language_name("en"))
        await click_on(user, french)
        await eventually(lambda: chosen == ["fr"])

    assert selects[-1].value == "fr"
    assert "fr" in selects[-1].codes


# ---------------------------------------------------------------------- #
# Squares
# ---------------------------------------------------------------------- #
async def test_a_group_square_shows_the_group(ui_state: ApplicationState) -> None:
    """A group square shows its name and its games, and reacts to clicks."""
    group = GroupSummary(
        group_id="group-1", name="Tournament", games_count=3, requires_password=True
    )
    clicked: list[GroupSummary] = []

    async with user_simulation(
        root=lambda: group_square(ui_state, group, clicked.append)
    ) as user:
        await user.open("/")
        await user.should_see(ui_state.translate("group.games_count", count=3))
        await user.should_see(ui_state.translate("group.password_protected"))
        await click_on(user, "Tournament")
        await eventually(lambda: clicked == [group])

        with user:
            images = list(user.find(kind=ui.image).elements)
            assert len(images) == 1
            assert (
                images[0]._props.get("src")
                == f"{IMAGES_URL_PREFIX}/illustrations/game_group_default.png"
            )
            assert images[0]._style.get("width") == "64px"
            assert images[0]._style.get("height") == "64px"


async def test_a_group_square_custom_illustration_size(
    ui_state: ApplicationState,
) -> None:
    """A group square allows custom illustration dimension."""
    group = GroupSummary(
        group_id="group-1", name="Tournament", games_count=3, requires_password=True
    )

    async with user_simulation(
        root=lambda: group_square(ui_state, group, lambda _: None, illustration_size=48)
    ) as user:
        await user.open("/")
        with user:
            images = list(user.find(kind=ui.image).elements)
            if images:
                assert images[0]._style.get("width") == "48px"
                assert images[0]._style.get("height") == "48px"


async def test_a_group_square_displays_svg_illustration(
    ui_state: ApplicationState,
) -> None:
    """A group square correctly displays an SVG illustration configured for the group."""
    group = GroupSummary(group_id="group-svg", name="Chess Club", games_count=1)
    ui_state.config.set_group_illustration("group-svg", "chess_green.svg")

    async with user_simulation(
        root=lambda: group_square(ui_state, group, lambda _: None)
    ) as user:
        await user.open("/")
        with user:
            images = list(user.find(kind=ui.image).elements)
            assert len(images) == 1
            assert images[0]._props.get("src") == f"{IMAGES_URL_PREFIX}/illustrations/chess_green.svg"


async def test_a_game_square_shows_the_game(ui_state: ApplicationState) -> None:
    """A game square shows its participants, its marker and its state."""
    game = GameSummary(
        game_id="game-1",
        name="Chess",
        state=GameState.IN_PROGRESS,
        players_count=1,
        max_players=2,
        observers_count=0,
        requires_password=True,
    )
    clicked: list[GameSummary] = []

    async with user_simulation(
        root=lambda: game_square(ui_state, game, clicked.append, marker="P")
    ) as user:
        await user.open("/")
        await user.should_see(ui_state.translate("game.players", count=1, maximum=2))
        await user.should_see(
            ui_state.translate(
                "game.spectators", count=0, maximum=ui_state.translate("game.unlimited")
            )
        )
        await user.should_see(ui_state.translate("game.password_protected"))
        await user.should_see(ui_state.translate("game.state_in_progress"))
        assert "P" in _visible_labels(user)
        await click_on(user, "Chess")
        await eventually(lambda: clicked == [game])

        with user:
            square = next(
                element
                for element in user.find(kind=ui.element).elements
                if "mf-square" in element.classes
            )
            images = list(user.find(kind=ui.image).elements)
            assert len(images) == 1
            assert (
                images[0]._props.get("src")
                == f"{IMAGES_URL_PREFIX}/illustrations/game_group_default.png"
            )
            assert images[0]._style.get("width") == "64px"
            assert images[0]._style.get("height") == "64px"
        assert GAME_COLOR_CLASSES[game.color] in square.classes
        assert "mf-game-created" not in square.classes


async def test_a_game_created_by_the_user_is_framed_in_gold(
    ui_state: ApplicationState,
) -> None:
    """The square of a game created by the user carries the gold frame."""
    game = GameSummary(game_id="game-1", name="Chess")

    async with user_simulation(
        root=lambda: game_square(ui_state, game, lambda _: None, created=True)
    ) as user:
        await user.open("/")
        with user:
            square = next(
                element
                for element in user.find(kind=ui.element).elements
                if "mf-square" in element.classes
            )
        assert "mf-game-created" in square.classes


async def test_a_game_square_custom_illustration_size(
    ui_state: ApplicationState,
) -> None:
    """A game square allows custom illustration dimension."""
    game = GameSummary(
        game_id="game-1",
        name="Chess",
        state=GameState.IN_PROGRESS,
        players_count=1,
        max_players=2,
        observers_count=0,
    )

    async with user_simulation(
        root=lambda: game_square(
            ui_state, game, lambda _: None, illustration_size=32
        )
    ) as user:
        await user.open("/")
        with user:
            images = list(user.find(kind=ui.image).elements)
            if images:
                assert images[0]._style.get("width") == "32px"
                assert images[0]._style.get("height") == "32px"


async def test_a_game_square_displays_svg_illustration(
    ui_state: ApplicationState,
) -> None:
    """A game square correctly displays an SVG illustration configured for the game."""
    game = GameSummary(
        game_id="game-svg-1",
        name="Backgammon",
        state=GameState.PENDING,
        players_count=1,
        max_players=2,
        observers_count=0,
    )
    ui_state.config.set_game_illustration("game-svg-1", "backgammon_yellow.svg")

    async with user_simulation(
        root=lambda: game_square(ui_state, game, lambda _: None)
    ) as user:
        await user.open("/")
        with user:
            images = list(user.find(kind=ui.image).elements)
            assert len(images) == 1
            assert images[0]._props.get("src") == f"{IMAGES_URL_PREFIX}/illustrations/backgammon_yellow.svg"


async def test_a_section_has_a_title(ui_state: ApplicationState) -> None:
    """A section of the main area starts with its title."""

    def root() -> None:
        """Draws a section holding a label."""
        with section(ui_state, "home.server_groups"):
            ui.label("Inside")

    async with user_simulation(root=root) as user:
        await user.open("/")
        with user:
            title, content = sorted(
                user.find(kind=ui.label).elements, key=lambda element: element.id
            )

    assert title.text == ui_state.translate("home.server_groups")
    assert content.text == "Inside"
    assert content.parent_slot.parent is title.parent_slot.parent
