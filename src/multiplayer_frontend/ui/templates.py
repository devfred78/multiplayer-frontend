"""Main area in "Player creation template" and "Game creation template" modes.

These modes are reserved to a server administrator, on a server offering the
matching templates (revision 2.1 of the protocol):

- a player creation template gathers the options a user fills in a form when
  joining a game as a player: the game receives a copy of the options of the
  template chosen at its creation;
- a game creation template gathers the options a user fills in a form when
  creating a game in a group: the group receives a copy of the options of the
  template chosen at its creation.

The area lists the templates of the server and lets the administrator create
a new template, and edit or delete an existing one. The editor opens in a
window holding the name of the template and its options, each one with its
type, its name, the place where its value is stored in the player (or in the
game), whether its value is unique among the players of a game (or among the
games of a group), and the parameters of its type (bounds, choices, default
value).
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import (
    GAME_TEXT_RUNTIME_CONSTANTS,
    RANDOM_CHOICE_CONSTANT,
    RANDOM_NUMBER_CONSTANT,
    TEXT_RUNTIME_CONSTANTS,
    AccessLevel,
    GameAttribute,
    OptionKind,
    OptionTarget,
    TemplateKind,
)
from ..models import PlayerTemplate, TemplateSummary
from ..state import ApplicationState
from ..viewmodel import (
    CHECK_DEFAULT_FALSE,
    CHECK_DEFAULT_TRUE,
    OptionDraft,
    OptionDraftError,
    build_options,
    draft_from_option,
    game_attribute_label_key,
    game_attributes,
    kind_for_attribute,
    option_kind_label_key,
    option_target_label_key,
    option_targets,
    parse_choices,
    template_choice_labels,
)
from .components import confirm, guarded

logger = logging.getLogger(__name__)

# Texts whose wording depends on the kind of the templates. The other texts
# of the area are shared by both kinds, under the `templates.` prefix.
_KIND_SPECIFIC_TEXTS = frozenset(
    {
        "title",
        "intro",
        "unsupported",
        "list",
        "no_template",
        "confirm_delete",
        "create_title",
        "edit_hint",
        "options",
    }
)


def template_text_key(kind: TemplateKind, suffix: str) -> str:
    """Returns the translation key of a text of the template area.

    Args:
        kind (TemplateKind): The kind of the templates displayed.
        suffix (str): The name of the text, such as `"title"`.

    Returns:
        str: The `game_templates.` key of a text specific to the game
        creation templates, the `templates.` key otherwise.
    """
    if kind is TemplateKind.GAME and suffix in _KIND_SPECIFIC_TEXTS:
        return f"game_templates.{suffix}"
    return f"templates.{suffix}"


class TemplatesArea:
    """Draws and redraws the main area in a template mode."""

    def __init__(
        self,
        state: ApplicationState,
        on_change: Callable[[], Any],
        *,
        kind: TemplateKind = TemplateKind.PLAYER,
    ):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the area triggered a change.
            kind (TemplateKind): The kind of the templates managed by the
                area. Defaults to the player creation templates.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__kind: TemplateKind = kind
        self.__container: ui.element = ui.column().classes("w-full gap-4")
        self.render()

    def _text(self, suffix: str, **arguments: Any) -> str:
        """Returns a localised text of the area.

        Args:
            suffix (str): The name of the text.
            **arguments: The values of the placeholders of the text.

        Returns:
            str: The localised text.
        """
        return self.__state.translate(template_text_key(self.__kind, suffix), **arguments)

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        with self.__container:
            ui.label(self._text("title")).classes("text-2xl font-semibold")
            if state.access_level < AccessLevel.ADMIN:
                ui.label(state.translate("error.permission_denied")).classes(
                    "text-sm text-gray-600"
                )
                return
            if not state.supports_templates(self.__kind):
                ui.label(self._text("unsupported")).classes("text-sm text-gray-600")
                return

            ui.label(self._text("intro")).classes("text-sm text-gray-600")
            ui.button(
                self._text("create"),
                icon="note_add",
                on_click=lambda: TemplateEditor(
                    state, None, self.__on_change, kind=self.__kind
                ),
            ).props("color=primary")
            self._render_templates()

    def _render_templates(self) -> None:
        """Draws the templates of the server, with their buttons."""
        state = self.__state
        templates = state.templates(self.__kind)
        with ui.column().classes("mf-panel gap-1 w-full max-w-[36rem] box-border"):
            ui.label(self._text("list")).classes("text-lg font-medium text-gray-700")
            if not templates:
                ui.label(self._text("no_template")).classes("text-sm text-gray-600")
                return
            for template in sorted(templates, key=lambda item: item.name.lower()):
                self._render_template(template)

    def _render_template(self, template: TemplateSummary) -> None:
        """Draws one template of the list.

        Args:
            template (TemplateSummary): The template to draw.
        """
        state = self.__state
        icon = "dashboard_customize" if self.__kind is TemplateKind.GAME else "assignment_ind"
        with ui.row().classes("w-full min-w-0 items-center gap-2 no-wrap mf-shrinkable-actions"):
            ui.icon(icon).classes("text-gray-500 shrink-0")
            with ui.row().classes("flex-1 min-w-0 items-center no-wrap"):
                ui.label(template.name).classes("mf-name-hide")
            ui.label(
                state.translate("templates.options_count", count=template.options_count)
            ).classes("text-sm text-gray-600 shrink-0 whitespace-nowrap")
            ui.button(
                state.translate("templates.edit"),
                icon="edit",
                on_click=lambda _=None, chosen=template: self._edit(chosen),
            ).props("flat dense")
            ui.button(
                state.translate("common.delete"),
                icon="delete",
                on_click=lambda _=None, chosen=template: self._delete(chosen),
            ).props("flat dense color=negative")

    async def _edit(self, template: TemplateSummary) -> None:
        """Reads a template and opens the editor on it.

        Args:
            template (TemplateSummary): The template to edit.
        """
        state = self.__state
        kind = self.__kind
        layout = ui.context.client.layout
        succeeded, definition = await guarded(
            state,
            lambda: state.factory_template(template.template_id, kind),
            failure_key="templates.read_failed",
        )
        if not succeeded:
            self.__on_change()
            return
        with layout:
            TemplateEditor(state, definition, self.__on_change, kind=kind)

    async def _delete(self, template: TemplateSummary) -> None:
        """Deletes a template, after confirmation.

        Args:
            template (TemplateSummary): The template to delete.
        """
        state = self.__state
        kind = self.__kind
        if not await confirm(state, self._text("confirm_delete", name=template.name)):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.delete_factory_template(template.template_id, kind),
            failure_key="templates.delete_failed",
        )
        if succeeded:
            ui.notify(
                state.translate("templates.deleted", name=template.name),
                type="positive",
            )
        self.__on_change()


class TemplateEditor:
    """Window creating a creation template, or editing an existing one.

    The window is attached to the layout of the page rather than to the main
    area, which a periodic refresh may redraw while the administrator types.

    Attributes:
        drafts (list[OptionDraft]): The options of the template, as typed.
    """

    def __init__(
        self,
        state: ApplicationState,
        template: PlayerTemplate | None,
        on_saved: Callable[[], Any],
        *,
        kind: TemplateKind = TemplateKind.PLAYER,
    ):
        """Builds and opens the window.

        Args:
            state (ApplicationState): The state providing the localised texts
                and sending the template to the server.
            template (PlayerTemplate | None): The template to edit, or `None`
                to create a new one.
            on_saved (Callable[[], Any]): The callable redrawing the window
                once the template is saved.
            kind (TemplateKind): The kind of the edited template. Defaults to
                a player creation template.
        """
        self.__state: ApplicationState = state
        self.__template: PlayerTemplate | None = template
        self.__on_saved: Callable[[], Any] = on_saved
        self.__kind: TemplateKind = kind
        self.drafts: list[OptionDraft] = (
            [draft_from_option(option) for option in template.options]
            if template is not None
            else []
        )

        with ui.context.client.layout, ui.dialog() as dialog, ui.card().classes(
            "w-[52rem] max-w-full"
        ):
            self.__dialog: ui.dialog = dialog
            ui.label(
                state.translate("templates.edit_title", name=template.name)
                if template is not None
                else state.translate(template_text_key(kind, "create_title"))
            ).classes("text-lg font-medium")
            self.__name: ui.input = ui.input(
                label=state.translate("templates.name"),
                value=template.name if template is not None else "",
            ).classes("w-full")
            if template is not None:
                ui.label(state.translate(template_text_key(kind, "edit_hint"))).classes(
                    "text-xs text-gray-500"
                )
            ui.label(state.translate(template_text_key(kind, "options"))).classes(
                "text-sm font-medium text-gray-700"
            )
            self.__options: ui.element = ui.column().classes("w-full gap-2")
            ui.button(
                state.translate("templates.add_option"),
                icon="add",
                on_click=self._add_option,
            ).props("outline dense")
            with ui.row().classes("justify-end w-full"):
                ui.button(
                    state.translate("common.cancel"), on_click=dialog.close
                ).props("flat")
                ui.button(state.translate("common.save"), on_click=self._save).props(
                    "color=primary"
                )
        self._render_options()
        dialog.open()

    @property
    def _for_games(self) -> bool:
        """Whether the edited template is a game creation template.

        Returns:
            bool: `True` for a game creation template.
        """
        return self.__kind is TemplateKind.GAME

    # ------------------------------------------------------------------ #
    # Options
    # ------------------------------------------------------------------ #
    def _render_options(self) -> None:
        """Redraws the options of the template."""
        state = self.__state
        self.__options.clear()
        with self.__options:
            if not self.drafts:
                ui.label(state.translate("templates.no_option")).classes(
                    "text-sm text-gray-500"
                )
            for index, draft in enumerate(self.drafts):
                self._render_option(index, draft)

    def _render_option(self, index: int, draft: OptionDraft) -> None:
        """Draws the fields of one option.

        Args:
            index (int): The position of the option, starting at 0.
            draft (OptionDraft): The option to draw.
        """
        state = self.__state
        kind = self.__kind
        with ui.column().classes("mf-panel w-full gap-1"):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(
                    state.translate("templates.option_title", index=index + 1)
                ).classes("font-medium")
                with ui.row().classes("gap-1"):
                    up = ui.button(
                        icon="arrow_upward",
                        on_click=lambda _=None, at=index: self._move(at, -1),
                    ).props("flat dense round")
                    up.tooltip(state.translate("templates.move_up"))
                    if index == 0:
                        up.disable()
                    down = ui.button(
                        icon="arrow_downward",
                        on_click=lambda _=None, at=index: self._move(at, 1),
                    ).props("flat dense round")
                    down.tooltip(state.translate("templates.move_down"))
                    if index == len(self.drafts) - 1:
                        down.disable()
                    ui.button(
                        state.translate("templates.remove_option"),
                        icon="delete",
                        on_click=lambda _=None, at=index: self._remove(at),
                    ).props("flat dense color=negative")

            with ui.row().classes("w-full gap-3 flex-wrap items-end"):
                ui.select(
                    options={
                        option_kind.value: state.translate(option_kind_label_key(option_kind))
                        for option_kind in OptionKind
                    },
                    value=draft.kind.value,
                    label=state.translate("option.kind"),
                    on_change=lambda event, edited=draft: self._change_kind(
                        edited, event.value
                    ),
                ).classes("w-40")
                ui.input(
                    label=state.translate("option.name"),
                    value=draft.name,
                    on_change=lambda event, edited=draft: setattr(
                        edited, "name", event.value or ""
                    ),
                ).classes("w-56")
                ui.select(
                    options={
                        target.value: state.translate(
                            option_target_label_key(target, kind)
                        )
                        for target in option_targets(draft.kind, kind)
                    },
                    value=draft.target.value,
                    label=state.translate("option.target"),
                    on_change=lambda event, edited=draft: self._change_target(
                        edited, event.value
                    ),
                ).classes("w-56")
                if self._for_games and draft.target is OptionTarget.ATTRIBUTE:
                    # Every attribute is offered: choosing one that does not
                    # accept the current type switches the type of the option.
                    ui.select(
                        options={
                            attribute.value: state.translate(
                                game_attribute_label_key(attribute)
                            )
                            for attribute in GameAttribute
                        },
                        value=draft.attribute,
                        label=state.translate("game_option.attribute"),
                        on_change=lambda event, edited=draft: self._change_attribute(
                            edited, event.value
                        ),
                    ).classes("w-64")
                ui.checkbox(
                    state.translate(
                        "game_option.unicity" if self._for_games else "option.unicity"
                    ),
                    value=draft.unicity,
                    on_change=lambda event, edited=draft: setattr(
                        edited, "unicity", bool(event.value)
                    ),
                )
                hide = ui.checkbox(
                    state.translate("option.hide"),
                    value=draft.hide,
                    on_change=lambda event, edited=draft: setattr(
                        edited, "hide", bool(event.value)
                    ),
                )
                if self._for_games:
                    hide.tooltip(state.translate("game_option.hide_hint"))
            ui.input(
                label=(
                    f"{state.translate('option.description')} "
                    f"({state.translate('common.optional')})"
                ),
                value=draft.description,
                on_change=lambda event, edited=draft: setattr(
                    edited, "description", event.value or ""
                ),
            ).classes("w-full")
            self._render_type_fields(draft)

    def _render_type_fields(self, draft: OptionDraft) -> None:
        """Draws the fields depending on the type of an option.

        Args:
            draft (OptionDraft): The option to draw.
        """
        state = self.__state
        default_label = (
            f"{state.translate('option.default')} "
            f"({state.translate('common.optional')})"
        )

        def set_default(event: Any, edited: OptionDraft = draft) -> None:
            """Stores the typed default value.

            Args:
                event (Any): The change event of the field.
                edited (OptionDraft): The edited option.
            """
            edited.default = event.value or ""

        if (
            self._for_games
            and draft.target is OptionTarget.ATTRIBUTE
            and draft.attribute == GameAttribute.PLAYER_FACTORY_TEMPLATE.value
        ):
            self._render_player_template_fields(draft)
            return

        if draft.kind is OptionKind.CHECK:
            ui.select(
                options={
                    "": state.translate("option.default_first"),
                    CHECK_DEFAULT_TRUE: state.translate("option.checked"),
                    CHECK_DEFAULT_FALSE: state.translate("option.unchecked"),
                },
                value=draft.default
                if draft.default in (CHECK_DEFAULT_TRUE, CHECK_DEFAULT_FALSE)
                else "",
                label=state.translate("option.default"),
                on_change=set_default,
            ).classes("w-56")
            return

        if draft.kind is OptionKind.RANGE:
            with ui.row().classes("w-full gap-3 flex-wrap items-end"):
                for label_key, attribute in (
                    ("option.minimum", "minimum"),
                    ("option.maximum", "maximum"),
                    ("option.step", "step"),
                ):
                    ui.input(
                        label=(
                            f"{state.translate(label_key)} "
                            f"({state.translate('common.optional')})"
                        ),
                        value=getattr(draft, attribute),
                        on_change=lambda event, edited=draft, name=attribute: setattr(
                            edited, name, event.value or ""
                        ),
                    ).classes("w-36")
                ui.input(
                    label=default_label, value=draft.default, on_change=set_default
                ).classes("w-56")
            ui.label(
                state.translate("option.range_hint", constant=RANDOM_NUMBER_CONSTANT)
            ).classes("text-xs text-gray-500")
            return

        if draft.kind is OptionKind.LIST:
            ui.textarea(
                label=state.translate("option.choices"),
                value="\n".join(draft.choices),
                on_change=lambda event, edited=draft: setattr(
                    edited, "choices", parse_choices(event.value or "")
                ),
            ).classes("w-full").props("autogrow")
            ui.input(
                label=default_label, value=draft.default, on_change=set_default
            ).classes("w-56")
            ui.label(
                state.translate("option.list_hint", constant=RANDOM_CHOICE_CONSTANT)
            ).classes("text-xs text-gray-500")
            return

        ui.input(
            label=default_label, value=draft.default, on_change=set_default
        ).classes("w-full")
        constants = GAME_TEXT_RUNTIME_CONSTANTS if self._for_games else TEXT_RUNTIME_CONSTANTS
        ui.label(
            state.translate("option.text_hint", constants=", ".join(constants))
        ).classes("text-xs text-gray-500")

    def _render_player_template_fields(self, draft: OptionDraft) -> None:
        """Draws the fields of an option choosing the player creation template.

        The value of such an option is the identifier of a player creation
        template, so the choices and the default value are picked among the
        player creation templates of the server, presented by their name.

        Args:
            draft (OptionDraft): The option to draw.
        """
        state = self.__state
        names = {item.template_id: item.name for item in state.factory_templates}
        unknown = state.translate("game_option.unknown_player_template")
        known = sorted(state.factory_templates, key=lambda item: item.name.lower())
        identifiers = [item.template_id for item in known]
        # The identifiers of templates deleted since are kept, so that saving
        # the template does not silently drop them.
        for identifier in (*draft.choices, draft.default):
            if identifier and identifier not in identifiers:
                identifiers.append(identifier)
        labels = template_choice_labels(identifiers, names, unknown)

        if not state.factory_templates:
            ui.label(state.translate("game_option.no_player_template")).classes(
                "text-xs text-orange-700"
            )

        if draft.kind is OptionKind.LIST:

            def set_choices(event: Any, edited: OptionDraft = draft) -> None:
                """Stores the chosen templates, and redraws the default value.

                Args:
                    event (Any): The change event of the field.
                    edited (OptionDraft): The edited option.
                """
                edited.choices = [str(item) for item in (event.value or [])]
                if edited.default and edited.default not in edited.choices:
                    edited.default = ""
                self._render_options()

            ui.select(
                options=labels,
                value=[choice for choice in draft.choices if choice in labels],
                multiple=True,
                label=state.translate("game_option.player_templates"),
                on_change=set_choices,
            ).classes("w-full").props("use-chips")
            default_options = {"": state.translate("option.default_first")}
            default_options.update(
                {choice: labels[choice] for choice in draft.choices if choice in labels}
            )
        else:
            default_options = {"": state.translate("game_option.no_default_template")}
            default_options.update(labels)

        ui.select(
            options=default_options,
            value=draft.default if draft.default in default_options else "",
            label=state.translate("option.default"),
            on_change=lambda event, edited=draft: setattr(
                edited, "default", event.value or ""
            ),
        ).classes("w-64")

    def _change_kind(self, draft: OptionDraft, value: str) -> None:
        """Changes the type of an option, and redraws its fields.

        The parameters meaningless for the new type are forgotten, an option
        that can no longer give its value to its attribute gives it to the
        first attribute accepting the new type (or stores it in the static
        state when there is none).

        Args:
            draft (OptionDraft): The edited option.
            value (str): The name of the new type.
        """
        kind = OptionKind(value)
        if kind is draft.kind:
            return
        draft.kind = kind
        draft.default = ""
        if draft.target not in option_targets(kind, self.__kind):
            draft.target = OptionTarget.STATIC
        if self._for_games:
            accepted = game_attributes(kind)
            if accepted and draft.attribute not in accepted:
                draft.attribute = accepted[0].value
                draft.choices = []
        self._render_options()

    def _change_target(self, draft: OptionDraft, value: str) -> None:
        """Changes where the value of an option is stored, and redraws it.

        Args:
            draft (OptionDraft): The edited option.
            value (str): The name of the new target.
        """
        target = OptionTarget(value)
        if target is draft.target:
            return
        draft.target = target
        if self._for_games:
            if target is OptionTarget.ATTRIBUTE:
                accepted = game_attributes(draft.kind)
                if accepted and draft.attribute not in accepted:
                    draft.attribute = accepted[0].value
            self._render_options()

    def _change_attribute(self, draft: OptionDraft, value: str) -> None:
        """Changes the attribute of the game receiving the value of an option.

        Choosing or leaving the player creation template of the game changes
        the meaning of the choices and of the default value, so they are
        forgotten. Choosing an attribute that does not accept the type of the
        option switches the option to a type it accepts, forgetting the
        parameters of the former type.

        Args:
            draft (OptionDraft): The edited option.
            value (str): The name of the new attribute.
        """
        if value == draft.attribute:
            return
        template_attribute = GameAttribute.PLAYER_FACTORY_TEMPLATE.value
        if template_attribute in (value, draft.attribute):
            draft.choices = []
            draft.default = ""
        kind = kind_for_attribute(value, draft.kind)
        if kind is not draft.kind:
            draft.kind = kind
            draft.default = ""
            draft.choices = []
        draft.attribute = value
        self._render_options()

    def _add_option(self) -> None:
        """Adds an empty option at the end of the template."""
        self.drafts.append(OptionDraft())
        self._render_options()

    def _remove(self, index: int) -> None:
        """Removes an option from the template.

        Args:
            index (int): The position of the option, starting at 0.
        """
        del self.drafts[index]
        self._render_options()

    def _move(self, index: int, offset: int) -> None:
        """Moves an option up or down in the template.

        Args:
            index (int): The position of the option, starting at 0.
            offset (int): `-1` to move the option up, `1` to move it down.
        """
        target = index + offset
        if not 0 <= target < len(self.drafts):
            return
        self.drafts[index], self.drafts[target] = self.drafts[target], self.drafts[index]
        self._render_options()

    # ------------------------------------------------------------------ #
    # Saving
    # ------------------------------------------------------------------ #
    async def _save(self) -> None:
        """Checks the template and sends it to the server."""
        state = self.__state
        kind = self.__kind
        name = (self.__name.value or "").strip()
        if not name:
            ui.notify(state.translate("templates.name_required"), type="warning")
            return
        try:
            options = build_options(self.drafts, template=kind)
        except OptionDraftError as exc:
            ui.notify(
                state.translate(
                    "templates.invalid_option",
                    index=exc.index if exc.index is not None else "?",
                    reason=state.translate(exc.key),
                ),
                type="warning",
            )
            return
        template_id = (
            self.__template.template_id if self.__template is not None else None
        )
        succeeded, _ = await guarded(
            state,
            lambda: state.save_factory_template(template_id, name, options, kind),
            failure_key="templates.save_failed",
        )
        if succeeded:
            ui.notify(state.translate("templates.saved", name=name), type="positive")
            self.__dialog.close()
            self.__on_saved()
