"""Window cropping an image uploaded as an avatar.

The window shows the original image with a square frame the user may drag and
resize. The frame is drawn by a small browser component which handles the
pointer events locally: moving it never waits for a server round trip. The
selected area is reported only when the pointer is released, and the cropped
avatar is built only once, when the user validates. The original image is
written to a temporary file when the upload arrives and that file is removed
when the window closes, whether the crop was validated or cancelled.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from nicegui import ui
from nicegui.events import MouseEventArguments
from PIL import Image, ImageOps, UnidentifiedImageError

from ..avatar_upload import UploadedAvatar
from ..constants import AVATAR_OUTPUT_SIZE
from ..exceptions import AvatarUploadError
from ..state import ApplicationState

logger = logging.getLogger(__name__)

# Fraction of the smallest side of the image covered by the initial selection.
# It leaves room around the frame, including for its corner handles.
INITIAL_AREA_RATIO = 0.6


class StagedImageStore(Protocol):
    """Storage holding the original image while it is being cropped."""

    def read(self, path: Path) -> bytes:
        """Reads the original image."""
        ...

    def discard(self, path: Path | None) -> None:
        """Removes the original image once the crop is over."""
        ...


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


def initial_area(width: int, height: int) -> CropArea:
    """Builds the first selection: a centred square well inside the image.

    Args:
        width (int): The width of the image, in pixels.
        height (int): The height of the image, in pixels.

    Returns:
        CropArea: The square initially shown in the crop window.
    """
    side = max(1, int(min(width, height) * INITIAL_AREA_RATIO))
    return CropArea((width - side) // 2, (height - side) // 2, side)


def crop_image(
    data: bytes,
    area: CropArea,
    image_format: str,
    size: int = AVATAR_OUTPUT_SIZE,
    output_format: str | None = None,
) -> bytes:
    """Crops and resizes an image into a square picture.

    Args:
        data (bytes): The content of the original image.
        area (CropArea): The square area to keep.
        image_format (str): The format of the original image, `JPEG` or `PNG`.
        size (int): The side of the resulting image. Defaults to 512 pixels.
        output_format (str | None): The format of the result, `JPEG` or
            `PNG`. Defaults to the format of the original image.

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
        if (output_format or image_format) == "JPEG":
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


class CropFrame(ui.element, component="crop.js"):
    """Original image overlaid with a locally dragged, square selection frame.

    The browser component renders every intermediate position itself and emits
    a `crop` event with the final `x`, `y` and `size` when the pointer is
    released. Coordinates are expressed in pixels of the original image.
    """

    def __init__(
        self,
        source: str,
        natural: tuple[int, int],
        area: CropArea,
        on_crop: Callable[[Any], Any],
    ):
        """Builds the frame over an image.

        Args:
            source (str): The URL of the original image.
            natural (tuple[int, int]): Its dimensions, in pixels.
            area (CropArea): The initially selected square.
            on_crop (Callable[[Any], Any]): The handler called with the final
                values of the selected area.
        """
        super().__init__()
        self._props["src"] = source
        self._props["natural"] = list(natural)
        self._props["area"] = [area.x, area.y, area.size]
        self.on("crop", on_crop)


