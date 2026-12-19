"""Tests of the game creation templates and of the game creation forms.

The pure rules (models, conversions of the editor and of the form) are tested
on their own. The exchanges and the interface are tested against a real
`multiplayer.server.GameServer`, offering the `game_factory` feature of the
revision 2.1 of the protocol.
"""

from typing import Any

import pytest
from conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    ServerHandle,
    click_on,
    eventually,
    fill,
    notified,
    press,
    tick,
    unique_name,
    value_of,
    wait_for_button,
)
from nicegui import ElementFilter, ui
from nicegui.testing.user import User

from multiplayer_frontend.constants import (
    GAME_CREATION_FACTORY_UPDATE_NOTIFICATION,
    AccessLevel,
    GameAttribute,
    MainAreaMode,
    OptionKind,
    OptionTarget,
    TemplateKind,
)
from multiplayer_frontend.exceptions import ServerCommunicationError
from multiplayer_frontend.models import (
    GroupGameFactory,
    GroupSummary,
    OptionDefinition,
)
from multiplayer_frontend.session import FrontendSession
from multiplayer_frontend.state import ApplicationState
from multiplayer_frontend.viewmodel import (
    OptionDraft,
    OptionDraftError,
    build_option,
    build_options,
    draft_from_option,
    game_attributes,
    game_form_value_problem,
    is_player_template_option,
    kind_for_attribute,
    menu_entries,
    option_targets,
    template_choice_labels,
)

# Options of the game creation template used by the exchanges with the
# server: a unique name of the game, and its maximum number of players.
TITLE = OptionDefinition(
    kind=OptionKind.TEXT,
    name="Title",
    default="Game_%%RANDOM_NUMBER%%",
    unicity=True,
    target=OptionTarget.ATTRIBUTE,
    attribute=GameAttribute.NAME.value,
)
SEATS = OptionDefinition(
    kind=OptionKind.RANGE,
    name="Seats",
    min_value=2,
    max_value=4,
    default=4,
    target=OptionTarget.ATTRIBUTE,
    attribute=GameAttribute.MAX_PLAYERS.value,
)


def _entry(factory: GroupGameFactory, name: str) -> Any:
    """Returns the option of a game factory named after a text.

    Args:
        factory (GroupGameFactory): The game factory of a group.
        name (str): The name of the option.

    Returns:
        Any: The matching factory option.
    """
    return next(entry for entry in factory.options if entry.option.name == name)


# ---------------------------------------------------------------------- #
# Models
# ---------------------------------------------------------------------- #
def test_a_group_tells_its_game_creation_template() -> None:
    """A group listing gives whether a group has a template, and which one."""
    with_template = GroupSummary.from_payload(
        {
            "group_id": "g1",
            "name": "Chess",
            "has_game_factory": True,
            "game_factory_template_id": "t1",
        }
    )
    without = GroupSummary.from_payload({"group_id": "g2", "name": "Plain"})
    unknown = GroupSummary.from_payload(
        {"group_id": "g3", "name": "Old", "has_game_factory": True}
    )

    assert with_template.has_game_factory
    assert with_template.game_factory_template_id == "t1"
    assert not without.has_game_factory
    assert without.game_factory_template_id is None
    assert unknown.has_game_factory and unknown.game_factory_template_id is None


def test_a_group_game_factory_is_read_from_its_payload() -> None:
    """The game factory of a group keeps its template and its options."""
    factory = GroupGameFactory.from_payload(
        {
            "group_id": "g1",
            "factory_id": "f1",
            "template_id": "t1",
            "options": [
                {
                    "option_id": "o1",
                    "type": "TEXT",
                    "name": "Title",
                    "target": "ATTRIBUTE",
                    "attribute": "name",
                    "unicity": True,
                    "exclusions": ["Taken"],
                    "proposed_value": "Free",
                },
                "ignored",
            ],
        }
    )

    assert (factory.group_id, factory.factory_id, factory.template_id) == (
        "g1",
        "f1",
        "t1",
    )
    assert len(factory.options) == 1
    assert factory.options[0].option.attribute == "name"
    assert factory.options[0].exclusions == ("Taken",)
    assert factory.options[0].proposed_value == "Free"
    assert GroupGameFactory.from_payload({"group_id": "g"}).template_id is None


