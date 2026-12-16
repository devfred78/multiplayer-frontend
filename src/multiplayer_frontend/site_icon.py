"""Validation and storage of the icon shown in the browser navigation bar.

Ten preset icons are shipped in `images/site-icons/presets/`. An administrator
may also upload a personal ICO, BMP, JPEG or PNG image: it is cropped to a
square by the same window as the avatars and stored as
`images/site-icons/site-icon-<profile id>.png`, one per server profile. The
profile only holds a short reference, either `presets/<name>.svg` or the name
of its personal icon. The `site-icon.png` written by former versions, shared
by all the profiles, remains valid.
"""

from __future__ import annotations

import io
import logging
import os
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .avatar_upload import UploadedAvatar
from .constants import (
    CROP_STAGING_DIR_NAME,
    SITE_ICON_PRESETS,
    SITE_ICONS_DIR_NAME,
    images_directory,
)
from .exceptions import AvatarUploadError

logger = logging.getLogger(__name__)

# References accepted in the preferences file. Only the two forms written by
# the frontend are allowed, so a hand-edited file cannot point outside the
# icons directory.
REFERENCE_PATTERN: re.Pattern[str] = re.compile(
    r"^(?:presets/[a-z0-9_-]+\.svg"
    r"|site-icon(?:-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})?"
    r"\.(?:ico|bmp|png|jpe?g))$"
)

# Name of the file holding an uploaded icon in former versions, whatever the
# original format: the crop always produces a PNG. It also stands for a pending
# upload in the icon picker.
UPLOADED_SITE_ICON_NAME = "site-icon.png"


def personal_reference(profile_id: str) -> str:
    """Builds the reference of the personal icon of a profile.

    Args:
        profile_id (str): The identifier of the profile.

    Returns:
        str: The reference, which is also the name of the file.
    """
    return f"site-icon-{profile_id}.png"

# Formats the browser may offer and Pillow may read for a personal icon.
SITE_ICON_FORMATS = ("ICO", "BMP", "JPEG", "PNG")


def preset_reference(name: str) -> str:
    """Builds the configuration reference of a preset icon.

    Args:
        name (str): The name of the preset.

    Returns:
        str: The reference stored in the preferences file.
    """
    return f"presets/{name}.svg"


def is_valid_reference(reference: str | None) -> bool:
    """Tells whether a configuration value refers to a known icon.

    Args:
        reference (str | None): The value stored in the preferences file.

    Returns:
        bool: `True` when the value is a preset or an uploaded icon.
    """
    if not reference or REFERENCE_PATTERN.fullmatch(reference) is None:
        return False
    if reference.startswith("site-icon"):
        return True
    name = reference.removeprefix("presets/").removesuffix(".svg")
    return name in SITE_ICON_PRESETS


def validate_site_icon(upload: UploadedAvatar, max_size: int) -> None:
    """Checks an image offered as a personal site icon.

    The image must be a valid ICO, BMP, JPEG or PNG file and no larger than
    the configured limit. It may be rectangular: the crop window will turn it
    into a square icon.

    Args:
        upload (UploadedAvatar): The image to check.
        max_size (int): The maximum size allowed, in bytes.

    Raises:
        AvatarUploadError: If the image cannot be accepted.
    """
    if not upload.data:
        raise AvatarUploadError("The uploaded icon is empty.", "account.upload_empty")
    if len(upload.data) > max_size:
        raise AvatarUploadError(
            f"The uploaded icon is larger than the {max_size} byte limit.",
            "account.upload_too_large",
        )

    image: Image.Image | None = None
    try:
        image = Image.open(io.BytesIO(upload.data))
        if image.format not in SITE_ICON_FORMATS:
            raise AvatarUploadError(
                f"Unsupported icon format: {image.format!r}.",
                "settings.site_icon_format",
            )
        image.verify()
    except UnidentifiedImageError as exc:
        raise AvatarUploadError(
            "The uploaded icon is not a readable image.", "settings.site_icon_format"
        ) from exc
    except AvatarUploadError:
        raise
    except Exception as exc:
        raise AvatarUploadError(
            f"The uploaded icon cannot be read: {exc}", "account.upload_failed"
        ) from exc
    finally:
        if image is not None:
            image.close()


def normalize_site_icon(data: bytes) -> bytes:
    """Converts an accepted image to the PNG used by the crop window.

    Applying the EXIF orientation here makes the crop frame point at the same
    pixels as the preview. ICO and BMP images are converted too, so every
    format follows the same path afterwards.

    Args:
        data (bytes): The content of the accepted image.

    Returns:
        bytes: The content of the image, encoded as PNG.

    Raises:
        AvatarUploadError: If the image cannot be read or written.
    """
    image: Image.Image | None = None
    oriented: Image.Image | None = None
    try:
        image = Image.open(io.BytesIO(data))
        oriented = ImageOps.exif_transpose(image).convert("RGBA")
        buffer = io.BytesIO()
        oriented.save(buffer, format="PNG")
        return buffer.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AvatarUploadError(
            f"Cannot read the uploaded icon: {exc}", "account.upload_failed"
        ) from exc
    finally:
        if oriented is not None and oriented is not image:
            oriented.close()
        if image is not None:
            image.close()


