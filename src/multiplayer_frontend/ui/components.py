"""Graphical elements shared by the four areas of the window.

This module holds the style sheet of the interface and the small elements
reused by several areas: the squares representing a group and a game, the
picker used to choose an avatar or an illustration, the language drop-down
list, and the confirmation window opened before a sensitive action.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from nicegui import run, ui

from ..assets import AssetLibrary
from ..avatar_upload import (
    UploadedAvatar,
    is_uploaded_avatar,
    normalize_image,
    validate_avatar,
)
from ..constants import (
    BYTES_PER_MB,
    SITE_ICON_OUTPUT_SIZE,
    SITE_ICON_PRESETS,
    GameColor,
    TemplateKind,
)
from ..exceptions import AvatarUploadError, FrontendError
from ..models import GameSummary, GroupSummary
from ..site_icon import (
    UPLOADED_SITE_ICON_NAME,
    normalize_site_icon,
    preset_reference,
    validate_site_icon,
)
from ..state import ApplicationState
from ..viewmodel import format_capacity, game_state_label_key
from .image_crop import CropDialog

logger = logging.getLogger(__name__)

# Number of operations started through `guarded` and still running, indexed by
# the identifier of the NiceGUI client of the browser session.
_operations_in_progress: dict[str, int] = {}

# Style sheet of the interface.
STYLE_SHEET = """
<style>
.mf-hoverable { position: relative; }
.mf-hoverable > .mf-hover-panel {
    display: none;
    position: absolute;
    top: 100%;
    right: 0;
    z-index: 40;
    min-width: 20rem;
    padding: 0.75rem;
    background: #ffffff;
    border: 1px solid #c8c8c8;
    border-radius: 0.375rem;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.18);
}
.mf-hoverable:hover > .mf-hover-panel { display: block; }
.mf-square {
    position: relative;
    width: 11rem;
    height: 11rem;
    border-radius: 0.5rem;
    padding: 0.4rem;
    cursor: pointer;
    color: #ffffff;
    overflow: hidden;
    transition: transform 0.1s ease-in-out;
}
.mf-square:hover { transform: scale(1.03); }
.mf-square-title {
    width: 100%;
    text-align: center;
    font-weight: 600;
    line-height: 1.1rem;
    max-height: 2.2rem;
    overflow: hidden;
}
.mf-square-lock { position: absolute; top: 0.3rem; left: 0.3rem; }
.mf-square-marker {
    position: absolute;
    top: 0.3rem;
    right: 0.3rem;
    width: 1.4rem;
    height: 1.4rem;
    border-radius: 50%;
    background: rgba(0, 0, 0, 0.45);
    text-align: center;
    font-weight: 700;
    line-height: 1.4rem;
}
.mf-square-illustration {
    position: absolute;
    top: 2.4rem;
    bottom: 1.9rem;
    left: 0.6rem;
    right: 0.6rem;
    display: flex;
    align-items: center;
    justify-content: center;
}
.mf-square-illustration img { max-height: 100%; max-width: 100%; object-fit: contain; }
.mf-square-footer {
    position: absolute;
    bottom: 0.25rem;
    left: 0.4rem;
    right: 0.4rem;
    display: flex;
    justify-content: space-between;
    font-size: 0.7rem;
}
.mf-group { background: #1d4ed8; }
.mf-game-green { background: #15803d; }
.mf-game-yellow { background: #b59000; }
.mf-game-orange { background: #c2570c; }
.mf-game-red { background: #b91c1c; }
.mf-game-created { box-shadow: 0 0 0 4px #d4af37; }
.mf-picker-panel {
    border: 2px solid #1d4ed8;
    border-radius: 0.375rem;
    background: #eff6ff;
    padding: 0.5rem;
}
.mf-picker-image {
    width: 3.5rem;
    height: 3.5rem;
    object-fit: contain;
    border: 2px solid transparent;
    border-radius: 0.25rem;
    cursor: pointer;
    background: #ffffff;
}
.mf-picker-image.mf-selected { border-color: #1d4ed8; }
.mf-avatar-thumb {
    width: 2.75rem;
    height: 2.75rem;
    object-fit: cover;
    border: 2px solid transparent;
    border-radius: 0.25rem;
    cursor: pointer;
    background: #ffffff;
}
.mf-avatar-thumb.mf-selected { border-color: #1d4ed8; box-shadow: 0 0 0 2px rgba(29, 78, 216, 0.4); }
.mf-flag { width: 1.6rem; height: 1rem; object-fit: cover; border-radius: 2px; }
.mf-admin-drawer {
    position: fixed;
    inset: 0 auto 0 0;
    width: min(23rem, calc(100vw - 44px));
    z-index: 1000;
    transform: translateX(-100%);
    transition: transform 180ms ease-out;
}
.mf-admin-drawer.mf-open { transform: translateX(0); box-shadow: 4px 0 16px #0002; }
.mf-admin-content {
    height: 100%;
    width: 100%;
    flex-wrap: nowrap;
    overflow-y: auto;
    overflow-wrap: anywhere;
    background: white;
    padding: 1rem;
}
.mf-admin-drawer .mf-admin-tab {
    position: absolute;
    left: 100%;
    top: 50%;
    transform: translateY(-50%);
    width: 40px;
    height: 44px;
    padding: 0;
    border-radius: 0 8px 8px 0;
}
@media (prefers-reduced-motion: reduce) {
    .mf-admin-drawer { transition: none; }
}
.mf-panel { border: 1px solid #d4d4d4; border-radius: 0.5rem; padding: 0.75rem; }
.mf-info { display: inline-flex; align-items: center; color: #6b7280; cursor: help; }
.mf-info > .q-icon { font-size: 1.1rem; }
.mf-info > .mf-hover-panel {
    left: 0;
    right: auto;
    width: 24rem;
    color: #374151;
    font-weight: normal;
}
.mf-game-table { width: 100%; border-collapse: separate; border-spacing: 0 0.35rem; }
.mf-game-table th { text-align: left; padding: 0.25rem 0.6rem; font-size: 0.8rem; color: #4b5563; }
.mf-game-table td { padding: 0.4rem 0.6rem; vertical-align: middle; }
.mf-game-row { color: #ffffff; border-radius: 0.375rem; }
.mf-game-row td:first-child { border-top-left-radius: 0.375rem; border-bottom-left-radius: 0.375rem; }
.mf-game-row td:last-child { border-top-right-radius: 0.375rem; border-bottom-right-radius: 0.375rem; }
.mf-game-row-name { font-weight: 600; }
.mf-count-current { font-size: 1.1em; font-weight: 700; }
</style>
"""

# Client-side handler of the information badges. The panel is normally drawn
# below the badge; when the browser window does not leave enough room there,
# it is drawn above it. Whatever the case, its position is clamped inside the
# visible area, and the panel itself becomes scrollable if the window is very
# small.
INFO_BADGE_MOUSE_ENTER = """(event) => {
    const badge = event.currentTarget;
    const panel = badge.querySelector(':scope > .mf-hover-panel');
    if (!panel) return;
    const margin = 8;
    panel.style.maxHeight = `calc(100vh - ${2 * margin}px)`;
    panel.style.maxWidth = `calc(100vw - ${2 * margin}px)`;
    panel.style.overflowY = 'auto';
    const box = badge.getBoundingClientRect();
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const left = Math.max(margin, Math.min(box.left, window.innerWidth - width - margin));
    let top;
    if (box.bottom + margin + height <= window.innerHeight) {
        top = box.bottom + margin;
    } else if (box.top - margin - height >= 0) {
        top = box.top - margin - height;
    } else {
        top = Math.max(margin, Math.min(box.top - height / 2, window.innerHeight - height - margin));
    }
    panel.style.position = 'fixed';
    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
}"""

# Background class of a game square, per game colour.
GAME_COLOR_CLASSES: dict[GameColor, str] = {
    GameColor.GREEN: "mf-game-green",
    GameColor.YELLOW: "mf-game-yellow",
    GameColor.ORANGE: "mf-game-orange",
    GameColor.RED: "mf-game-red",
}


async def run_blocking(operation: Callable[..., Any], *arguments: Any) -> Any:
    """Runs a blocking operation without freezing the interface.

    The session talking to the multiplayer server uses blocking sockets, so
    every call to it is delegated to a worker thread.

    Args:
        operation (Callable[..., Any]): The blocking callable to run.
        *arguments: The positional arguments of the callable.

    Returns:
        Any: The value returned by the callable.
    """
    return await run.io_bound(operation, *arguments)


async def guarded(
    state: ApplicationState,
    operation: Callable[..., Any],
    *arguments: Any,
    failure_key: str = "error.server",
) -> tuple[bool, Any]:
    """Runs a blocking operation and reports its failure to the user.

    Args:
        state (ApplicationState): The state providing the localised texts.
        operation (Callable[..., Any]): The blocking callable to run.
        *arguments: The positional arguments of the callable.
        failure_key (str): The translation key of the message displayed when
            the operation fails. It receives a `reason` argument. Defaults to
            `"error.server"`.

    While the operation runs, the browser session is marked as busy, so that
    the automatic updates do not redraw the area holding the element that
    started it: the caller could no longer display anything afterwards.

    Returns:
        tuple[bool, Any]: `(True, result)` when the operation succeeded, and
        `(False, None)` when it failed.
    """
    client_id = ui.context.client.id
    _operations_in_progress[client_id] = _operations_in_progress.get(client_id, 0) + 1
    try:
        result = await run_blocking(operation, *arguments)
    except (FrontendError, ValueError) as exc:
        logger.info("The operation %s failed: %s", operation, exc)
        reason_key = getattr(exc, "reason_key", None)
        message = (
            state.translate(reason_key)
            if isinstance(reason_key, str)
            else state.translate(failure_key, reason=str(exc))
        )
        ui.notify(message, type="negative")
        return False, None
    else:
        return True, result
    finally:
        remaining = _operations_in_progress.pop(client_id, 1) - 1
        if remaining > 0:
            _operations_in_progress[client_id] = remaining


def operation_in_progress(client_id: str) -> bool:
    """Tells whether a browser session waits for an operation.

    Args:
        client_id (str): The identifier of the NiceGUI client of the browser
            session.

    Returns:
        bool: `True` while an operation started through `guarded` runs.
    """
    return _operations_in_progress.get(client_id, 0) > 0


async def confirm(state: ApplicationState, message: str) -> bool:
    """Opens a confirmation window and waits for the answer of the user.

    Args:
        state (ApplicationState): The state providing the localised texts.
        message (str): The question asked to the user.

    Returns:
        bool: `True` when the user confirmed the action.
    """
    with ui.dialog() as dialog, ui.card():
        ui.label(message).classes("text-base")
        with ui.row().classes("justify-end w-full"):
            ui.button(
                state.translate("common.cancel"), on_click=lambda: dialog.submit(False)
            ).props("flat")
            ui.button(
                state.translate("common.confirm"), on_click=lambda: dialog.submit(True)
            ).props("color=primary")
    return bool(await dialog)


async def ask_password(state: ApplicationState, title: str) -> str | None:
    """Opens a window asking for a password.

    Args:
        state (ApplicationState): The state providing the localised texts.
        title (str): The title of the window.

    Returns:
        str | None: The password typed by the user, or `None` when the user
        cancelled the window.
    """
    with ui.dialog() as dialog, ui.card():
        ui.label(title).classes("text-base font-medium")
        field = ui.input(
            label=state.translate("connection.password"), password=True
        ).props("autofocus")
        field.on(
            "keydown.enter", lambda: dialog.submit(field.value or "")
        )
        with ui.row().classes("justify-end w-full"):
            ui.button(
                state.translate("common.cancel"), on_click=lambda: dialog.submit(None)
            ).props("flat")
            ui.button(
                state.translate("common.ok"),
                on_click=lambda: dialog.submit(field.value or ""),
            ).props("color=primary")
    return await dialog


def message_dialog(state: ApplicationState, title: str, body: str) -> None:
    """Opens a window displaying a message.

    The window is attached to the layout of the page rather than to the area
    that opened it, because that area is usually redrawn right afterwards,
    which would delete the window together with the rest of its content.

    Args:
        state (ApplicationState): The state providing the localised texts.
        title (str): The title of the window.
        body (str): The message displayed in the window.
    """
    with ui.context.client.layout, ui.dialog() as dialog, ui.card():
        ui.label(title).classes("text-lg font-medium")
        ui.label(body).classes("text-base")
        with ui.row().classes("justify-end w-full"):
            ui.button(
                state.translate("common.close"), on_click=dialog.close
            ).props("color=primary")
    dialog.open()


def render_avatar(
    assets: AssetLibrary,
    avatar: str | None,
    *,
    is_admin: bool = False,
    size: int = 32,
    classes: str = "rounded",
) -> ui.element:
    """Renders a user avatar by layering background and character images, or using default SVG.

    Args:
        assets (AssetLibrary): The image asset library.
        avatar (str | None): The encoded avatar key (background:character), SVG file name, or legacy name.
        is_admin (bool): Whether the user is a server administrator. If true, an "ADMIN" badge
            is overlaid at the bottom of the avatar. Defaults to False.
        size (int): Dimension in pixels (width and height). Defaults to 32.
        classes (str): Additional CSS classes for the container. Defaults to "rounded".

    Returns:
        ui.element: The avatar container element.
    """
    bg_url, char_url = assets.avatar_urls(avatar, size=size)
    with ui.element("div").classes(
        f"relative overflow-hidden inline-block shrink-0 {classes}"
    ).style(
        f"width: {size}px; height: {size}px; min-width: {size}px; min-height: {size}px;"
    ) as container:
        if bg_url:
            ui.image(bg_url).classes("absolute inset-0 w-full h-full").style("object-fit: cover;")
        if char_url:
            ui.image(char_url).classes("absolute inset-0 w-full h-full").style("object-fit: cover;")
        elif not bg_url:
            fallback = assets.avatar_url(avatar, size=size) or assets.default_avatar_url
            if fallback:
                ui.image(fallback).classes("absolute inset-0 w-full h-full").style("object-fit: cover;")
            else:
                ui.icon("account_circle").classes("w-full h-full text-gray-400")
        if is_admin:
            badge_height = max(8, int(size * 0.28))
            font_size = max(7, int(size * 0.22))
            ui.label("ADMIN").classes(
                "absolute bottom-0 left-0 right-0 font-bold text-center leading-none tracking-tighter select-none pointer-events-none"
            ).style(
                f"font-size: {font_size}px; height: {badge_height}px; line-height: {badge_height}px; background-color: #dc2626; color: #ffffff;"
            )
    return container


class AvatarPicker:
    """Button opening a highlighted area to choose an avatar.

    The button displays the current choice with a small preview, and pressing
    it reveals a larger preview, a zone to upload a personal image, and two
    sub-zones with thumbnails for the background and the character of a
    catalog avatar.

    Attributes:
        value (str | None): The encoded selected avatar, or the reference of
            an uploaded image.
        selected_background (str | None): The selected background identifier.
        selected_character (str | None): The selected character identifier.
        upload (UploadedAvatar | None): The image selected by the user, still
            waiting to be stored when the window is saved.
    """

    def __init__(
        self,
        state: ApplicationState,
        label: str,
        value: str | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
    ):
        """Builds the avatar picker.

        Args:
            state (ApplicationState): The state providing the images and the
                localised texts.
            label (str): The text of the button opening the picker.
            value (str | None): The avatar selected initially. Defaults to `None`.
            on_change (Callable[[str], None] | None): A callable invoked with
                the encoded key of the newly selected avatar. Defaults to `None`.
        """
        self.__state: ApplicationState = state
        self.__on_change: Callable[[str], None] | None = on_change
        self.upload: UploadedAvatar | None = None
        self.__staged_path: Path | None = None
        self.__large_bg: ui.image | None = None
        self.__large_char: ui.image | None = None
        assets = state.assets

        bg_init, char_init = assets.split_avatar(value)
        self.selected_background: str | None = bg_init or assets.default_background
        self.selected_character: str | None = char_init or assets.default_character
        if is_uploaded_avatar(value):
            self.value: str | None = value
        elif self.selected_background and self.selected_character:
            self.value = f"{self.selected_background}:{self.selected_character}"
        elif self.selected_character or self.selected_background:
            self.value = self.selected_character or self.selected_background
        else:
            self.value = value or assets.default_avatar

        with ui.column().classes("gap-1 w-full"):
            with ui.row().classes("items-center gap-2"):
                ui.button(label, on_click=self._toggle).props("outline dense")
                self.__button_preview = ui.element("div").classes(
                    "relative overflow-hidden inline-block shrink-0 rounded border border-gray-300"
                ).style("width: 36px; height: 36px; min-width: 36px; min-height: 36px;")
                with self.__button_preview:
                    self.__btn_bg = ui.image("").classes(
                        "absolute inset-0 w-full h-full"
                    ).style("object-fit: cover;")
                    self.__btn_char = ui.image("").classes(
                        "absolute inset-0 w-full h-full"
                    ).style("object-fit: cover;")
            self.__panel = ui.column().classes("mf-picker-panel gap-3 w-full")
            self.__panel.set_visibility(False)
        self._fill_panel()
        self._update_previews()

    def _toggle(self) -> None:
        """Shows or hides the area holding the avatar choices."""
        self.__panel.set_visibility(not self.__panel.visible)

    def _preview_sources(self, size: int) -> tuple[str, str]:
        """Returns the images to layer in the previews.

        Args:
            size (int): The dimension of the catalog images, in pixels.

        Returns:
            tuple[str, str]: The URL of the background and the URL of the
                character. An uploaded image is returned alone as the second
                URL, since it is a complete illustration.
        """
        assets = self.__state.assets
        if self.upload is not None:
            return "", self.upload.data_url
        is_uploaded = is_uploaded_avatar(self.value)
        if is_uploaded:
            return "", assets.uploaded_avatar_url(self.value) or (
                assets.default_avatar_url or ""
            )
        background = assets.background_url(self.selected_background, size=size) or ""
        character = assets.character_url(self.selected_character, size=size) or ""
        if not background and not character:
            return "", assets.avatar_url(self.value, size=size) or (
                assets.default_avatar_url or ""
            )
        return background, character

    def _update_previews(self) -> None:
        """Refreshes the small and the large previews of the current choice."""
        background, character = self._preview_sources(64)
        self.__btn_bg.set_source(background)
        self.__btn_bg.set_visibility(bool(background))
        self.__btn_char.set_source(character)
        self.__btn_char.set_visibility(bool(character))
        if self.__large_bg is not None:
            background, character = self._preview_sources(128)
            self.__large_bg.set_source(background)
            self.__large_bg.set_visibility(bool(background))
            if self.__large_char is not None:
                self.__large_char.set_source(character)
                self.__large_char.set_visibility(bool(character))

    def _fill_panel(self) -> None:
        """Draws the preview, the upload zone and the catalog sub-zones."""
        self.__panel.clear()
        state = self.__state
        assets = state.assets

        with self.__panel:
            # Preview area
            with ui.card().classes("w-full p-2 bg-gray-50 items-center justify-center"):
                ui.label(state.translate("account.preview")).classes(
                    "text-xs font-semibold uppercase text-gray-500 mb-1"
                )
                with ui.element("div").classes(
                    "relative overflow-hidden rounded-lg shadow border border-gray-300"
                ).style("width: 128px; height: 128px; min-width: 128px; min-height: 128px;"):
                    background, character = self._preview_sources(128)
                    self.__large_bg = ui.image(background).classes(
                        "absolute inset-0 w-full h-full"
                    ).style("object-fit: cover;")
                    self.__large_bg.set_visibility(bool(background))
                    self.__large_char = ui.image(character).classes(
                        "absolute inset-0 w-full h-full"
                    ).style("object-fit: cover;")
                    self.__large_char.set_visibility(bool(character))

            # Zone to upload a personal image
            with ui.column().classes("w-full gap-1"):
                ui.label(state.translate("account.custom_image")).classes(
                    "text-sm font-medium text-gray-700"
                )
                ui.label(
                    state.translate(
                        "account.upload_hint",
                        size=state.config.max_avatar_file_size // BYTES_PER_MB,
                    )
                ).classes("text-xs text-gray-500")
                ui.upload(
                    on_upload=self._on_upload,
                    on_rejected=self._on_rejected,
                    auto_upload=True,
                    max_files=1,
                    max_file_size=state.config.max_avatar_file_size,
                ).props('accept=".jpg,.jpeg,.png,image/jpeg,image/png" flat dense')

            # Background sub-zone
            if assets.backgrounds:
                with ui.column().classes("w-full gap-1"):
                    ui.label(state.translate("account.background")).classes(
                        "text-sm font-medium text-gray-700"
                    )
                    with ui.row().classes("gap-2 flex-wrap max-h-36 overflow-y-auto p-1"):
                        for bg in assets.backgrounds:
                            bg_url = assets.background_url(bg, size=64) or ""
                            img = ui.image(bg_url).classes("mf-avatar-thumb")
                            if bg == self.selected_background and self.upload is None:
                                img.classes(add="mf-selected")
                            img.on(
                                "click",
                                lambda _=None, chosen=bg: self._select_background(chosen),
                            )

            # Character sub-zone
            if assets.characters:
                with ui.column().classes("w-full gap-1"):
                    ui.label(state.translate("account.character")).classes(
                        "text-sm font-medium text-gray-700"
                    )
                    with ui.row().classes("gap-2 flex-wrap max-h-36 overflow-y-auto p-1"):
                        for char in assets.characters:
                            char_url = assets.character_url(char, size=64) or ""
                            img = ui.image(char_url).classes("mf-avatar-thumb")
                            if char == self.selected_character and self.upload is None:
                                img.classes(add="mf-selected")
                            img.on(
                                "click",
                                lambda _=None, chosen=char: self._select_character(chosen),
                            )

    async def _on_upload(self, event: Any) -> None:
        """Accepts an image and opens the window used to crop it.

        The original image is temporarily written to the disk; the window
        deletes that file when it closes, whether the crop is validated or
        cancelled. Only the cropped image is kept as the avatar choice.

        Args:
            event (Any): The NiceGUI upload event holding the image.
        """
        data = await event.file.read()
        try:
            file_name = validate_avatar(
                UploadedAvatar(event.file.name, event.file.content_type, data),
                self.__state.config.max_avatar_file_size,
            )
            image_format = "JPEG" if file_name == "avatar.jpg" else "PNG"
            data = normalize_image(data, image_format)
            upload = UploadedAvatar(
                name=event.file.name,
                content_type=event.file.content_type,
                data=data,
            )
            staged_path = self.__state.avatar_store.stage(upload)
        except AvatarUploadError as exc:
            ui.notify(self.__state.translate(exc.reason_key), type="negative")
            return
        self.upload = None
        self.__staged_path = staged_path
        try:
            CropDialog(
                self.__state,
                upload,
                staged_path,
                self._accept_crop,
                self._cancel_crop,
            )
        except Exception:
            self.__state.avatar_store.discard(staged_path)
            self.__staged_path = None
            raise

    def _accept_crop(self, cropped: UploadedAvatar) -> None:
        """Keeps the cropped image as the avatar choice.

        Args:
            cropped (UploadedAvatar): The image produced by the crop window.
        """
        self.upload = cropped
        self.__staged_path = None
        ui.notify(self.__state.translate("account.upload_ready"), type="positive")
        self._fill_panel()
        self._update_previews()
        if self.__on_change is not None:
            self.__on_change(self.value)

    def _cancel_crop(self) -> None:
        """Gives up the upload and restores the previous avatar choice."""
        self.upload = None
        self.__staged_path = None
        self._fill_panel()
        self._update_previews()

    def _on_rejected(self, event: Any) -> None:
        """Reports an image refused by the uploader before it arrives.

        Args:
            event (Any): The NiceGUI rejection event.
        """
        ui.notify(self.__state.translate("account.upload_rejected"), type="warning")

    def _select_background(self, bg_key: str) -> None:
        """Selects a background, giving up any uploaded image.

        Args:
            bg_key (str): The identifier of the selected background.
        """
        self.selected_background = bg_key
        self.upload = None
        self._update_selection()

    def _select_character(self, char_key: str) -> None:
        """Selects a character, giving up any uploaded image.

        Args:
            char_key (str): The identifier of the selected character.
        """
        self.selected_character = char_key
        self.upload = None
        self._update_selection()

    def _update_selection(self) -> None:
        """Updates the selection, preview elements and invokes on_change."""
        if self.selected_background and self.selected_character:
            self.value = f"{self.selected_background}:{self.selected_character}"
        elif self.selected_character or self.selected_background:
            self.value = self.selected_character or self.selected_background
        self._update_previews()
        self._fill_panel()
        if self.__on_change is not None and self.value is not None:
            self.__on_change(self.value)


class ImagePicker:
    """Button opening a highlighted area to choose an image.

    The picker is used both for the avatar of a user and for the illustration
    of a group or of a game: the button displays the current choice, and
    pressing it reveals the available images as square pictures.

    Attributes:
        value (str | None): The file name of the selected image.
    """

    def __init__(
        self,
        state: ApplicationState,
        label: str,
        names: tuple[str, ...],
        value: str | None = None,
        *,
        avatars: bool = False,
        on_change: Callable[[str], None] | None = None,
    ):
        """Builds the picker.

        Args:
            state (ApplicationState): The state providing the images and the
                localised texts.
            label (str): The text of the button opening the picker.
            names (tuple[str, ...]): The file names of the selectable images.
            value (str | None): The file name selected initially. Defaults to
                `None`.
            avatars (bool): Whether the images are avatars rather than
                illustrations. Defaults to `False`.
            on_change (Callable[[str], None] | None): A callable invoked with
                the file name of the newly selected image. Defaults to `None`.
        """
        self.value: str | None = value
        self.__state: ApplicationState = state
        self.__names: tuple[str, ...] = names
        self.__avatars: bool = avatars
        self.__on_change: Callable[[str], None] | None = on_change

        with ui.column().classes("gap-1"):
            with ui.row().classes("items-center gap-2"):
                ui.button(label, on_click=self._toggle).props("outline dense")
                self.__preview = ui.image(self._url(self.value)).classes(
                    "mf-picker-image"
                )
            self.__panel = ui.row().classes("mf-picker-panel gap-2 flex-wrap")
            self.__panel.set_visibility(False)
        self._fill_panel()

    def _url(self, name: str | None) -> str:
        """Returns the URL of an image.

        Args:
            name (str | None): The file name of the image.

        Returns:
            str: The URL of the image, or an empty string when unavailable.
        """
        assets = self.__state.assets
        url = assets.avatar_url(name) if self.__avatars else assets.illustration_url(name)
        return url or ""

    def _toggle(self) -> None:
        """Shows or hides the area holding the selectable images."""
        self.__panel.set_visibility(not self.__panel.visible)

    def _fill_panel(self) -> None:
        """Draws one clickable picture per selectable image."""
        self.__panel.clear()
        if not self.__names:
            with self.__panel:
                ui.label(self.__state.translate("common.none"))
            return
        with self.__panel:
            for name in self.__names:
                image = ui.image(self._url(name)).classes("mf-picker-image")
                if name == self.value:
                    image.classes(add="mf-selected")
                image.on("click", lambda _=None, chosen=name: self._select(chosen))

    def _select(self, name: str) -> None:
        """Selects an image.

        Args:
            name (str): The file name of the selected image.
        """
        self.value = name
        self.__preview.set_source(self._url(name))
        self.__panel.set_visibility(False)
        self._fill_panel()
        if self.__on_change is not None:
            self.__on_change(name)


class SiteIconPicker:
    """Grid of preset site icons and zone to upload a personal icon.

    The ten preset icons are drawn as two rows of five clickable pictures. A
    personal image may be uploaded instead; it is cropped to a square by the
    same window as the avatars and kept pending until the settings are saved.

    Attributes:
        value (str): The reference of the selected icon.
        upload (UploadedAvatar | None): The cropped personal icon, waiting to
            be stored when the settings are saved.
    """

    def __init__(self, state: ApplicationState, value: str | None = None):
        """Builds the icon picker.

        Args:
            state (ApplicationState): The state providing the icons, the
                texts and the icon storage.
            value (str | None): The reference initially selected. Defaults to
                `None`, which selects the default icon.
        """
        self.__state = state
        self.value: str = value or ""
        self.upload: UploadedAvatar | None = None
        self.__staged_path: Path | None = None
        self.__preset_images: dict[str, ui.image] = {}

        with ui.column().classes("w-full gap-2"):
            ui.label(state.translate("settings.site_icon_presets")).classes(
                "text-sm font-medium text-gray-700"
            )
            with ui.grid(rows=2, columns=5).classes("w-full gap-2 justify-items-center"):
                for name in SITE_ICON_PRESETS:
                    reference = preset_reference(name)
                    image = ui.image(
                        state.assets.site_icon_url(reference) or ""
                    ).classes("mf-picker-image")
                    image.on(
                        "click",
                        lambda _=None, chosen=reference: self._select(chosen),
                    )
                    self.__preset_images[reference] = image

            ui.label(state.translate("settings.site_icon_custom")).classes(
                "text-sm font-medium text-gray-700"
            )
            ui.label(
                state.translate(
                    "settings.site_icon_hint",
                    size=state.config.max_avatar_file_size // BYTES_PER_MB,
                )
            ).classes("text-xs text-gray-500")
            ui.upload(
                on_upload=self._on_upload,
                on_rejected=self._on_rejected,
                auto_upload=True,
                max_files=1,
                max_file_size=state.config.max_avatar_file_size,
            ).props(
                'accept=".ico,.bmp,.jpg,.jpeg,.png,image/x-icon,image/bmp,'
                'image/jpeg,image/png" flat dense'
            )
            self.__upload_image = ui.image("").classes("mf-picker-image")
        self._refresh()

    def _refresh(self) -> None:
        """Highlights the selected icon and shows a pending personal icon."""
        for reference, image in self.__preset_images.items():
            if reference == self.value and self.upload is None:
                image.classes(add="mf-selected")
            else:
                image.classes(remove="mf-selected")
        if self.upload is None:
            self.__upload_image.set_source("")
            self.__upload_image.classes(remove="mf-selected")
        else:
            self.__upload_image.set_source(self.upload.data_url)
            self.__upload_image.classes(add="mf-selected")

    def _select(self, reference: str) -> None:
        """Selects a preset icon, giving up a pending personal image.

        Args:
            reference (str): The reference of the selected icon.
        """
        self.value = reference
        self.upload = None
        self._refresh()

    async def _on_upload(self, event: Any) -> None:
        """Accepts an image and opens the window cropping it to a square.

        Args:
            event (Any): The NiceGUI upload event holding the image.
        """
        data = await event.file.read()
        try:
            upload = UploadedAvatar(event.file.name, event.file.content_type, data)
            validate_site_icon(upload, self.__state.config.max_avatar_file_size)
            upload = UploadedAvatar(
                event.file.name, "image/png", normalize_site_icon(data)
            )
            staged_path = self.__state.site_icon_store.stage(upload)
        except AvatarUploadError as exc:
            ui.notify(self.__state.translate(exc.reason_key), type="negative")
            return
        self.upload = None
        self.__staged_path = staged_path
        try:
            CropDialog(
                self.__state,
                upload,
                staged_path,
                self._accept_crop,
                self._cancel_crop,
                store=self.__state.site_icon_store,
                output_format="PNG",
                output_size=SITE_ICON_OUTPUT_SIZE,
            )
        except Exception:
            self.__state.site_icon_store.discard(staged_path)
            self.__staged_path = None
            raise

    def _accept_crop(self, cropped: UploadedAvatar) -> None:
        """Keeps the cropped image as the personal icon.

        Args:
            cropped (UploadedAvatar): The image produced by the crop window.
        """
        self.upload = cropped
        self.value = UPLOADED_SITE_ICON_NAME
        self.__staged_path = None
        ui.notify(self.__state.translate("account.upload_ready"), type="positive")
        self._refresh()

    def _cancel_crop(self) -> None:
        """Gives up the upload and restores the previous icon."""
        self.upload = None
        self.__staged_path = None
        self._refresh()

    def _on_rejected(self, event: Any) -> None:
        """Reports an image refused by the uploader before it arrives.

        Args:
            event (Any): The NiceGUI rejection event.
        """
        ui.notify(self.__state.translate("account.upload_rejected"), type="warning")


class LanguageSelect:
    """Drop-down list to choose a language.

    Each item of the list shows the flag of the language followed by its name
    written in the language currently used by the interface.

    Attributes:
        value (str): The code of the selected language.
    """

    def __init__(
        self,
        state: ApplicationState,
        value: str | None = None,
        *,
        on_change: Callable[[str], Any] | None = None,
    ):
        """Builds the drop-down list.

        Args:
            state (ApplicationState): The state providing the available
                languages and the localised texts.
            value (str | None): The language selected initially. When `None`,
                the language of the interface is selected. Defaults to `None`.
            on_change (Callable[[str], Any] | None): A callable invoked with
                the code of the newly selected language. Defaults to `None`.
        """
        self.value: str = value or state.translator.language
        self.__state: ApplicationState = state
        self.__on_change: Callable[[str], Any] | None = on_change

        with ui.element("div").classes("mf-hoverable"):
            self.__button = ui.button(on_click=self._toggle).props("outline dense")
            self.__panel = ui.column().classes("mf-picker-panel gap-1")
            self.__panel.set_visibility(False)
        self._fill_panel()
        self._update_button()

    @property
    def codes(self) -> tuple[str, ...]:
        """The codes of the languages offered by the list.

        Returns:
            tuple[str, ...]: The available language codes.
        """
        available = self.__state.config.available_languages
        known = self.__state.translator.available_languages
        return tuple(code for code in available if code in known) or available

    def _toggle(self) -> None:
        """Shows or hides the list of the languages."""
        self.__panel.set_visibility(not self.__panel.visible)

    def _update_button(self) -> None:
        """Redraws the button showing the selected language."""
        self.__button.clear()
        with self.__button, ui.row().classes("items-center gap-2 no-wrap"):
            flag = self.__state.translator.language_flag(self.value)
            if flag:
                ui.image(flag).classes("mf-flag")
            ui.label(self.__state.translator.language_name(self.value)).classes(
                "normal-case"
            )
            ui.icon("expand_more")

    def _fill_panel(self) -> None:
        """Draws one clickable row per available language."""
        self.__panel.clear()
        with self.__panel:
            for code in self.codes:
                row = ui.row().classes(
                    "items-center gap-2 no-wrap cursor-pointer p-1 rounded "
                    "hover:bg-blue-100"
                )
                with row:
                    flag = self.__state.translator.language_flag(code)
                    if flag:
                        ui.image(flag).classes("mf-flag")
                    ui.label(self.__state.translator.language_name(code))
                row.on("click", lambda _=None, chosen=code: self._select(chosen))

    def _select(self, code: str) -> None:
        """Selects a language.

        Args:
            code (str): The code of the selected language.
        """
        self.value = code
        self.__panel.set_visibility(False)
        self._update_button()
        if self.__on_change is not None:
            self.__on_change(code)


def group_square(
    state: ApplicationState,
    group: GroupSummary,
    on_click: Callable[[GroupSummary], Any],
    *,
    illustration_size: int = 64,
) -> None:
    """Draws the square representing a group.

    The square shows the name of the group at the top, a padlock when the
    group is password-protected, a template pictogram when its games are
    created from a game creation template, its illustration in the centre and
    its number of games at the bottom.

    Args:
        state (ApplicationState): The state providing the images and texts.
        group (GroupSummary): The group to draw.
        on_click (Callable[[GroupSummary], Any]): The handler called when the
            square is clicked.
        illustration_size (int): Dimension of the illustration in pixels.
            Defaults to 64.
    """
    square = ui.element("div").classes("mf-square mf-group")
    with square:
        ui.label(group.name).classes("mf-square-title")
        if group.requires_password:
            with ui.element("div").classes("mf-square-lock"):
                ui.icon("lock").tooltip(state.translate("group.password_protected"))
        if group.has_game_factory:
            template_name = state.template_name(
                TemplateKind.GAME, group.game_factory_template_id
            )
            with ui.element("div").classes("mf-square-marker"):
                ui.icon("dashboard_customize").tooltip(
                    state.translate("group.game_template_named", name=template_name)
                    if template_name
                    else state.translate("group.game_template")
                )
        illustration = state.assets.illustration_url(
            state.config.group_illustration(group.group_id)
        )
        if illustration:
            with ui.element("div").classes("mf-square-illustration"):
                ui.image(illustration).style(
                    f"width: {illustration_size}px; height: {illustration_size}px;"
                )
        with ui.element("div").classes("mf-square-footer"):
            ui.label(state.translate("group.games_count", count=group.games_count))
    square.on("click", lambda _=None: on_click(group))


def game_square(
    state: ApplicationState,
    game: GameSummary,
    on_click: Callable[[GameSummary], Any],
    *,
    marker: str | None = None,
    created: bool = False,
    illustration_size: int = 64,
) -> None:
    """Draws the square representing a game.

    The square shows the name of the game at the top, a padlock when the game
    is password-protected, its illustration in the centre, and its numbers of
    players and spectators at the bottom. Its colour depends on the state of
    the game, and it is framed in gold when the user created the game.

    Args:
        state (ApplicationState): The state providing the images and texts.
        game (GameSummary): The game to draw.
        on_click (Callable[[GameSummary], Any]): The handler called when the
            square is clicked.
        marker (str | None): A one-letter marker drawn at the top right, used
            to tell whether the user takes part as a player or as a
            spectator. Defaults to `None`.
        created (bool): Whether the user created the game, which frames the
            square in gold. Defaults to `False`.
        illustration_size (int): Dimension of the illustration in pixels.
            Defaults to 64.
    """
    square = ui.element("div").classes(
        f"mf-square {GAME_COLOR_CLASSES[game.color]}"
    )
    if created:
        square.classes("mf-game-created")
    with square:
        ui.label(game.name).classes("mf-square-title")
        if game.requires_password:
            with ui.element("div").classes("mf-square-lock"):
                ui.icon("lock").tooltip(state.translate("game.password_protected"))
        if marker:
            with ui.element("div").classes("mf-square-marker"):
                ui.label(marker)
        illustration = state.assets.illustration_url(
            state.illustration_of_game(game)
        )
        if illustration:
            with ui.element("div").classes("mf-square-illustration"):
                ui.image(illustration).style(
                    f"width: {illustration_size}px; height: {illustration_size}px;"
                )
        with ui.element("div").classes("mf-square-footer"):
            ui.label(
                state.translate(
                    "game.players",
                    count=game.players_count,
                    maximum=_maximum(state, game.max_players),
                )
            )
            ui.label(
                state.translate(
                    "game.spectators",
                    count=game.observers_count,
                    maximum=_maximum(state, game.max_observers),
                )
            )
    square.tooltip(state.translate(game_state_label_key(game.state)))
    square.on("click", lambda _=None: on_click(game))


def _maximum(state: ApplicationState, maximum: int | None) -> str:
    """Formats a maximum number of participants.

    Args:
        state (ApplicationState): The state providing the localised texts.
        maximum (int | None): The maximum, or `None` when unlimited.

    Returns:
        str: The maximum, or the symbol of an unlimited number.
    """
    if maximum is None:
        return state.translate("game.unlimited")
    return str(maximum)


def capacity_label(count: int, maximum: int | None) -> str:
    """Formats a number of participants out of its maximum.

    Args:
        count (int): The current number of participants.
        maximum (int | None): The maximum, or `None` when unlimited.

    Returns:
        str: The formatted value, for example `"3/5"`.
    """
    return format_capacity(count, maximum)


def section(state: ApplicationState, title_key: str) -> ui.column:
    """Opens a titled section of the main area.

    Args:
        state (ApplicationState): The state providing the localised texts.
        title_key (str): The translation key of the title of the section.

    Returns:
        ui.column: The column holding the content of the section.
    """
    column = ui.column().classes("w-full gap-2")
    with column:
        ui.label(state.translate(title_key)).classes(
            "text-lg font-medium text-gray-700"
        )
    return column


def language_options(state: ApplicationState) -> dict[str, str]:
    """Returns the languages offered by a plain drop-down list.

    This is used where a picture cannot be displayed, and keeps the names
    written in the language currently used by the interface.

    Args:
        state (ApplicationState): The state providing the localised texts.

    Returns:
        dict[str, str]: The name of each available language, indexed by code.
    """
    return {
        code: state.translator.language_name(code)
        for code in state.config.available_languages
    }