# ---------------------------------------------------------------------- #
# Editor and form rules
# ---------------------------------------------------------------------- #
def test_the_menu_offers_the_game_templates_to_an_administrator() -> None:
    """The game creation templates are only offered when the server has them."""
    assert MainAreaMode.GAME_TEMPLATES in menu_entries(
        AccessLevel.ADMIN, game_templates=True
    )
    assert MainAreaMode.GAME_TEMPLATES not in menu_entries(AccessLevel.ADMIN)
    assert MainAreaMode.GAME_TEMPLATES not in menu_entries(
        AccessLevel.GROUP_ADMIN, game_templates=True
    )


def test_every_option_type_may_give_its_value_to_a_game() -> None:
    """Each type of option suits some attributes of a game."""
    assert game_attributes(OptionKind.CHECK) == (GameAttribute.TURN_BASED,)
    assert GameAttribute.MAX_PLAYERS in game_attributes(OptionKind.RANGE)
    assert GameAttribute.PLAYER_FACTORY_TEMPLATE in game_attributes(OptionKind.LIST)
    assert GameAttribute.PASSWORD in game_attributes(OptionKind.TEXT)
    assert OptionTarget.ATTRIBUTE in option_targets(OptionKind.CHECK, TemplateKind.GAME)
    assert OptionTarget.ATTRIBUTE not in option_targets(OptionKind.CHECK)


def test_an_option_of_a_game_template_is_converted() -> None:
    """An option of a game template names its attribute and may be hidden."""
    option = build_option(
        OptionDraft(
            kind=OptionKind.RANGE,
            name="Seats",
            target=OptionTarget.ATTRIBUTE,
            attribute=GameAttribute.MAX_PLAYERS.value,
            hide=True,
            minimum="2",
            maximum="4",
            default="4",
        ),
        template=TemplateKind.GAME,
    )

    assert option.attribute == "max_players"
    assert option.hide is True
    assert option.to_payload()["attribute"] == "max_players"
    assert option.to_payload()["hide"] is True
    assert build_option(draft_from_option(option), template=TemplateKind.GAME) == option


def test_choosing_an_attribute_switches_the_type_of_the_option() -> None:
    """An attribute refusing the current type imposes a type it accepts."""
    assert kind_for_attribute(GameAttribute.TURN_BASED, OptionKind.TEXT) is OptionKind.CHECK
    assert kind_for_attribute("max_players", OptionKind.TEXT) is OptionKind.RANGE
    assert kind_for_attribute(GameAttribute.NAME, OptionKind.LIST) is OptionKind.LIST


@pytest.mark.parametrize(
    ("draft", "key"),
    [
        (
            OptionDraft(
                kind=OptionKind.CHECK,
                name="c",
                target=OptionTarget.ATTRIBUTE,
                attribute=GameAttribute.NAME.value,
            ),
            "game_templates.error_attribute",
        ),
        (
            OptionDraft(
                kind=OptionKind.RANGE,
                name="r",
                target=OptionTarget.ATTRIBUTE,
                attribute=GameAttribute.MIN_PLAYERS.value,
                step="0.5",
            ),
            "game_templates.error_integer",
        ),
    ],
)
def test_an_inconsistent_option_of_a_game_template_is_refused(
    draft: OptionDraft, key: str
) -> None:
    """The editor refuses an option that does not suit its attribute."""
    with pytest.raises(OptionDraftError) as raised:
        build_option(draft, 2, template=TemplateKind.GAME)
    assert raised.value.key == key
    assert raised.value.index == 2


def test_two_options_cannot_give_their_value_to_the_same_attribute() -> None:
    """Two options of a game template cannot target the same attribute."""
    drafts = [
        OptionDraft(name="a", target=OptionTarget.ATTRIBUTE, attribute="name"),
        OptionDraft(name="b", target=OptionTarget.ATTRIBUTE, attribute="name"),
    ]
    with pytest.raises(OptionDraftError) as raised:
        build_options(drafts, template=TemplateKind.GAME)
    assert raised.value.key == "game_templates.error_duplicate_attribute"
    # A player creation template keeps the former rule.
    assert len(build_options(drafts[:1])) == 1


def test_the_values_of_the_game_form_are_checked() -> None:
    """A value taken by another game of the group is refused."""
    assert game_form_value_problem(TITLE, "Taken", ("Taken",)) == "game_form.error_taken"
    assert game_form_value_problem(TITLE, "Free", ("Taken",)) is None
    assert game_form_value_problem(SEATS, 5, ()) == "player_form.error_range"