class SiteIconStore:
    """Reads and writes the personal site icon.

    Attributes:
        directory (Path): The `images/site-icons/` directory.
    """

    def __init__(self, root: Path | None = None):
        """Initializes the store.

        Args:
            root (Path | None): The images directory. When `None`, the
                directory returned by
                `multiplayer_frontend.constants.images_directory` is used.
                Defaults to `None`.
        """
        images = root if root is not None else images_directory()
        self.directory: Path = images / SITE_ICONS_DIR_NAME

    @property
    def staging_dir(self) -> Path:
        """The directory holding the original image being cropped."""
        return self.directory / CROP_STAGING_DIR_NAME

    def stage(self, upload: UploadedAvatar) -> Path:
        """Writes an original image to disk while it is being cropped.

        Args:
            upload (UploadedAvatar): The image to keep temporarily.

        Returns:
            Path: The path of the temporary file.

        Raises:
            AvatarUploadError: If the file cannot be written.
        """
        directory = self.staging_dir
        directory.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            handle, temporary_path = tempfile.mkstemp(
                dir=str(directory), prefix="original-", suffix=".img"
            )
            with os.fdopen(handle, "wb") as stream:
                stream.write(upload.data)
        except OSError as exc:
            logger.exception("Cannot stage an uploaded site icon.")
            if temporary_path is not None and os.path.exists(temporary_path):
                try:
                    os.remove(temporary_path)
                except OSError:
                    logger.warning("Cannot remove '%s'.", temporary_path)
            raise AvatarUploadError(
                f"Cannot stage the uploaded site icon: {exc}", "account.upload_failed"
            ) from exc
        return Path(temporary_path)

    def read(self, path: Path) -> bytes:
        """Reads a staged original image.

        Args:
            path (Path): The path returned by `stage`.

        Returns:
            bytes: The content of the image.
        """
        return path.read_bytes()

    def discard(self, path: Path | None) -> None:
        """Removes an original image once the crop operation is over.

        Args:
            path (Path | None): The temporary file to remove, if any.
        """
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning("Cannot remove the original image '%s'.", path)
        try:
            self.staging_dir.rmdir()
        except OSError:
            pass

    def store(
        self,
        upload: UploadedAvatar,
        previous: str | None,
        max_size: int,
        profile_id: str,
        *,
        keep_previous: bool = False,
    ) -> str:
        """Stores a cropped image and removes the previous personal icon.

        Args:
            upload (UploadedAvatar): The cropped image to store.
            previous (str | None): The reference of the icon replaced, if any.
            max_size (int): The maximum size allowed, in bytes.
            profile_id (str): The identifier of the profile owning the icon.
            keep_previous (bool): Whether the previous icon, which another
                profile still uses, must stay on the disk. Defaults to
                `False`.

        Returns:
            str: The reference to put in the preferences file.

        Raises:
            AvatarUploadError: If the image is invalid or cannot be written.
        """
        validate_site_icon(upload, max_size)
        reference = personal_reference(profile_id)
        if not keep_previous and previous != reference:
            self.delete(previous)
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            handle, temporary_path = tempfile.mkstemp(
                dir=str(self.directory), prefix=".site-icon-", suffix=".png"
            )
            with os.fdopen(handle, "wb") as stream:
                stream.write(upload.data)
            os.replace(temporary_path, self.directory / reference)
        except OSError as exc:
            logger.exception("Cannot store the site icon.")
            raise AvatarUploadError(
                f"Cannot store the site icon: {exc}", "account.upload_failed"
            ) from exc
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                try:
                    os.remove(temporary_path)
                except OSError:
                    logger.warning("Cannot remove '%s'.", temporary_path)
        return reference

    def delete(self, reference: str | None) -> None:
        """Removes a personal site icon, when it exists.

        Preset icons are shipped with the frontend and are never deleted.

        Args:
            reference (str | None): The reference of the icon to remove.
        """
        if not reference or not reference.startswith("site-icon"):
            return
        if not is_valid_reference(reference):
            return
        try:
            (self.directory / reference).unlink(missing_ok=True)
        except OSError:
            logger.warning("Cannot remove the site icon.")

    def path(self, reference: str | None) -> Path | None:
        """Returns the path of an icon, when the file exists.

        Args:
            reference (str | None): The reference of the icon.

        Returns:
            Path | None: The path of the image, or `None` for an invalid
            reference or a missing file.
        """
        if not reference or not is_valid_reference(reference):
            return None
        path = self.directory / reference
        return path if path.is_file() else None
