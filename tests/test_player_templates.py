"""Tests of the player creation templates and of the player creation form.

The pure rules (models, conversions of the editor and of the form) are tested
on their own. The exchanges and the interface are tested against a real
`multiplayer.server.GameServer`, offering the revision 2.1 of the protocol.
"""

from typing import Any

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    click_on,
    eventually,
    failure,
    fill,
    notified,
    press,
    shows_button,
    tick,
    unique_name,
    value_of,
    wait_for_button,
)
from nicegui.testing.user import User

from multiplayer_frontend.constants import (
    AccessLevel,
    GameState,
    MainAreaMode,
    OptionKind,
    OptionTarget,
    ParticipationRole,
)
from multiplayer_frontend.exceptions import ServerCommunicationError
from multiplayer_frontend.models import (
    GameSummary,
    OptionDefinition,
    ServerConfig,
)
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.viewmodel import (
    GameActionKind,
    OptionDraft,
    OptionDraftError,
    available_choices,
    build_option,
    build_options,
    draft_from_option,
    form_value,
    form_value_problem,
    game_actions,
)

# Options of the template used by the exchanges with the server: a unique
# colour stored in the static state, and the name of the player.
COLOUR = OptionDefinition(
    kind=OptionKind.LIST,
    name="Colour",
    choices=("white", "black"),
    unicity=True,
    target=OptionTarget.STATIC,
)
NICKNAME = OptionDefinition(
    kind=OptionKind.TEXT,
    name="Nickname",
    default="%%USERNAME%%",
    target=OptionTarget.ATTRIBUTE,
    attribute="name",
)


def _option(entries: Any, name: str) -> Any:
    """Returns the factory option named after a text.

    Args:
        entries (Any): The options of a game factory.
        name (str): The name of the option.

    Returns:
        Any: The matching factory option.
    """
    return next(entry for entry in entries if entry.option.name == name)


# ---------------------------------------------------------------------- #
# Models
# ---------------------------------------------------------------------- #
def test_an_option_is_read_from_the_server_and_sent_back() -> None:
    """An option read from the server is sent back without its identity."""
    option = OptionDefinition.from_payload(
        {
            "option_id": "id-1",
            "type": "RANGE",
            "name": "Level",
            "description": "Difficulty",
            "default": "%%RANDOM_NUMBER%%",
            "min": 1,
            "max": 5,
            "step": 1,
            "choices": [],
            "unicity": False,
            "hide": True,
            "target": "DYNAMIC",
            "attribute": None,
            "key": "Level",
        }
    )

    assert option.kind is OptionKind.RANGE
    assert option.target is OptionTarget.DYNAMIC
    assert option.attribute is None
    assert option.option_id == "id-1"
    assert option.hide
    assert option.is_integer
    assert option.to_payload() == {
        "type": "RANGE",
        "name": "Level",
        "description": "Difficulty",
        "default": "%%RANDOM_NUMBER%%",
        "unicity": False,
        "hide": True,
        "target": "DYNAMIC",
        "min": 1,
        "max": 5,
        "step": 1,
    }


def test_an_option_giving_the_name_of_the_player_names_its_attribute() -> None:
    """An option targeting an attribute targets the name of the player."""
    payload = NICKNAME.to_payload()

    assert payload["attribute"] == "name"
    assert payload["hide"] is False
    assert "choices" not in payload
    assert OptionDefinition.from_payload(payload).attribute == "name"


def test_a_decimal_step_makes_a_decimal_option() -> None:
    """A decimal step makes the values of a numeric option decimal."""
    option = OptionDefinition(kind=OptionKind.RANGE, name="Speed", step=0.5)

    assert not option.is_integer


def test_a_game_tells_whether_it_has_a_player_factory() -> None:
    """The listing of a game tells whether it has a player creation form."""
    assert GameSummary.from_payload(
        {"game_id": "g", "name": "n", "has_player_factory": True}
    ).has_player_factory
    assert not GameSummary.from_payload({"game_id": "g", "name": "n"}).has_player_factory


