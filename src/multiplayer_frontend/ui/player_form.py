"""Player creation form, filled when joining a game as a player.

A game created from a player creation template creates each of its players
from the values chosen by the user in a form built from the options of the
template: a checkbox, a number, a drop-down list or a text field per option.
Each field is filled in advance with the value the server proposes.

The value of a unique option may only be held by a single player of the
game. The values already taken are therefore left out of the drop-down lists
and refused by the other fields, and the form updates them while it is open,
as the server announces the players joining or leaving the game.
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import NOTIFICATION_PERIOD, OptionKind
from ..models import FactoryOption, GameFactory, GameSummary, OptionValue
from ..state import ApplicationState
from ..viewmodel import (
    available_choices,
    form_value,
    form_value_problem,
    is_excluded,
)
from .components import guarded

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


class PlayerForm:
    """Window holding the player creation form of a game.

    The window is attached to the layout of the page rather than to the main
    area, which is redrawn each time a player joins or leaves the game.
    """

    def __init__(
        self,
        state: ApplicationState,
        game: GameSummary,
        factory: GameFactory,
        password: str | None,
        on_joined: Callable[[], Any],
    ):
        """Builds and opens the window.

        Args:
            state (ApplicationState): The state providing the localised texts
                and sending the chosen values to the server.
            game (GameSummary): The game to join.
            factory (GameFactory): The options of the form.
            password (str | None): The password of the game, when required.
            on_joined (Callable[[], Any]): The callable invoked once the
                player joined the game.
        """
        self.__state: ApplicationState = state
        self.__game: GameSummary = game
        self.__password: str | None = password
        self.__on_joined: Callable[[], Any] = on_joined
        self.__revision: int = state.factory_revision
        self.__fields: list[_Field] = []
        known = state.factory_exclusions(game.game_id)
        # Options marked as hidden are not part of the form: the server gives
        # them their proposed value when the player is created.
        visible = [entry for entry in factory.options if not entry.option.hide]

        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes(
            "w-[32rem] max-w-full"
        ):
            self.__dialog: ui.dialog = dialog
            ui.label(
                state.translate("player_form.title", name=game.name)
            ).classes("text-lg font-medium")
            ui.label(state.translate("player_form.intro")).classes(
                "text-sm text-gray-600"
            )
            if not visible:
                ui.label(state.translate("player_form.no_option")).classes(
                    "text-sm text-gray-500"
                )
            for entry in visible:
                exclusions = known.get(entry.option.option_id, entry.exclusions)
                self.__fields.append(self._render_field(entry, exclusions))
            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.cancel"), on_click=dialog.close
                ).props("flat")
                ui.button(
                    state.translate("player_form.join"), on_click=self._join
                ).props("color=primary")
            ui.timer(NOTIFICATION_PERIOD, self._follow_exclusions)
        dialog.open()

    # ------------------------------------------------------------------ #
    # Fields
    # ------------------------------------------------------------------ #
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
        with ui.column().classes("w-full gap-0"):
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
                    options=choices,
                    value=proposed if proposed in choices else None,
                    label=option.name,
                ).classes("w-full")
            else:
                element = ui.input(
                    label=option.name,
                    value=proposed if isinstance(proposed, str) else "",
                ).classes("w-full")
            if option.description:
                ui.label(option.description).classes("text-xs text-gray-500")
            if option.unicity:
                ui.label(state.translate("player_form.unique")).classes(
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
        values = [self._format(value) for value in field.exclusions]
        field.taken.set_text(
            self.__state.translate("player_form.taken", values=", ".join(values))
            if values
            else ""
        )
        field.taken.set_visibility(bool(values))

    def _format(self, value: OptionValue) -> str:
        """Formats a value of an option for the user.

        Args:
            value (OptionValue): The value to format.

        Returns:
            str: The formatted value.
        """
        if isinstance(value, bool):
            return self.__state.translate("option.checked" if value else "option.unchecked")
        return str(value)

    def _follow_exclusions(self) -> None:
        """Updates the form when the values taken in the game changed.

        The server announces every player joining or leaving the game; the
        values that became unavailable are left out of the drop-down lists,
        and the user is warned when a chosen value was just taken.
        """
        state = self.__state
        if not self.__dialog.value or state.factory_revision == self.__revision:
            return
        self.__revision = state.factory_revision
        latest = state.factory_exclusions(self.__game.game_id)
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
                    choices,
                    value=chosen
                    if chosen in choices
                    else (choices[0] if choices else None),
                )
            if option.unicity and chosen is not None and is_excluded(chosen, exclusions):
                lost = True
        if lost:
            ui.notify(state.translate("player_form.value_taken"), type="warning")

    # ------------------------------------------------------------------ #
    # Joining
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
            problem = form_value_problem(option, value, field.exclusions)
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

    async def _join(self) -> None:
        """Creates the player with the chosen values and joins the game."""
        state = self.__state
        values = self.values()
        if values is None:
            return
        game_id = self.__game.game_id
        succeeded, _ = await guarded(
            state,
            lambda: state.join_game_with_factory(game_id, values, self.__password),
            failure_key="game.join_failed",
        )
        if succeeded:
            self.__dialog.close()
            self.__on_joined()