def test_the_player_templates_are_named_in_the_game_form() -> None:
    """An option choosing a player template is presented by template names."""
    option = OptionDefinition(
        kind=OptionKind.LIST,
        name="Rules",
        choices=("p1", "p2"),
        target=OptionTarget.ATTRIBUTE,
        attribute=GameAttribute.PLAYER_FACTORY_TEMPLATE.value,
    )
    assert is_player_template_option(option)
    assert not is_player_template_option(TITLE)
    assert template_choice_labels(["p1", "p2"], {"p1": "Chess"}, "? {id}") == {
        "p1": "Chess",
        "p2": "? p2",
    }


# ---------------------------------------------------------------------- #
# Exchanges with the server
# ---------------------------------------------------------------------- #
def test_the_server_announces_the_game_templates(admin_session: FrontendSession) -> None:
    """The test server offers the game creation templates."""
    assert admin_session.supports_game_factory


def test_a_disconnected_session_offers_no_game_template(session: FrontendSession) -> None:
    """Without a connection, no request about the game templates is sent."""
    assert not session.supports_game_factory
    with pytest.raises(ServerCommunicationError):
        session.list_factory_templates(kind=TemplateKind.GAME)


def test_a_game_template_is_created_read_updated_and_deleted(
    admin_session: FrontendSession,
) -> None:
    """The game templates are kept apart from the player templates."""
    name = unique_name("game-template")
    template_id = admin_session.create_factory_template(
        name, [TITLE, SEATS], kind=TemplateKind.GAME
    )

    listed = admin_session.list_factory_templates(kind=TemplateKind.GAME)
    assert [item.template_id for item in listed] == [template_id]
    assert admin_session.list_factory_templates() == []
    read = admin_session.get_factory_template(template_id, kind=TemplateKind.GAME)
    assert [option.attribute for option in read.options] == ["name", "max_players"]

    admin_session.update_factory_template(
        template_id, name=f"{name}-v2", kind=TemplateKind.GAME
    )
    assert (
        admin_session.get_factory_template(template_id, kind=TemplateKind.GAME).name
        == f"{name}-v2"
    )
    admin_session.delete_factory_template(template_id, kind=TemplateKind.GAME)
    assert admin_session.list_factory_templates(kind=TemplateKind.GAME) == []


def test_a_group_creates_its_games_from_its_template(
    admin_session: FrontendSession,
) -> None:
    """A group created with a template creates its games from its form."""
    template_id = admin_session.create_factory_template(
        unique_name("game-template"), [TITLE, SEATS], kind=TemplateKind.GAME
    )
    group_id = admin_session.create_group(
        unique_name("group"), game_factory_template_id=template_id
    )
    group = next(item for item in admin_session.list_groups() if item.group_id == group_id)
    assert group.has_game_factory
    assert group.game_factory_template_id == template_id

    factory = admin_session.get_group_game_factory(group_id)
    assert factory.template_id == template_id
    title = _entry(factory, "Title")
    assert str(title.proposed_value).startswith("Game_")

    game_id = admin_session.create_game(
        "ignored",
        group_id=group_id,
        game_factory_values={title.option.option_id: "Final"},
    )
    games = admin_session.list_games(group_id)
    assert [(game.game_id, game.name, game.max_players) for game in games] == [
        (game_id, "Final", 4)
    ]
    with pytest.raises(ServerCommunicationError):
        admin_session.create_game(
            "ignored",
            group_id=group_id,
            game_factory_values={title.option.option_id: "Final"},
        )
    assert _entry(admin_session.get_group_game_factory(group_id), "Title").exclusions == (
        "Final",
    )


def test_the_template_of_a_group_is_only_replaced_while_it_has_no_game(
    admin_session: FrontendSession,
) -> None:
    """The template of a group is replaced, refused once a game exists, removed."""
    template_id = admin_session.create_factory_template(
        unique_name("game-template"), [TITLE], kind=TemplateKind.GAME
    )
    group_id = admin_session.create_group(unique_name("group"))

    assert admin_session.set_group_game_factory(group_id, template_id) is True
    factory = admin_session.get_group_game_factory(group_id)
    admin_session.create_game(
        "ignored",
        group_id=group_id,
        game_factory_values={_entry(factory, "Title").option.option_id: "First"},
    )
    with pytest.raises(ServerCommunicationError):
        admin_session.set_group_game_factory(group_id, template_id)
    assert admin_session.set_group_game_factory(group_id, None) is False
    group = next(item for item in admin_session.list_groups() if item.group_id == group_id)
    assert not group.has_game_factory