# ---------------------------------------------------------------------- #
# Template editor
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("draft", "expected"),
    [
        (
            OptionDraft(kind=OptionKind.CHECK, name="Ready", default="true"),
            OptionDefinition(kind=OptionKind.CHECK, name="Ready", default=True),
        ),
        (
            OptionDraft(
                kind=OptionKind.RANGE,
                name="Level",
                minimum="1",
                maximum="2,5",
                step="0.5",
                default="1.5",
            ),
            OptionDefinition(
                kind=OptionKind.RANGE,
                name="Level",
                min_value=1,
                max_value=2.5,
                step=0.5,
                default=1.5,
            ),
        ),
        (
            OptionDraft(
                kind=OptionKind.RANGE,
                name="Seat",
                minimum="1",
                maximum="4",
                default="%%RANDOM_NUMBER%%",
            ),
            OptionDefinition(
                kind=OptionKind.RANGE,
                name="Seat",
                min_value=1,
                max_value=4,
                default="%%RANDOM_NUMBER%%",
            ),
        ),
        (
            OptionDraft(
                kind=OptionKind.LIST,
                name=" Colour ",
                choices=["white", " black "],
                unicity=True,
                target=OptionTarget.ATTRIBUTE,
            ),
            OptionDefinition(
                kind=OptionKind.LIST,
                name="Colour",
                choices=("white", "black"),
                unicity=True,
                target=OptionTarget.ATTRIBUTE,
                attribute="name",
            ),
        ),
        (
            OptionDraft(kind=OptionKind.TEXT, name="Motto", default="Player %%RANDOM_NUMBER%%"),
            OptionDefinition(
                kind=OptionKind.TEXT, name="Motto", default="Player %%RANDOM_NUMBER%%"
            ),
        ),
    ],
)
def test_an_option_of_the_editor_is_converted(
    draft: OptionDraft, expected: OptionDefinition
) -> None:
    """Each type of option typed in the editor becomes a definition.

    Args:
        draft (OptionDraft): The typed option.
        expected (OptionDefinition): The expected definition.
    """
    assert build_option(draft) == expected


@pytest.mark.parametrize(
    ("draft", "key"),
    [
        (OptionDraft(name="  "), "templates.error_name_required"),
        (
            OptionDraft(kind=OptionKind.CHECK, name="c", target=OptionTarget.ATTRIBUTE),
            "templates.error_target",
        ),
        (OptionDraft(kind=OptionKind.RANGE, name="r", minimum="x"), "templates.error_number"),
        (OptionDraft(kind=OptionKind.RANGE, name="r", step="0"), "templates.error_step"),
        (
            OptionDraft(kind=OptionKind.RANGE, name="r", minimum="5", maximum="1"),
            "templates.error_bounds",
        ),
        (OptionDraft(kind=OptionKind.LIST, name="l"), "templates.error_choices"),
        (
            OptionDraft(kind=OptionKind.LIST, name="l", choices=["a", "a"]),
            "templates.error_duplicate_choice",
        ),
    ],
)
def test_an_inconsistent_option_of_the_editor_is_refused(
    draft: OptionDraft, key: str
) -> None:
    """An inconsistent option is refused with the reason of the refusal.

    Args:
        draft (OptionDraft): The typed option.
        key (str): The expected translation key of the reason.
    """
    with pytest.raises(OptionDraftError) as raised:
        build_option(draft, 3)
    assert raised.value.key == key
    assert raised.value.index == 3


def test_two_options_cannot_share_a_name() -> None:
    """The name of an option is its key, so two options cannot share it."""
    with pytest.raises(OptionDraftError) as raised:
        build_options([OptionDraft(name="a"), OptionDraft(name="a")])
    assert raised.value.key == "templates.error_duplicate_name"
    assert raised.value.index == 2


