"""Game creation form of a group created with a game creation template.

A group created from a game creation template creates each of its games from
the values chosen by the user in a form built from the options of the
template: a checkbox, a number, a drop-down list or a text field per option.
Each field is filled in advance with the value the server proposes, and the
options marked as hidden are left out of the form, the server giving them
their proposed value.

The value of a unique option may only be held by a single game of the group.
The values already taken are therefore left out of the drop-down lists and
refused by the other fields, and the form updates them while it is open, as
the server announces the games added to or removed from the group.

An option choosing the player creation template of the game holds the
identifier of a template: its choices are presented under the name of the
templates.
"""

import logging
from typing import Any

from nicegui import ui

from ..constants import (
    NOTIFICATION_PERIOD,
    GameAttribute,
    OptionKind,
    OptionTarget,
    TemplateKind,
)
from ..models import FactoryOption, GroupGameFactory, OptionValue
from ..state import ApplicationState
from ..viewmodel import (
    available_choices,
    form_value,
    game_form_value_problem,
    is_excluded,
    is_player_template_option,
    template_choice_labels,
)

logger = logging.getLogger(__name__)


class _Field:
    """The field of the form holding the value of one option.

    Attributes:
        entry (FactoryOption): The option of the factory.
        element (Any): The input element holding the value.
        exclusions (tuple[OptionValue, ...]): The values already taken.
        taken (ui.label | None): The label listing the values already taken,
            for a unique option whose values are not listed by the element.
    """

    def __init__(
        self,
        entry: FactoryOption,
        element: Any,
        exclusions: tuple[OptionValue, ...],
        taken: ui.label | None,
    ):
        """Stores the elements of the field.

        Args:
            entry (FactoryOption): The option of the factory.
            element (Any): The input element holding the value.
            exclusions (tuple[OptionValue, ...]): The values already taken.
            taken (ui.label | None): The label listing the values already
                taken, when there is one.
        """
        self.entry: FactoryOption = entry
        self.element: Any = element
        self.exclusions: tuple[OptionValue, ...] = exclusions
        self.taken: ui.label | None = taken