def test_form_values_require_a_group(admin_session: FrontendSession) -> None:
    """The values of a game creation form are refused without a group."""
    with pytest.raises(ValueError):
        admin_session.create_game("x", game_factory_values={})


def test_the_state_follows_the_values_taken_by_the_games_of_a_group(
    state_factory: Any, admin_session: FrontendSession
) -> None:
    """A notification updates the values taken without reloading the data."""
    state: ApplicationState = state_factory(admin_session)
    revision = state.group_factory_revision

    reload = state.apply_notifications(
        [
            {
                "type": GAME_CREATION_FACTORY_UPDATE_NOTIFICATION,
                "payload": {
                    "group_id": "g1",
                    "options": [{"option_id": "o1", "exclusions": ["A", ["bad"]]}],
                },
            },
            {"type": GAME_CREATION_FACTORY_UPDATE_NOTIFICATION, "payload": "bad"},
        ]
    )

    assert reload is False
    assert state.group_factory_revision == revision + 1
    assert state.group_factory_exclusions("g1") == {"o1": ("A",)}


# ---------------------------------------------------------------------- #
# User interface
# ---------------------------------------------------------------------- #
def _admin(ui_state: ApplicationState, running_server: ServerHandle) -> None:
    """Connects the state to the server as its administrator.

    Args:
        ui_state (ApplicationState): The state displayed by the window.
        running_server (ServerHandle): The running server.
    """
    ui_state.connect(running_server.host, running_server.port)
    ui_state.login(ADMIN_USERNAME, ADMIN_PASSWORD)


def _visible_labels(user: User) -> list[str]:
    """Returns the labels of the visible input fields.

    Args:
        user (User): The simulated user.

    Returns:
        list[str]: The labels of the fields.
    """
    with user:
        return [
            str(element.props.get("label"))
            for element in ElementFilter(only_visible=True, local_scope=False)
            if hasattr(element, "value") and element.props.get("label")
        ]


async def test_the_menu_opens_the_game_templates(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The menu of an administrator opens the game creation templates."""
    _admin(ui_state, running_server)
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("menu.game_templates"))

    await ui_user.should_see(ui_state.translate("game_templates.intro"))
    await ui_user.should_see(ui_state.translate("game_templates.no_template"))
    assert ui_state.mode is MainAreaMode.GAME_TEMPLATES


async def test_a_game_template_is_created_from_the_editor(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The editor creates a game template whose option names the game."""
    _admin(ui_state, running_server)
    ui_state.mode = MainAreaMode.GAME_TEMPLATES
    await ui_user.open("/")
    name = unique_name("game-template")

    await press(ui_user, ui_state.translate("templates.create"))
    await fill(ui_user, ui_state.translate("templates.name"), name)
    await press(ui_user, ui_state.translate("templates.add_option"))
    await fill(ui_user, ui_state.translate("option.name"), "Title")
    await fill(
        ui_user, ui_state.translate("option.target"), OptionTarget.ATTRIBUTE.value
    )
    await fill(
        ui_user, ui_state.translate("game_option.attribute"), GameAttribute.NAME.value
    )
    await press(ui_user, ui_state.translate("common.save"))

    await notified(ui_user, ui_state.translate("templates.saved", name=name))
    created = next(item for item in ui_state.game_factory_templates if item.name == name)
    template = ui_state.factory_template(created.template_id, TemplateKind.GAME)
    assert [(option.name, option.attribute) for option in template.options] == [
        ("Title", "name")
    ]
    assert ui_state.factory_templates == []


async def test_the_editor_imposes_hidden_attributes_on_the_games(
    ui_user: User,
    ui_state: ApplicationState,
    running_server: ServerHandle,
) -> None:
    """Hidden options impose the turn-based character and the player count."""
    _admin(ui_state, running_server)
    ui_state.mode = MainAreaMode.GAME_TEMPLATES
    await ui_user.open("/")
    name = unique_name("game-template")

    await press(ui_user, ui_state.translate("templates.create"))
    await fill(ui_user, ui_state.translate("templates.name"), name)
    await press(ui_user, ui_state.translate("templates.add_option"))
    await fill(ui_user, ui_state.translate("option.name"), "Turns")
    await fill(
        ui_user, ui_state.translate("option.target"), OptionTarget.ATTRIBUTE.value
    )
    await fill(
        ui_user,
        ui_state.translate("game_option.attribute"),
        GameAttribute.TURN_BASED.value,
    )
    # The option became a checkbox, whose default value is now offered.
    assert await value_of(ui_user, ui_state.translate("option.kind")) == "CHECK"
    await fill(ui_user, ui_state.translate("option.default"), "true")
    await tick(ui_user, ui_state.translate("option.hide"))
    await press(ui_user, ui_state.translate("common.save"))
    await notified(ui_user, ui_state.translate("templates.saved", name=name))

    created = next(item for item in ui_state.game_factory_templates if item.name == name)
    template = ui_state.factory_template(created.template_id, TemplateKind.GAME)
    assert [
        (option.kind, option.attribute, option.default, option.hide)
        for option in template.options
    ] == [(OptionKind.CHECK, "turn_based", True, True)]

    hidden_seats = OptionDefinition(
        kind=OptionKind.RANGE,
        name="Seats",
        min_value=2,
        max_value=2,
        default=2,
        hide=True,
        target=OptionTarget.ATTRIBUTE,
        attribute=GameAttribute.MAX_PLAYERS.value,
    )
    ui_state.save_factory_template(
        created.template_id,
        name,
        [*template.options, TITLE, hidden_seats],
        TemplateKind.GAME,
    )
    group_id = ui_state.create_group(
        unique_name("group"), game_factory_template_id=created.template_id
    )
    ui_state.mode = MainAreaMode.HOME
    await press(ui_user, ui_state.translate("menu.home"))
    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), group_id)
    await ui_user.should_see(ui_state.translate("game_form.intro"))

    labels = _visible_labels(ui_user)
    assert "Title" in labels and "Seats" not in labels
    await fill(ui_user, "Title", "Imposed")
    await press(ui_user, ui_state.translate("common.create"))
    await notified(ui_user, ui_state.translate("new_game.created", name="Imposed"))

    game = next(
        game
        for game in running_server.server._games.values()
        if game.name == "Imposed"
    )
    assert game.turn_based is True
    assert game._max_players == 2