@pytest.mark.parametrize(
    "option",
    [
        COLOUR,
        NICKNAME,
        OptionDefinition(kind=OptionKind.CHECK, name="Ready", default=False),
        OptionDefinition(
            kind=OptionKind.RANGE, name="Level", min_value=0, max_value=1, step=0.25
        ),
        OptionDefinition(kind=OptionKind.TEXT, name="Secret", hide=True),
    ],
)
def test_an_option_of_a_template_is_edited_unchanged(option: OptionDefinition) -> None:
    """An option read from a template is saved back unchanged.

    Args:
        option (OptionDefinition): The option of the template.
    """
    assert build_option(draft_from_option(option)) == option


# ---------------------------------------------------------------------- #
# Player creation form
# ---------------------------------------------------------------------- #
def test_the_values_of_the_form_are_converted() -> None:
    """The fields of the form give values of the type of their option."""
    integer = OptionDefinition(kind=OptionKind.RANGE, name="n")
    decimal = OptionDefinition(kind=OptionKind.RANGE, name="d", step=0.5)

    assert form_value(integer, 3.0) == 3
    assert isinstance(form_value(integer, 3.0), int)
    assert form_value(decimal, 3) == 3.0
    assert isinstance(form_value(decimal, 3), float)
    assert form_value(integer, None) is None
    assert form_value(OptionDefinition(kind=OptionKind.CHECK, name="c"), None) is False
    assert form_value(NICKNAME, None) == ""
    assert form_value(COLOUR, None) is None


def test_the_values_of_the_form_are_checked() -> None:
    """A missing, taken, out-of-range or off-step value is refused."""
    level = OptionDefinition(
        kind=OptionKind.RANGE, name="n", min_value=0, max_value=10, step=2, unicity=True
    )

    assert form_value_problem(COLOUR, None, ()) == "player_form.error_required"
    assert form_value_problem(COLOUR, "red", ()) == "player_form.error_required"
    assert form_value_problem(COLOUR, "white", ("white",)) == "player_form.error_taken"
    assert form_value_problem(COLOUR, "black", ("white",)) is None
    assert form_value_problem(level, 12, ()) == "player_form.error_range"
    assert form_value_problem(level, 3, ()) == "player_form.error_step"
    assert form_value_problem(level, 4, (4.0,)) == "player_form.error_taken"
    assert form_value_problem(level, 4, ()) is None


def test_the_taken_choices_are_left_out() -> None:
    """A unique list option only offers the choices still available."""
    shared = OptionDefinition(kind=OptionKind.LIST, name="l", choices=("a", "b"))

    assert available_choices(COLOUR, ("white",)) == ["black"]
    assert available_choices(shared, ("a",)) == ["a", "b"]


def test_a_game_with_a_form_needs_an_authenticated_player() -> None:
    """The server reserves the player creation form to authenticated users."""
    game = GameSummary(game_id="g", name="n", has_player_factory=True)
    config = ServerConfig(unauthenticated_player_join_allowed=True)

    assert GameActionKind.PLAY not in game_actions(game, AccessLevel.BASE, config)
    assert GameActionKind.PLAY in game_actions(game, AccessLevel.PLAYER, config)


# ---------------------------------------------------------------------- #
# Exchanges with the server
# ---------------------------------------------------------------------- #
def test_the_server_announces_the_templates(admin_session: FrontendSession) -> None:
    """A server of revision 2.1 offers the player creation templates."""
    assert admin_session.supports_player_factory


def test_a_disconnected_session_offers_no_template(session: FrontendSession) -> None:
    """A disconnected session refuses the template requests without sending them."""
    assert not session.supports_player_factory
    with pytest.raises(ServerCommunicationError) as raised:
        session.list_factory_templates()
    assert raised.value.error_code == "UNSUPPORTED_FEATURE"