class GameFactoryFields:
    """The fields of the game creation form of a group.

    The fields are drawn in the current container, which belongs to the area
    creating a new game. They follow the values taken by the other games of
    the group as long as that container is displayed.

    Attributes:
        factory (GroupGameFactory): The game factory of the group.
    """

    def __init__(self, state: ApplicationState, factory: GroupGameFactory):
        """Draws the fields of the form in the current container.

        Args:
            state (ApplicationState): The state providing the localised texts,
                the player creation templates and the values taken meanwhile.
            factory (GroupGameFactory): The game factory of the group.
        """
        self.__state: ApplicationState = state
        self.factory: GroupGameFactory = factory
        self.__revision: int = state.group_factory_revision
        self.__fields: list[_Field] = []
        self.__template_names: dict[str, str] = {
            item.template_id: item.name for item in state.factory_templates
        }
        known = state.group_factory_exclusions(factory.group_id)
        # Options marked as hidden are not part of the form: the server gives
        # them their proposed value when the game is created.
        visible = [entry for entry in factory.options if not entry.option.hide]

        name = state.template_name(TemplateKind.GAME, factory.template_id)
        ui.label(
            state.translate("game_form.template_named", name=name)
            if name
            else state.translate("game_form.template")
        ).classes("text-sm font-medium text-gray-700")
        ui.label(state.translate("game_form.intro")).classes("text-xs text-gray-500")
        if not visible:
            ui.label(state.translate("game_form.no_option")).classes(
                "text-sm text-gray-500"
            )
        with ui.row().classes("w-full gap-3 flex-wrap items-start"):
            for entry in visible:
                exclusions = known.get(entry.option.option_id, entry.exclusions)
                self.__fields.append(self._render_field(entry, exclusions))
        ui.timer(NOTIFICATION_PERIOD, self._follow_exclusions)

    # ------------------------------------------------------------------ #
    # Fields
    # ------------------------------------------------------------------ #
    def _choice_labels(
        self, entry: FactoryOption, choices: list[str]
    ) -> dict[str, str] | list[str]:
        """Returns the choices of a drop-down list, with their labels.

        Args:
            entry (FactoryOption): The option of the factory.
            choices (list[str]): The values offered.

        Returns:
            dict[str, str] | list[str]: The choices labelled with the name of
            the player creation templates for an option choosing that
            template, the bare choices otherwise.
        """
        if not is_player_template_option(entry.option):
            return choices
        return template_choice_labels(
            choices,
            self.__template_names,
            self.__state.translate("game_option.unknown_player_template"),
        )

    def _render_field(
        self, entry: FactoryOption, exclusions: tuple[OptionValue, ...]
    ) -> _Field:
        """Draws the field of one option, filled with the proposed value.

        Args:
            entry (FactoryOption): The option of the factory.
            exclusions (tuple[OptionValue, ...]): The values already taken.

        Returns:
            _Field: The drawn field.
        """
        state = self.__state
        option = entry.option
        proposed = entry.proposed_value
        taken: ui.label | None = None
        with ui.column().classes("w-full min-w-0 gap-0"):
            if option.kind is OptionKind.CHECK:
                element: Any = ui.checkbox(option.name, value=bool(proposed))
            elif option.kind is OptionKind.RANGE:
                element = ui.number(
                    label=option.name,
                    value=proposed if isinstance(proposed, (int, float)) else None,
                    min=option.min_value,
                    max=option.max_value,
                    step=option.step,
                    format="%d" if option.is_integer else None,
                ).classes("w-full")
            elif option.kind is OptionKind.LIST:
                choices = available_choices(option, exclusions)
                element = ui.select(
                    options=self._choice_labels(entry, choices),
                    value=proposed if proposed in choices else None,
                    label=option.name,
                ).classes("w-full")
            elif is_player_template_option(option):
                # A text option holding the identifier of a player creation
                # template is offered as the list of the known templates.
                identifiers = sorted(
                    self.__template_names, key=lambda key: self.__template_names[key].lower()
                )
                if isinstance(proposed, str) and proposed and proposed not in identifiers:
                    identifiers.append(proposed)
                element = ui.select(
                    options=self._choice_labels(entry, identifiers),
                    value=proposed if proposed in identifiers else None,
                    label=option.name,
                ).classes("w-full")
            else:
                element = ui.input(
                    label=option.name,
                    value=proposed if isinstance(proposed, str) else "",
                    password=option.attribute
                    in (
                        GameAttribute.PASSWORD.value,
                        GameAttribute.OBSERVER_PASSWORD.value,
                    )
                    and option.target is OptionTarget.ATTRIBUTE,
                ).classes("w-full")
            if option.attribute == GameAttribute.NAME.value and isinstance(element, ui.input):
                element.props("input-class='text-xl font-bold'")
            if option.description:
                ui.label(option.description).classes("text-xs text-gray-500")
            if option.unicity:
                ui.label(state.translate("game_form.unique")).classes(
                    "text-xs text-gray-500"
                )
                if option.kind is not OptionKind.LIST:
                    taken = ui.label().classes("text-xs text-orange-700")
            if proposed is None and option.kind is not OptionKind.TEXT:
                ui.label(state.translate("player_form.no_value")).classes(
                    "text-xs text-orange-700"
                )
        field = _Field(entry, element, exclusions, taken)
        self._update_taken(field)
        return field

    def _update_taken(self, field: _Field) -> None:
        """Updates the label listing the values already taken for an option.

        Args:
            field (_Field): The field of the option.
        """
        if field.taken is None:
            return
        values = [self._format(field.entry, value) for value in field.exclusions]
        field.taken.set_text(
            self.__state.translate("game_form.taken", values=", ".join(values))
            if values
            else ""
        )
        field.taken.set_visibility(bool(values))

    def _format(self, entry: FactoryOption, value: OptionValue) -> str:
        """Formats a value of an option for the user.

        Args:
            entry (FactoryOption): The option the value belongs to.
            value (OptionValue): The value to format.

        Returns:
            str: The formatted value.
        """
        if isinstance(value, bool):
            return self.__state.translate(
                "option.checked" if value else "option.unchecked"
            )
        if is_player_template_option(entry.option) and isinstance(value, str):
            return self.__template_names.get(value, value)
        return str(value)

    def _follow_exclusions(self) -> None:
        """Updates the form when the values taken in the group changed.

        The server announces every game added to or removed from the group;
        the values that became unavailable are left out of the drop-down
        lists, and the user is warned when a chosen value was just taken.
        """
        state = self.__state
        if state.group_factory_revision == self.__revision:
            return
        self.__revision = state.group_factory_revision
        latest = state.group_factory_exclusions(self.factory.group_id)
        lost = False
        for field in self.__fields:
            option = field.entry.option
            exclusions = latest.get(option.option_id, field.exclusions)
            if exclusions == field.exclusions:
                continue
            field.exclusions = exclusions
            self._update_taken(field)
            chosen = form_value(option, field.element.value)
            if option.kind is OptionKind.LIST:
                choices = available_choices(option, exclusions)
                field.element.set_options(
                    self._choice_labels(field.entry, choices),
                    value=chosen
                    if chosen in choices
                    else (choices[0] if choices else None),
                )
            if option.unicity and chosen is not None and is_excluded(chosen, exclusions):
                lost = True
        if lost:
            ui.notify(state.translate("game_form.value_taken"), type="warning")

    # ------------------------------------------------------------------ #
    # Values
    # ------------------------------------------------------------------ #
    def values(self) -> dict[str, OptionValue] | None:
        """Returns the values chosen in the form, after checking them.

        Every value is sent explicitly, so that the server keeps the values
        displayed to the user instead of drawing new random values.

        Returns:
            dict[str, OptionValue] | None: The values indexed by option
            identifier, or `None` when a value is not valid, which was
            reported to the user.
        """
        state = self.__state
        values: dict[str, OptionValue] = {}
        for field in self.__fields:
            option = field.entry.option
            value = form_value(option, field.element.value)
            problem = game_form_value_problem(option, value, field.exclusions)
            if problem is None and is_player_template_option(option) and not value:
                # A player creation template must be picked in the list.
                problem = "player_form.error_required"
            if problem is not None:
                ui.notify(
                    state.translate(
                        "player_form.invalid",
                        name=option.name,
                        reason=state.translate(problem),
                    ),
                    type="warning",
                )
                return None
            values[option.option_id] = value
        return values

    def game_name(self) -> str | None:
        """Returns the name the created game will receive, when it is known.

        Returns:
            str | None: The value chosen for the visible option naming the
            game, or `None` when no visible option names it.
        """
        for field in self.__fields:
            option = field.entry.option
            if (
                option.target is OptionTarget.ATTRIBUTE
                and option.attribute == GameAttribute.NAME.value
            ):
                value = form_value(option, field.element.value)
                return value if isinstance(value, str) and value else None
        return None