async def test_a_group_is_created_with_a_game_template(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new group area offers the game creation templates of the server."""
    _admin(ui_state, running_server)
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE], TemplateKind.GAME
    )
    await ui_user.open("/")
    name = unique_name("group")

    await press(ui_user, ui_state.translate("home.new_group"))
    await fill(ui_user, ui_state.translate("new_group.name"), name)
    await fill(ui_user, ui_state.translate("new_group.game_template"), template_id)
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_group.created", name=name))
    await eventually(lambda: any(group.name == name for group in ui_state.groups))
    group = next(group for group in ui_state.groups if group.name == name)
    assert group.has_game_factory and group.game_factory_template_id == template_id


async def test_a_game_is_created_from_the_form_of_its_group(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The new game area shows the form of the template of the chosen group."""
    _admin(ui_state, running_server)
    template_name = unique_name("game-template")
    template_id = ui_state.save_factory_template(
        None, template_name, [TITLE, SEATS], TemplateKind.GAME
    )
    group_id = ui_state.create_group(
        unique_name("group"), game_factory_template_id=template_id
    )
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), group_id)
    await ui_user.should_see(
        ui_state.translate("game_form.template_named", name=template_name)
    )
    labels = _visible_labels(ui_user)
    assert "Title" in labels and "Seats" in labels
    assert ui_state.translate("new_game.max_players") not in labels
    assert str(await value_of(ui_user, "Title")).startswith("Game_")
    await fill(ui_user, "Title", "Final round")
    await fill(ui_user, "Seats", 3)
    await press(ui_user, ui_state.translate("common.create"))

    await notified(ui_user, ui_state.translate("new_game.created", name="Final round"))
    games = ui_state.session.list_games(group_id)
    assert [(game.name, game.max_players) for game in games] == [("Final round", 3)]