def test_a_template_is_created_read_updated_and_deleted(
    admin_session: FrontendSession,
) -> None:
    """A server administrator manages the whole life of a template."""
    name = unique_name("template")
    template_id = admin_session.create_factory_template(name, [COLOUR, NICKNAME])

    listed = {item.template_id: item for item in admin_session.list_factory_templates()}
    assert listed[template_id].name == name
    assert listed[template_id].options_count == 2
    read = admin_session.get_factory_template(template_id)
    assert [option.name for option in read.options] == ["Colour", "Nickname"]
    assert read.options[0].choices == ("white", "black")
    assert read.options[1].target is OptionTarget.ATTRIBUTE

    admin_session.update_factory_template(
        template_id, name=f"{name}-v2", options=[COLOUR]
    )
    updated = admin_session.get_factory_template(template_id)
    assert updated.name == f"{name}-v2"
    assert [option.name for option in updated.options] == ["Colour"]

    admin_session.delete_factory_template(template_id)
    assert template_id not in {
        item.template_id for item in admin_session.list_factory_templates()
    }


def test_an_invalid_option_is_refused_by_the_server(
    admin_session: FrontendSession,
) -> None:
    """The server checks the rules the editor leaves to it."""
    misplaced = OptionDefinition(
        kind=OptionKind.TEXT, name="Bad", default="%%RANDOM_CHOICE%%"
    )

    with pytest.raises(ServerCommunicationError):
        admin_session.create_factory_template(unique_name("template"), [misplaced])


def test_a_template_needs_an_administrator(
    connected_session: FrontendSession,
) -> None:
    """A basic connection may list the templates but not create one."""
    assert isinstance(connected_session.list_factory_templates(), list)
    with pytest.raises(ServerCommunicationError):
        connected_session.create_factory_template(unique_name("template"), [COLOUR])


def test_a_game_is_joined_through_its_player_creation_form(
    running_server: ServerHandle,
    state_factory: Any,
) -> None:
    """Players created from the form hold their values, kept unique."""
    admin = state_factory(None)
    other = FrontendSession()
    try:
        admin.connect(running_server.host, running_server.port)
        admin.login(ADMIN_USERNAME, ADMIN_PASSWORD)
        other_name = unique_name("other")
        admin.create_account(other_name, "password")
        template_id = admin.save_factory_template(
            None, unique_name("template"), [COLOUR, NICKNAME]
        )
        assert template_id in {item.template_id for item in admin.factory_templates}
        game_id = admin.create_game(
            unique_name("game"), max_players=2, factory_template_id=template_id
        )
        game = admin.game(game_id)
        assert game is not None and game.has_player_factory

        other.connect(running_server.host, running_server.port)
        other.login(other_name, "password")
        other.get_game_factory(game_id)

        factory = admin.game_factory(game_id)
        colour = _option(factory.options, "Colour")
        nickname = _option(factory.options, "Nickname")
        assert nickname.proposed_value == ADMIN_USERNAME
        assert colour.proposed_value == "white"
        assert colour.exclusions == ()

        admin.join_game_with_factory(
            game_id,
            {
                colour.option.option_id: "white",
                nickname.option.option_id: "The admin",
            },
        )
        assert admin.participation(game_id) is ParticipationRole.PLAYER
        assert any(
            player.name == "The admin" for player, _ in admin.participants(game_id) or []
        )

        # The other session was told that the white colour is taken.
        def announced() -> bool:
            """Whether the other session received the new exclusions."""
            pending.extend(other.pop_notifications())
            return any(
                message.get("type") == "GAME_FACTORY_UPDATED" for message in pending
            )

        pending: list[dict[str, Any]] = []
        _wait(announced)
        watcher = state_factory(None)
        watcher.apply_notifications(pending)
        assert watcher.factory_exclusions(game_id)[colour.option.option_id] == (
            "white",
        )
        assert watcher.factory_revision == 1

        theirs = other.get_game_factory(game_id)
        their_colour = _option(theirs.options, "Colour")
        assert their_colour.exclusions == ("white",)
        assert their_colour.proposed_value == "black"
        with pytest.raises(ServerCommunicationError):
            other.join_game_with_factory(
                game_id, {their_colour.option.option_id: "white"}
            )
        player_id = other.join_game_with_factory(
            game_id, {their_colour.option.option_id: "black"}
        )
        assert other.player_of_game(game_id) == player_id
    finally:
        other.disconnect()
        admin.disconnect()


