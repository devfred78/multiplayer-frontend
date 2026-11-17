"""Main area in "Player creation template" mode.

This mode is reserved to a server administrator, on a server offering the
player creation templates (revision 2.1 of the protocol). A template gathers
the options a user fills in a form when joining a game as a player: the game
receives a copy of the options of the template chosen at its creation.

The area lists the templates of the server and lets the administrator create
a new template, and edit or delete an existing one. The editor opens in a
window holding the name of the template and its options, each one with its
type, its name, the place where its value is stored in the player, whether
its value is unique among the players of a game, and the parameters of its
type (bounds, choices, default value).
"""

import logging
from collections.abc import Callable
from typing import Any

from nicegui import ui

from ..constants import (
    RANDOM_CHOICE_CONSTANT,
    RANDOM_NUMBER_CONSTANT,
    TEXT_RUNTIME_CONSTANTS,
    AccessLevel,
    OptionKind,
    OptionTarget,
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
    option_kind_label_key,
    option_target_label_key,
    option_targets,
    parse_choices,
)
from .components import confirm, guarded

logger = logging.getLogger(__name__)


class TemplatesArea:
    """Draws and redraws the main area in "Player creation template" mode."""

    def __init__(self, state: ApplicationState, on_change: Callable[[], Any]):
        """Builds the empty area.

        Args:
            state (ApplicationState): The state to display.
            on_change (Callable[[], Any]): The callable redrawing the whole
                window after the area triggered a change.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[], Any] = on_change
        self.__container: ui.element = ui.column().classes("w-full gap-4")
        self.render()

    def render(self) -> None:
        """Redraws the area from the current state."""
        state = self.__state
        self.__container.clear()
        with self.__container:
            ui.label(state.translate("templates.title")).classes(
                "text-2xl font-semibold"
            )
            if state.access_level < AccessLevel.ADMIN:
                ui.label(state.translate("error.permission_denied")).classes(
                    "text-sm text-gray-600"
                )
                return
            if not state.supports_player_factory:
                ui.label(state.translate("templates.unsupported")).classes(
                    "text-sm text-gray-600"
                )
                return

            ui.label(state.translate("templates.intro")).classes(
                "text-sm text-gray-600"
            )
            ui.button(
                state.translate("templates.create"),
                icon="note_add",
                on_click=lambda: TemplateEditor(state, None, self.__on_change),
            ).props("color=primary")
            self._render_templates()

    def _render_templates(self) -> None:
        """Draws the templates of the server, with their buttons."""
        state = self.__state
        with ui.column().classes("mf-panel gap-1 w-[36rem]"):
            ui.label(state.translate("templates.list")).classes(
                "text-lg font-medium text-gray-700"
            )
            if not state.factory_templates:
                ui.label(state.translate("templates.no_template")).classes(
                    "text-sm text-gray-600"
                )
                return
            for template in sorted(
                state.factory_templates, key=lambda item: item.name.lower()
            ):
                self._render_template(template)

    def _render_template(self, template: TemplateSummary) -> None:
        """Draws one template of the list.

        Args:
            template (TemplateSummary): The template to draw.
        """
        state = self.__state
        with ui.row().classes("w-full items-center gap-2 no-wrap"):
            ui.icon("assignment_ind").classes("text-gray-500")
            ui.label(template.name).classes("grow")
            ui.label(
                state.translate("templates.options_count", count=template.options_count)
            ).classes("text-sm text-gray-600")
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
        layout = ui.context.client.layout
        succeeded, definition = await guarded(
            state,
            lambda: state.factory_template(template.template_id),
            failure_key="templates.read_failed",
        )
        if not succeeded:
            self.__on_change()
            return
        with layout:
            TemplateEditor(state, definition, self.__on_change)

    async def _delete(self, template: TemplateSummary) -> None:
        """Deletes a template, after confirmation.

        Args:
            template (TemplateSummary): The template to delete.
        """
        state = self.__state
        if not await confirm(
            state, state.translate("templates.confirm_delete", name=template.name)
        ):
            return
        succeeded, _ = await guarded(
            state,
            lambda: state.delete_factory_template(template.template_id),
            failure_key="templates.delete_failed",
        )
        if succeeded:
            ui.notify(
                state.translate("templates.deleted", name=template.name),
                type="positive",
            )
        self.__on_change()


class TemplateEditor:
    """Window creating a player creation template, or editing an existing one.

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
    ):
        """Builds and opens the window.

        Args:
            state (ApplicationState): The state providing the localised texts
                and sending the template to the server.
            template (PlayerTemplate | None): The template to edit, or `None`
                to create a new one.
            on_saved (Callable[[], Any]): The callable redrawing the window
                once the template is saved.
        """
        self.__state: ApplicationState = state
        self.__template: PlayerTemplate | None = template
        self.__on_saved: Callable[[], Any] = on_saved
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
                else state.translate("templates.create_title")
            ).classes("text-lg font-medium")
            self.__name: ui.input = ui.input(
                label=state.translate("templates.name"),
                value=template.name if template is not None else "",
            ).classes("w-full")
            if template is not None:
                ui.label(state.translate("templates.edit_hint")).classes(
                    "text-xs text-gray-500"
                )
            ui.label(state.translate("templates.options")).classes(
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
                        kind.value: state.translate(option_kind_label_key(kind))
                        for kind in OptionKind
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
                        target.value: state.translate(option_target_label_key(target))
                        for target in option_targets(draft.kind)
                    },
                    value=draft.target.value,
                    label=state.translate("option.target"),
                    on_change=lambda event, edited=draft: setattr(
                        edited, "target", OptionTarget(event.value)
                    ),
                ).classes("w-56")
                ui.checkbox(
                    state.translate("option.unicity"),
                    value=draft.unicity,
                    on_change=lambda event, edited=draft: setattr(
                        edited, "unicity", bool(event.value)
                    ),
                )
                ui.checkbox(
                    state.translate("option.hide"),
                    value=draft.hide,
                    on_change=lambda event, edited=draft: setattr(
                        edited, "hide", bool(event.value)
                    ),
                )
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
        ui.label(
            state.translate(
                "option.text_hint", constants=", ".join(TEXT_RUNTIME_CONSTANTS)
            )
        ).classes("text-xs text-gray-500")

    def _change_kind(self, draft: OptionDraft, value: str) -> None:
        """Changes the type of an option, and redraws its fields.

        The parameters meaningless for the new type are forgotten, and an
        option that can no longer give its value to the name of the player
        stores it in the static state of the player instead.

        Args:
            draft (OptionDraft): The edited option.
            value (str): The name of the new type.
        """
        kind = OptionKind(value)
        if kind is draft.kind:
            return
        draft.kind = kind
        draft.default = ""
        if draft.target not in option_targets(kind):
            draft.target = OptionTarget.STATIC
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
        name = (self.__name.value or "").strip()
        if not name:
            ui.notify(state.translate("templates.name_required"), type="warning")
            return
        try:
            options = build_options(self.drafts)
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
            lambda: state.save_factory_template(template_id, name, options),
            failure_key="templates.save_failed",
        )
        if succeeded:
            ui.notify(state.translate("templates.saved", name=name), type="positive")
            self.__dialog.close()
            self.__on_saved()
