"""Window cropping an image uploaded as an avatar.

The window shows the original image with a square frame the user may drag and
resize. The cropped avatar is built only once, when the user validates, so
moving the frame stays responsive. The original image is written to a
temporary file when the upload arrives and that file is removed when the
window closes, whether the crop was validated or cancelled.

The frame is drawn as an SVG overlay on a NiceGUI interactive image: its mouse
events already give coordinates in pixels of the original image, which keeps
the crop accurate for rectangular pictures as well.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nicegui import ui
from nicegui.events import MouseEventArguments
from PIL import Image, ImageOps, UnidentifiedImageError

from ..avatar_upload import UploadedAvatar
from ..constants import AVATAR_OUTPUT_SIZE
from ..exceptions import AvatarUploadError
from ..state import ApplicationState

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CropArea:
    """The square part of the original image selected by the user.

    The coordinates are expressed in pixels of the original image.

    Attributes:
        x (int): The horizontal position of the left edge.
        y (int): The vertical position of the top edge.
        size (int): The side of the square.
    """

    x: int
    y: int
    size: int

    @classmethod
    def from_args(cls, args: dict[str, Any]) -> CropArea | None:
        """Builds an area from values emitted by an external component.

        Args:
            args (dict[str, Any]): The values describing the area.

        Returns:
            CropArea | None: The area, or `None` when the values are invalid.
        """
        try:
            x, y, size = (int(args[key]) for key in ("x", "y", "size"))
        except (KeyError, TypeError, ValueError):
            return None
        if x < 0 or y < 0 or size <= 0:
            return None
        return cls(x, y, size)


def crop_image(
    data: bytes,
    area: CropArea,
    image_format: str,
    size: int = AVATAR_OUTPUT_SIZE,
) -> bytes:
    """Crops and resizes an image into a square avatar.

    Args:
        data (bytes): The content of the original image.
        area (CropArea): The square area to keep.
        image_format (str): The format of the original image, `JPEG` or `PNG`.
        size (int): The side of the resulting image. Defaults to 512 pixels.

    Returns:
        bytes: The encoded cropped image.

    Raises:
        AvatarUploadError: If the image cannot be read or written.
    """
    image: Image.Image | None = None
    oriented: Image.Image | None = None
    try:
        image = Image.open(io.BytesIO(data))
        oriented = ImageOps.exif_transpose(image)
        width, height = oriented.size
        side = max(1, min(area.size, width, height))
        x = max(0, min(area.x, width - side))
        y = max(0, min(area.y, height - side))
        result = oriented.crop((x, y, x + side, y + side))
        if result.size != (size, size):
            result = result.resize((size, size), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        if image_format == "JPEG":
            result.convert("RGB").save(buffer, format="JPEG", quality=90)
        else:
            result.save(buffer, format="PNG")
        return buffer.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AvatarUploadError(
            f"Cannot crop the uploaded avatar: {exc}", "account.upload_failed"
        ) from exc
    finally:
        if oriented is not None and oriented is not image:
            oriented.close()
        if image is not None:
            image.close()


class CropDialog:
    """Window asking the user to choose the part of the image to keep.

    Attributes:
        area (CropArea): The area currently selected, initially centred and
            covering 80% of the image.
    """

    def __init__(
        self,
        state: ApplicationState,
        upload: UploadedAvatar,
        staged_path: Path,
        on_accept: Callable[[UploadedAvatar], Any],
        on_cancel: Callable[[], Any],
    ):
        """Builds and opens the window.

        Args:
            state (ApplicationState): The state providing the text and the
                temporary file storage.
            upload (UploadedAvatar): The original image.
            staged_path (Path): The path of the original image on the disk.
            on_accept (Callable[[UploadedAvatar], Any]): Called with the
                cropped image when the user validates.
            on_cancel (Callable[[], Any]): Called when the user cancels.

        Raises:
            AvatarUploadError: If the original image cannot be read.
        """
        self.__state = state
        self.__staged_path: Path | None = staged_path
        self.__on_accept = on_accept
        self.__on_cancel = on_cancel
        self.__original = state.avatar_store.read(staged_path)
        image: Image.Image | None = None
        oriented: Image.Image | None = None
        try:
            image = Image.open(io.BytesIO(self.__original))
            self.__format = image.format or "PNG"
            oriented = ImageOps.exif_transpose(image)
            self.__width, self.__height = oriented.size
        except (UnidentifiedImageError, OSError) as exc:
            raise AvatarUploadError(
                f"Cannot read the uploaded avatar: {exc}", "account.upload_failed"
            ) from exc
        finally:
            if oriented is not None and oriented is not image:
                oriented.close()
            if image is not None:
                image.close()

        side = max(1, int(min(self.__width, self.__height) * 0.8))
        self.area = CropArea(
            (self.__width - side) // 2, (self.__height - side) // 2, side
        )
        self.__handle = max(8, round(min(self.__width, self.__height) / 25))
        self.__stroke = max(1, round(min(self.__width, self.__height) / 200))
        self.__drag: str | None = None
        self.__last = (0, 0)

        # The window belongs to the page layout, not to the avatar picker
        # panel: that panel is redrawn when the operation ends, which would
        # otherwise delete the dialog and the button being clicked.
        with ui.context.client.layout, ui.dialog() as self.__dialog, ui.card().classes(
            "w-[36rem] max-w-full"
        ):
            self.__dialog.props("persistent")
            ui.label(state.translate("crop.title")).classes("text-lg font-medium")
            ui.label(state.translate("crop.hint")).classes("text-xs text-gray-500")
            ui.label(state.translate("crop.original")).classes(
                "text-sm font-medium text-gray-700"
            )
            self.__source = ui.interactive_image(
                upload.data_url,
                events=["pointerdown", "pointermove", "pointerup"],
                on_mouse=self._on_mouse,
                sanitize=False,
            ).classes("w-full")
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button(
                    state.translate("crop.cancel"), on_click=self._cancel
                ).props("flat")
                ui.button(
                    state.translate("crop.validate"), on_click=self._validate
                ).props("color=primary")
        self.__source.set_content(self._svg())
        self.__dialog.open()

    def _svg(self) -> str:
        """Draws the square frame and its resize handle over the image.

        Returns:
            str: The SVG document displayed as overlay.
        """
        area = self.area
        handle = self.__handle
        stroke = self.__stroke
        return (
            f'<rect x="{area.x}" y="{area.y}" width="{area.size}" height="{area.size}" '
            f'fill="rgba(29, 78, 216, 0.15)" stroke="#1d4ed8" stroke-width="{stroke}" />'
            f'<rect x="{area.x + area.size - handle}" y="{area.y + area.size - handle}" '
            f'width="{handle}" height="{handle}" fill="#1d4ed8" stroke="#ffffff" '
            f'stroke-width="{stroke}" />'
        )

    def _cropped(self) -> UploadedAvatar:
        """Builds the cropped image from the current selection.

        Returns:
            UploadedAvatar: The cropped image, ready to be stored.
        """
        data = crop_image(self.__original, self.area, self.__format)
        content_type = "image/jpeg" if self.__format == "JPEG" else "image/png"
        return UploadedAvatar("avatar-cropped", content_type, data)

    def _on_mouse(self, event: MouseEventArguments) -> None:
        """Moves or resizes the frame following the pointer.

        Args:
            event (MouseEventArguments): The mouse event, whose coordinates are
                already expressed in pixels of the original image.
        """
        x, y = round(event.image_x), round(event.image_y)
        if event.type == "pointerdown":
            area = self.area
            handle = self.__handle
            near_handle = (
                area.x + area.size - handle <= x <= area.x + area.size + handle
                and area.y + area.size - handle <= y <= area.y + area.size + handle
            )
            self.__drag = "resize" if near_handle else "move"
            self.__last = (x, y)
            return

        if event.type == "pointerup":
            self.__drag = None
            return

        if event.type != "pointermove" or self.__drag is None:
            return
        if not event.buttons:
            self.__drag = None
            return

        dx, dy = x - self.__last[0], y - self.__last[1]
        self.__last = (x, y)
        area = self.area
        if self.__drag == "move":
            new_x = max(0, min(area.x + dx, self.__width - area.size))
            new_y = max(0, min(area.y + dy, self.__height - area.size))
            self.area = CropArea(new_x, new_y, area.size)
        else:
            maximum = max(1, min(self.__width - area.x, self.__height - area.y))
            side = max(1, min(area.size + (dx + dy) // 2, maximum))
            self.area = CropArea(area.x, area.y, side)
        self.__source.set_content(self._svg())

    def _validate(self) -> None:
        """Accepts the crop and sends the resulting image to the caller."""
        try:
            self.__on_accept(self._cropped())
        finally:
            self._close()

    def _cancel(self) -> None:
        """Gives up the operation."""
        try:
            self.__on_cancel()
        finally:
            self._close()

    def _close(self) -> None:
        """Closes the window and deletes the original file in all cases."""
        path, self.__staged_path = self.__staged_path, None
        try:
            self.__state.avatar_store.discard(path)
        finally:
            self.__dialog.close()