def _wait(condition: Any, timeout: float = 5.0) -> None:
    """Waits until a condition holds, for the exchanges outside the interface.

    Args:
        condition (Any): The callable returning whether the condition holds.
        timeout (float): The maximum waiting time, in seconds.
    """
    import time

    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "The expected condition never held."
        time.sleep(0.02)


# ---------------------------------------------------------------------- #
# User interface
# ---------------------------------------------------------------------- #
async def _open_templates(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Opens the "Player creation template" mode as a server administrator.

    Args:
        ui_user (User): The simulated user.
        ui_state (ApplicationState): The state displayed by the window.
        running_server (ServerHandle): The running server.
    """
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("menu.player_templates"))
    await ui_user.should_see(ui_state.translate("templates.intro"))


async def test_the_menu_opens_the_player_templates(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The menu of an administrator opens the player creation templates."""
    await _open_templates(ui_user, ui_state, running_server)

    assert ui_state.mode is MainAreaMode.PLAYER_TEMPLATES
    await ui_user.should_see(ui_state.translate("templates.no_template"))


async def test_the_player_templates_are_refused_below_the_administration_level(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The templates are not managed below the administration level."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.mode = MainAreaMode.PLAYER_TEMPLATES
    await ui_user.open("/")

    await ui_user.should_see(ui_state.translate("error.permission_denied"))
    assert not shows_button(ui_user, ui_state.translate("menu.player_templates"))


async def test_a_template_is_created_from_the_editor(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The editor creates a template with a unique, hidden list option."""
    await _open_templates(ui_user, ui_state, running_server)
    name = unique_name("template")

    await press(ui_user, ui_state.translate("templates.create"))
    await fill(ui_user, ui_state.translate("templates.name"), name)
    await press(ui_user, ui_state.translate("templates.add_option"))
    await fill(ui_user, ui_state.translate("option.kind"), OptionKind.LIST.value)
    await fill(ui_user, ui_state.translate("option.name"), "Colour")
    await fill(ui_user, ui_state.translate("option.choices"), "white\nblack\n")
    await tick(ui_user, ui_state.translate("option.unicity"))
    await tick(ui_user, ui_state.translate("option.hide"))
    await press(ui_user, ui_state.translate("common.save"))

    await notified(ui_user, ui_state.translate("templates.saved", name=name))
    created = next(item for item in ui_state.factory_templates if item.name == name)
    template = ui_state.factory_template(created.template_id)
    assert template.options == (
        OptionDefinition(
            kind=OptionKind.LIST,
            name="Colour",
            choices=("white", "black"),
            unicity=True,
            hide=True,
            option_id=template.options[0].option_id,
            key="Colour",
        ),
    )
    await ui_user.should_see(name)


async def test_an_inconsistent_option_is_reported_by_the_editor(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An option without a name is reported without any request."""
    await _open_templates(ui_user, ui_state, running_server)

    await press(ui_user, ui_state.translate("templates.create"))
    await fill(ui_user, ui_state.translate("templates.name"), unique_name("template"))
    await press(ui_user, ui_state.translate("templates.add_option"))
    await press(ui_user, ui_state.translate("common.save"))

    await notified(
        ui_user,
        ui_state.translate(
            "templates.invalid_option",
            index=1,
            reason=ui_state.translate("templates.error_name_required"),
        ),
    )
    assert ui_state.factory_templates == []


async def test_a_template_is_edited_then_deleted(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An existing template is renamed, then deleted after confirmation."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    name = unique_name("template")
    template_id = ui_state.save_factory_template(None, name, [COLOUR])
    await _open_templates(ui_user, ui_state, running_server)

    await press(ui_user, ui_state.translate("templates.edit"))
    await wait_for_button(ui_user, ui_state.translate("templates.add_option"))
    await fill(ui_user, ui_state.translate("templates.name"), f"{name}-v2")
    await press(ui_user, ui_state.translate("common.save"))
    await notified(ui_user, ui_state.translate("templates.saved", name=f"{name}-v2"))
    edited = ui_state.factory_template(template_id)
    assert edited.name == f"{name}-v2"
    assert [option.choices for option in edited.options] == [("white", "black")]

    await press(ui_user, ui_state.translate("common.delete"))
    await press(ui_user, ui_state.translate("common.confirm"))
    await notified(ui_user, ui_state.translate("templates.deleted", name=f"{name}-v2"))
    assert ui_state.factory_templates == []


async def test_a_game_is_created_with_a_template(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new game area offers the templates of the server."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    template_id = ui_state.save_factory_template(None, unique_name("template"), [COLOUR])
    await ui_user.open("/")
    name = unique_name("game")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), "")
    await fill(ui_user, ui_state.translate("new_game.name"), name)
    await fill(ui_user, ui_state.translate("new_game.player_template"), template_id)
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_game.created", name=name))
    await eventually(lambda: any(game.name == name for game in ui_state.games))
    created = next(game for game in ui_state.games if game.name == name)
    assert created.has_player_factory


async def test_playing_a_game_with_a_template_fills_the_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Playing a game with a template creates the player from its form."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    template_id = ui_state.save_factory_template(
        None, unique_name("template"), [COLOUR, NICKNAME]
    )
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2, factory_template_id=template_id)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await ui_user.should_see(ui_state.translate("game.player_form"))
    await press(ui_user, ui_state.translate("game.play"))
    await ui_user.should_see(ui_state.translate("player_form.title", name=name))
    await fill(ui_user, "Colour", "black")
    await fill(ui_user, "Nickname", "Black knight")
    await press(ui_user, ui_state.translate("player_form.join"))

    await ui_user.should_see(
        ui_state.translate("game.simulated_player_title"), retries=50
    )
    assert ui_state.participation(game_id) is ParticipationRole.PLAYER
    assert any(
        player.name == "Black knight"
        for player, _ in ui_state.participants(game_id) or []
    )
    game = ui_state.game(game_id)
    assert game is not None and game.state is GameState.PENDING


async def test_a_hidden_option_is_left_out_of_the_player_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """An option marked as hidden is not displayed when creating a player."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    hidden = OptionDefinition(
        kind=OptionKind.TEXT, name="Secret", default="hidden", hide=True
    )
    template_id = ui_state.save_factory_template(
        None, unique_name("template"), [COLOUR, hidden]
    )
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2, factory_template_id=template_id)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.play"))
    await ui_user.should_see(ui_state.translate("player_form.title", name=name))
    await ui_user.should_see("Colour")
    await ui_user.should_not_see("Secret")
    await fill(ui_user, "Colour", "black")
    await press(ui_user, ui_state.translate("player_form.join"))

    await ui_user.should_see(
        ui_state.translate("game.simulated_player_title"), retries=50
    )
    player = next(player for player, _ in ui_state.participants(game_id) or [])
    values = {option.name: option.value for option in player.options}
    assert values["Secret"] == "hidden"


async def test_the_game_details_show_the_first_two_player_option_values(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """Each player displays the first two visible options not holding its name."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    hidden = OptionDefinition(
        kind=OptionKind.TEXT, name="Secret", default="hidden", hide=True
    )
    character_class = OptionDefinition(
        kind=OptionKind.LIST,
        name="Class",
        choices=("mage", "rogue"),
        target=OptionTarget.STATIC,
    )
    template_id = ui_state.save_factory_template(
        None, unique_name("template"), [hidden, COLOUR, NICKNAME, character_class]
    )
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2, factory_template_id=template_id)
    factory = ui_state.game_factory(game_id)
    option_ids = {
        entry.option.name: entry.option.option_id for entry in factory.options
    }
    ui_state.join_game_with_factory(
        game_id,
        {
            option_ids["Colour"]: "black",
            option_ids["Nickname"]: "Black knight",
            option_ids["Class"]: "mage",
        },
    )
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")

    await click_on(ui_user, name)

    await ui_user.should_see("Colour: black")
    await ui_user.should_see("Class: mage")
    await ui_user.should_not_see("Nickname: Black knight")
    await ui_user.should_not_see("Secret: hidden")