class CropDialog:
    """Window asking the user to choose the part of the image to keep.

    Attributes:
        area (CropArea): The area currently selected, initially centred and
            small enough to stay entirely inside the image.
    """

    def __init__(
        self,
        state: ApplicationState,
        upload: UploadedAvatar,
        staged_path: Path,
        on_accept: Callable[[UploadedAvatar], Any],
        on_cancel: Callable[[], Any],
        store: StagedImageStore | None = None,
        output_format: str | None = None,
        output_size: int | None = None,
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
            store (StagedImageStore | None): The store holding the original.
                Defaults to the avatar store of the state.
            output_format (str | None): The format of the result, `JPEG` or
                `PNG`. Defaults to the format of the original image.
            output_size (int | None): The side of the result, in pixels.
                Defaults to 512 pixels.

        Raises:
            AvatarUploadError: If the original image cannot be read.
        """
        self.__state = state
        self.__store = store if store is not None else state.avatar_store
        self.__staged_path: Path | None = staged_path
        self.__on_accept = on_accept
        self.__on_cancel = on_cancel
        self.__original = self.__store.read(staged_path)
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

        self.__output_format = output_format or self.__format
        self.__output_size = output_size or AVATAR_OUTPUT_SIZE
        self.area = initial_area(self.__width, self.__height)
        self.__handle = max(8, round(min(self.__width, self.__height) / 25))
        self.__drag: str | None = None
        self.__last = (0, 0)

        # The window belongs to the page layout, not to the avatar picker
        # panel: that panel is redrawn when the operation ends, which would
        # otherwise delete the dialog and the button being clicked.
        with ui.context.client.layout, ui.dialog() as self.__dialog, ui.card().classes(
            "w-[36rem] max-w-full"
        ):
            self.__dialog.on_value_change(lambda event: self._cancel() if not event.value else None)
            ui.label(state.translate("crop.title")).classes("text-lg font-medium")
            ui.label(state.translate("crop.hint")).classes("text-xs text-gray-500")
            ui.label(state.translate("crop.original")).classes(
                "text-sm font-medium text-gray-700"
            )
            CropFrame(
                upload.data_url,
                (self.__width, self.__height),
                self.area,
                self._on_crop,
            ).classes("w-full")
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button(
                    state.translate("crop.cancel"), on_click=self._cancel
                ).props("flat")
                ui.button(
                    state.translate("crop.validate"), on_click=self._validate
                ).props("color=primary")
        self.__dialog.open()

    def _cropped(self) -> UploadedAvatar:
        """Builds the cropped image from the current selection.

        Returns:
            UploadedAvatar: The cropped image, ready to be stored.
        """
        if (
            self.__output_format == self.__format
            and self.__output_size == AVATAR_OUTPUT_SIZE
        ):
            data = crop_image(self.__original, self.area, self.__format)
        else:
            data = crop_image(
                self.__original,
                self.area,
                self.__format,
                self.__output_size,
                self.__output_format,
            )
        content_type = "image/jpeg" if self.__output_format == "JPEG" else "image/png"
        return UploadedAvatar("cropped", content_type, data)

    def _set_area(self, area: CropArea) -> None:
        """Keeps a selected area inside the boundaries of the image.

        Args:
            area (CropArea): The area reported by the frame.
        """
        side = max(1, min(area.size, self.__width, self.__height))
        x = max(0, min(area.x, self.__width - side))
        y = max(0, min(area.y, self.__height - side))
        self.area = CropArea(x, y, side)

    def _on_crop(self, event: Any) -> None:
        """Stores the area reported by the browser component.

        Args:
            event (Any): The `crop` event holding `x`, `y` and `size`.
        """
        area = CropArea.from_args(dict(event.args))
        if area is not None:
            self._set_area(area)

    def _resize_area(self, corner: str, dx: int, dy: int) -> CropArea:
        """Resizes the square from one of its corners, keeping the opposite one.

        Args:
            corner (str): The dragged corner, among `nw`, `ne`, `sw` and `se`.
            dx (int): Horizontal movement since the last event, in pixels.
            dy (int): Vertical movement since the last event, in pixels.

        Returns:
            CropArea: The new square, still inside the image.
        """
        area = self.area
        x, y, size = area.x, area.y, area.size
        limits = {
            "nw": (min(x + size, y + size), x + size, y + size, -(dx + dy) // 2),
            "ne": (min(self.__width - x, y + size), x, y + size, (dx - dy) // 2),
            "sw": (min(x + size, self.__height - y), x + size, y, (-dx + dy) // 2),
            "se": (min(self.__width - x, self.__height - y), x, y, (dx + dy) // 2),
        }
        maximum, fixed_x, fixed_y, change = limits[corner]
        side = max(1, min(size + change, max(1, maximum)))
        new_x = round(fixed_x - (fixed_x - x) * side / size)
        new_y = round(fixed_y - (fixed_y - y) * side / size)
        return CropArea(new_x, new_y, side)

    def _on_mouse(self, event: MouseEventArguments) -> None:
        """Moves or resizes the frame following the pointer.

        This handler keeps the frame usable when it is driven programmatically.
        Browser pointers are handled by the component itself, which redraws the
        frame locally and reports the result through `_on_crop`.

        Args:
            event (MouseEventArguments): The mouse event, whose coordinates are
                already expressed in pixels of the original image.
        """
        x, y = round(event.image_x), round(event.image_y)
        if event.type == "pointerdown":
            area = self.area
            handle = self.__handle
            corners = {
                "nw": (area.x, area.y),
                "ne": (area.x + area.size, area.y),
                "sw": (area.x, area.y + area.size),
                "se": (area.x + area.size, area.y + area.size),
            }
            self.__drag = next(
                (
                    corner
                    for corner, (cx, cy) in corners.items()
                    if abs(cx - x) <= handle and abs(cy - y) <= handle
                ),
                "move",
            )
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
        if self.__drag == "move":
            area = self.area
            self._set_area(CropArea(area.x + dx, area.y + dy, area.size))
        else:
            self._set_area(self._resize_area(self.__drag, dx, dy))

    def _validate(self) -> None:
        """Accepts the crop and sends the resulting image to the caller."""
        if self.__staged_path is None:
            return
        try:
            self.__on_accept(self._cropped())
        finally:
            self._close()

    def _cancel(self) -> None:
        """Gives up the operation."""
        if self.__staged_path is None:
            return
        try:
            self.__on_cancel()
        finally:
            self._close()

    def _close(self) -> None:
        """Closes the window and deletes the original file in all cases."""
        path, self.__staged_path = self.__staged_path, None
        try:
            self.__store.discard(path)
        finally:
            self.__dialog.close()