async def test_switching_game_forms_preserves_standard_settings(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The selected group controls which fields are active in the dialog."""
    _admin(ui_state, running_server)
    plain = ui_state.create_group(unique_name("plain"))
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE, SEATS], TemplateKind.GAME
    )
    custom = ui_state.create_group(unique_name("custom"), game_factory_template_id=template_id)
    await ui_user.open("/")
    await press(ui_user, ui_state.translate("home.new_game"))
    group = ui_state.translate("new_game.group")
    name = ui_state.translate("new_game.name")
    maximum = ui_state.translate("new_game.max_players")
    await fill(ui_user, group, plain)
    await fill(ui_user, name, "Round one")
    await fill(ui_user, maximum, 6)
    await fill(ui_user, group, custom)
    await eventually(lambda: "Seats" in _visible_labels(ui_user))
    assert name not in _visible_labels(ui_user)
    assert maximum not in _visible_labels(ui_user)
    await fill(ui_user, group, plain)
    await eventually(lambda: maximum in _visible_labels(ui_user))
    assert "Seats" not in _visible_labels(ui_user)
    assert await value_of(ui_user, name) == "Round one"
    assert await value_of(ui_user, maximum) == 6


async def test_a_taken_value_is_refused_by_the_game_form(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A name already given to a game of the group is refused before sending."""
    _admin(ui_state, running_server)
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE], TemplateKind.GAME
    )
    group_id = ui_state.create_group(
        unique_name("group"), game_factory_template_id=template_id
    )
    factory = ui_state.group_game_factory(group_id)
    ui_state.create_game(
        "ignored",
        group_id=group_id,
        game_factory_values={_entry(factory, "Title").option.option_id: "Taken"},
    )
    await ui_user.open("/")

    await press(ui_user, ui_state.translate("home.new_game"))
    await fill(ui_user, ui_state.translate("new_game.group"), group_id)
    await ui_user.should_see(ui_state.translate("game_form.intro"))
    await fill(ui_user, "Title", "Taken")
    await press(ui_user, ui_state.translate("common.create"))

    await notified(
        ui_user,
        ui_state.translate(
            "player_form.invalid",
            name="Title",
            reason=ui_state.translate("game_form.error_taken"),
        ),
    )
    assert len(ui_state.session.list_games(group_id)) == 1


async def test_the_template_of_a_group_is_changed_from_its_management_window(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The management window applies a template to a group without games."""
    _admin(ui_state, running_server)
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE], TemplateKind.GAME
    )
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await wait_for_button(ui_user, ui_state.translate("common.save"))
    assert await value_of(ui_user, ui_state.translate("group.game_template_field")) == ""
    await fill(ui_user, ui_state.translate("group.game_template_field"), template_id)
    await press(ui_user, ui_state.translate("common.save"))

    await notified(ui_user, ui_state.translate("group.game_template_updated"))
    group = ui_state.group(group_id)
    assert group is not None and group.game_factory_template_id == template_id


async def test_the_template_of_a_group_holding_games_is_locked(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """The management window shows the current template, locked by the games."""
    _admin(ui_state, running_server)
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE], TemplateKind.GAME
    )
    group_name = unique_name("group")
    group_id = ui_state.create_group(group_name, game_factory_template_id=template_id)
    factory = ui_state.group_game_factory(group_id)
    ui_state.create_game(
        "ignored",
        group_id=group_id,
        game_factory_values={_entry(factory, "Title").option.option_id: "One"},
    )
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await ui_user.should_see(ui_state.translate("group.game_template_locked"))
    assert (
        await value_of(ui_user, ui_state.translate("group.game_template_field"))
        == template_id
    )
    with ui_user:
        field = next(
            element
            for element in ElementFilter(kind=ui.select, local_scope=False)
            if element.props.get("label")
            == ui_state.translate("group.game_template_field")
        )
    assert not field.enabled


async def test_a_deleted_template_is_shown_as_the_current_one(
    ui_user: User, ui_state: ApplicationState, running_server: ServerHandle
) -> None:
    """A group whose template was deleted keeps it as "current template"."""
    _admin(ui_state, running_server)
    template_id = ui_state.save_factory_template(
        None, unique_name("game-template"), [TITLE], TemplateKind.GAME
    )
    group_name = unique_name("group")
    ui_state.create_group(group_name, game_factory_template_id=template_id)
    ui_state.save_factory_template(
        None, unique_name("game-template"), [SEATS], TemplateKind.GAME
    )
    ui_state.delete_factory_template(template_id, TemplateKind.GAME)
    await ui_user.open("/")

    await click_on(ui_user, group_name)
    await press(ui_user, ui_state.translate("group.edit"))
    await wait_for_button(ui_user, ui_state.translate("common.save"))

    assert await value_of(ui_user, ui_state.translate("group.game_template_field")) == (
        "__current__"
    )