async def test_a_taken_value_is_refused_by_the_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A unique value already taken is reported without any request."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    unique_nickname = OptionDefinition(
        kind=OptionKind.TEXT, name="Nickname", unicity=True
    )
    template_id = ui_state.save_factory_template(
        None, unique_name("template"), [unique_nickname]
    )
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=3, factory_template_id=template_id)
    factory = ui_state.game_factory(game_id)
    ui_state.join_game_with_factory(game_id, {factory.options[0].option.option_id: "Ace"})
    ui_state.leave_game(game_id)
    other = FrontendSession()
    try:
        other_name = unique_name("other")
        ui_state.create_account(other_name, "password")
        other.connect(running_server.host, running_server.port)
        other.login(other_name, "password")
        theirs = other.get_game_factory(game_id)
        other.join_game_with_factory(game_id, {theirs.options[0].option.option_id: "Ace2"})
        ui_state.orphan_games_expanded = True
        await ui_user.open("/")

        await click_on(ui_user, name)
        await press(ui_user, ui_state.translate("game.play"))
        await ui_user.should_see(
            ui_state.translate("player_form.taken", values="Ace2")
        )
        await fill(ui_user, "Nickname", "Ace2")
        await press(ui_user, ui_state.translate("player_form.join"))

        await notified(
            ui_user,
            ui_state.translate(
                "player_form.invalid",
                name="Nickname",
                reason=ui_state.translate("player_form.error_taken"),
            ),
        )
        assert ui_state.participation(game_id) is None
    finally:
        other.disconnect()


