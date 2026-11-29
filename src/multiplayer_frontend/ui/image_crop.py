"""Window cropping an image uploaded as an avatar.

The window shows the original image on the left, with a square frame the user
may drag and resize, and the resulting zoom on the right. The original image
is written to a temporary file when the upload arrives and that file is
removed when the window closes, whether the crop was validated or cancelled.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nicegui import ui
from PIL import Image, UnidentifiedImageError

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
        """Builds an area from the values emitted by the crop frame.

        Args:
            args (dict[str, Any]): The values sent by the JavaScript component.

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
    try:
        image = Image.open(io.BytesIO(data))
        width, height = image.size
        side = max(1, min(area.size, width, height))
        x = max(0, min(area.x, width - side))
        y = max(0, min(area.y, height - side))
        result = image.crop((x, y, x + side, y + side))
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
        if image is not None:
            image.close()


class CropFrame(ui.element, component="crop.js"):
    """Original image overlaid with a movable and resizable square frame.

    The component emits a `crop` event with the `x`, `y` and `size` of the
    selected area whenever the user moves or resizes the frame.
    """

    def __init__(
        self,
        source: str,
        natural: tuple[int, int],
        on_crop: Callable[[Any], Any],
    ):
        """Builds the frame over an image.

        Args:
            source (str): The URL of the original image.
            natural (tuple[int, int]): Its dimensions, in pixels.
            on_crop (Callable[[Any], Any]): The handler called with the values
                of the selected area.
        """
        super().__init__()
        self._props["src"] = source
        self._props["natural"] = list(natural)
        self.on("crop", on_crop)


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
        try:
            image = Image.open(io.BytesIO(self.__original))
            self.__format = image.format or "PNG"
            width, height = image.size
        except (UnidentifiedImageError, OSError) as exc:
            raise AvatarUploadError(
                f"Cannot read the uploaded avatar: {exc}", "account.upload_failed"
            ) from exc
        finally:
            if image is not None:
                image.close()

        side = max(1, int(min(width, height) * 0.8))
        self.area = CropArea((width - side) // 2, (height - side) // 2, side)

        with ui.dialog() as self.__dialog, ui.card().classes("w-[54rem] max-w-full"):
            self.__dialog.props("persistent")
            ui.label(state.translate("crop.title")).classes("text-lg font-medium")
            ui.label(state.translate("crop.hint")).classes("text-xs text-gray-500")
            with ui.row().classes("w-full gap-4 no-wrap items-start"):
                with ui.column().classes("grow gap-1"):
                    ui.label(state.translate("crop.original")).classes(
                        "text-sm font-medium text-gray-700"
                    )
                    with ui.element("div").classes("w-full border border-gray-300").style(
                        "aspect-ratio: 1 / 1;"
                    ):
                        CropFrame(
                            upload.data_url,
                            (width, height),
                            self._on_crop,
                        ).classes("w-full h-full")
                with ui.column().classes("grow gap-1"):
                    ui.label(state.translate("crop.result")).classes(
                        "text-sm font-medium text-gray-700"
                    )
                    self.__result = ui.image("").classes(
                        "w-full aspect-square object-cover border border-gray-300"
                    )
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button(
                    state.translate("crop.cancel"), on_click=self._cancel
                ).props("flat")
                ui.button(
                    state.translate("crop.validate"), on_click=self._validate
                ).props("color=primary")
        self._refresh_preview()
        self.__dialog.open()

    def _cropped(self) -> UploadedAvatar:
        """Builds the cropped image from the current selection.

        Returns:
            UploadedAvatar: The cropped image, ready to be stored.
        """
        data = crop_image(self.__original, self.area, self.__format)
        content_type = "image/jpeg" if self.__format == "JPEG" else "image/png"
        return UploadedAvatar("avatar-cropped", content_type, data)

    def _refresh_preview(self) -> None:
        """Draws the zoom of the selected area on the right."""
        self.__result.set_source(self._cropped().data_url)

    def _on_crop(self, event: Any) -> None:
        """Follows the movements of the square frame.

        Args:
            event (Any): The event emitted by the JavaScript component.
        """
        area = CropArea.from_args(dict(event.args))
        if area is None:
            return
        self.area = area
        self._refresh_preview()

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