async def test_the_form_follows_the_values_taken_meanwhile(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A choice taken by another player while the form is open is replaced."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    template_id = ui_state.save_factory_template(None, unique_name("template"), [COLOUR])
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=2, factory_template_id=template_id)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.play"))
    await ui_user.should_see(ui_state.translate("player_form.title", name=name))
    assert await value_of(ui_user, "Colour") == "white"

    other = FrontendSession()
    try:
        other_name = unique_name("other")
        ui_state.create_account(other_name, "password")
        other.connect(running_server.host, running_server.port)
        other.login(other_name, "password")
        theirs = other.get_game_factory(game_id)
        other.join_game_with_factory(game_id, {theirs.options[0].option.option_id: "white"})

        await notified(ui_user, ui_state.translate("player_form.value_taken"))
        assert await value_of(ui_user, "Colour") == "black"
        await press(ui_user, ui_state.translate("player_form.join"))
        await ui_user.should_see(
            ui_state.translate("game.simulated_player_title"), retries=50
        )
        assert ui_state.participation(game_id) is ParticipationRole.PLAYER
    finally:
        other.disconnect()


async def test_a_refused_player_is_reported_by_the_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A player refused by the server is reported, the form staying open."""
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)
    template_id = ui_state.save_factory_template(None, unique_name("template"), [COLOUR])
    name = unique_name("game")
    game_id = ui_state.create_game(name, max_players=1, factory_template_id=template_id)
    ui_state.orphan_games_expanded = True
    await ui_user.open("/")
    await click_on(ui_user, name)
    await press(ui_user, ui_state.translate("game.play"))
    await ui_user.should_see(ui_state.translate("player_form.title", name=name))

    # Another player fills the only seat while the form is open.
    other = FrontendSession()
    try:
        other_name = unique_name("other")
        ui_state.create_account(other_name, "password")
        other.connect(running_server.host, running_server.port)
        other.login(other_name, "password")
        theirs = other.get_game_factory(game_id)
        other.join_game_with_factory(game_id, {theirs.options[0].option.option_id: "black"})

        await fill(ui_user, "Colour", "white")
        await press(ui_user, ui_state.translate("player_form.join"))

        await notified(ui_user, failure(ui_state, "game.join_failed"))
        assert ui_state.participation(game_id) is None
    finally:
        other.disconnect()
