"""Validation and storage of the avatars uploaded by users.

An uploaded image is kept in `images/avatars/users/<user UUID>/`. The
configuration only stores a short reference to it, of the form
`users/<user UUID>/avatar.jpg` or `users/<user UUID>/avatar.png`, so the rest
of the frontend keeps using the same avatar value as before.

The multiplayer protocol does not provide an identifier for an account: the
frontend generates a UUID for it and remembers it in `frontend-data.json` (see
`FrontendConfig.account_uuid`). Uploading a new image removes the previous
one, so a user never leaves several copies of an avatar on the disk.
"""

from __future__ import annotations

import base64
import io
import logging
import os
import re
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .constants import (
    AVATARS_DIR_NAME,
    CROP_STAGING_DIR_NAME,
    UPLOADED_AVATAR_FILE_NAMES,
    UPLOADED_AVATAR_FORMATS,
    UPLOADED_AVATAR_PREFIX,
    USERS_AVATARS_DIR_NAME,
    images_directory,
)
from .exceptions import AvatarUploadError

logger = logging.getLogger(__name__)

# Reference to an uploaded avatar: the UUID of the account and the file name.
REFERENCE_PATTERN: re.Pattern[str] = re.compile(
    r"^users/([0-9a-fA-F-]{36})/(avatar\.(?:jpg|png))$"
)

# Content types the browser may send for the accepted image formats.
IMAGE_CONTENT_TYPES: tuple[str, ...] = ("image/jpeg", "image/png")


@dataclass(frozen=True)
class UploadedAvatar:
    """An image selected by the user and waiting to be stored.

    Attributes:
        name (str): The name chosen by the user, for display only.
        content_type (str): The content type sent by the browser.
        data (bytes): The content of the image.
    """

    name: str
    content_type: str
    data: bytes

    @property
    def data_url(self) -> str:
        """A data URL displaying the image before it is stored.

        Returns:
            str: The image encoded as a data URL usable by an image element.
        """
        content_type = (
            self.content_type
            if self.content_type in IMAGE_CONTENT_TYPES
            else "image/png"
        )
        encoded = base64.b64encode(self.data).decode("ascii")
        return f"data:{content_type};base64,{encoded}"


def is_uploaded_avatar(reference: str | None) -> bool:
    """Tells whether an avatar value refers to an uploaded image.

    Args:
        reference (str | None): The avatar value stored in the configuration.

    Returns:
        bool: `True` when the value references an image of a user.
    """
    return bool(reference and reference.startswith(UPLOADED_AVATAR_PREFIX))


def parse_reference(reference: str | None) -> tuple[str, str] | None:
    """Splits the reference of an uploaded avatar.

    Args:
        reference (str | None): The avatar value stored in the configuration.

    Returns:
        tuple[str, str] | None: The UUID of the user and the file name, or
        `None` when the reference is not a valid uploaded avatar.
    """
    if not reference:
        return None
    match = REFERENCE_PATTERN.fullmatch(reference)
    if match is None:
        return None
    identifier, name = match.groups()
    try:
        canonical = str(uuid.UUID(identifier))
    except ValueError:
        return None
    return canonical, name


def make_reference(user_uuid: str, name: str) -> str:
    """Builds the configuration reference of an uploaded avatar.

    Args:
        user_uuid (str): The UUID of the user owning the image.
        name (str): The name of the image file.

    Returns:
        str: The reference stored in the configuration.
    """
    return f"{UPLOADED_AVATAR_PREFIX}{user_uuid}/{name}"


def relative_path(reference: str | None) -> str | None:
    """Returns the path of an uploaded avatar relative to `images/avatars/`.

    Args:
        reference (str | None): The avatar value stored in the configuration.

    Returns:
        str | None: The relative path, or `None` for an invalid reference.
    """
    parsed = parse_reference(reference)
    if parsed is None:
        return None
    identifier, name = parsed
    return f"{UPLOADED_AVATAR_PREFIX}{identifier}/{name}"


def normalize_image(data: bytes, image_format: str) -> bytes:
    """Applies the EXIF orientation so the browser and Pillow see the same image.

    A JPEG coming from a phone often carries a rotation in its metadata: the
    browser displays the rotated image, while Pillow reads the raw pixels.
    Rotating the once-uploaded file removes that discrepancy, which would
    otherwise make the crop frame point at the wrong part of the image.

    Args:
        data (bytes): The content of the image.
        image_format (str): Its format, `JPEG` or `PNG`.

    Returns:
        bytes: The content of the image with its orientation applied.
    """
    image: Image.Image | None = None
    try:
        image = Image.open(io.BytesIO(data))
        if image.getexif().get(274, 1) == 1:
            return data
        oriented = ImageOps.exif_transpose(image)
        buffer = io.BytesIO()
        if image_format == "JPEG":
            oriented.convert("RGB").save(buffer, format="JPEG", quality=95)
        else:
            oriented.save(buffer, format="PNG")
        return buffer.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AvatarUploadError(
            f"Cannot read the orientation of the image: {exc}", "account.upload_failed"
        ) from exc
    finally:
        if image is not None:
            image.close()


def validate_avatar(upload: UploadedAvatar, max_size: int) -> str:
    """Checks an uploaded image and returns the name to give it.

    The image must be a valid JPEG or PNG file and no larger than the limit
    fixed by the administrator. It may be rectangular: the crop window will
    produce the square avatar from it.

    Args:
        upload (UploadedAvatar): The image to check.
        max_size (int): The maximum size allowed, in bytes.

    Returns:
        str: The name of the image file, based on its actual format.

    Raises:
        AvatarUploadError: If the image cannot be accepted.
    """
    if not upload.data:
        raise AvatarUploadError("The uploaded avatar is empty.", "account.upload_empty")
    if len(upload.data) > max_size:
        raise AvatarUploadError(
            f"The uploaded avatar is larger than the {max_size} byte limit.",
            "account.upload_too_large",
        )

    image: Image.Image | None = None
    try:
        image = Image.open(io.BytesIO(upload.data))
        image_format = image.format
        if image_format not in UPLOADED_AVATAR_FORMATS:
            raise AvatarUploadError(
                f"Unsupported avatar format: {image_format!r}.",
                "account.upload_format",
            )
        image.verify()
    except UnidentifiedImageError as exc:
        raise AvatarUploadError(
            "The uploaded avatar is not a readable image.", "account.upload_format"
        ) from exc
    except AvatarUploadError:
        raise
    except Exception as exc:
        raise AvatarUploadError(
            f"The uploaded avatar cannot be read: {exc}", "account.upload_failed"
        ) from exc
    finally:
        if image is not None:
            image.close()

    # The format was checked above, so the name is always defined.
    return UPLOADED_AVATAR_FILE_NAMES[image_format]  # type: ignore[index]


class UserAvatarStore:
    """Reads and writes the images uploaded for the users.

    Attributes:
        users_dir (Path): The `images/avatars/users/` directory.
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
        self.users_dir: Path = images / AVATARS_DIR_NAME / USERS_AVATARS_DIR_NAME

    def user_directory(self, user_uuid: str) -> Path:
        """Returns the directory reserved to a user.

        Args:
            user_uuid (str): The UUID of the user.

        Returns:
            Path: The directory holding the avatar of the user.

        Raises:
            ValueError: If the UUID is malformed.
        """
        return self.users_dir / str(uuid.UUID(user_uuid))

    @property
    def staging_dir(self) -> Path:
        """The directory holding the original images being cropped."""
        return self.users_dir / CROP_STAGING_DIR_NAME

    def stage(self, upload: UploadedAvatar) -> Path:
        """Writes an original image to disk while it is being cropped.

        The file is temporary: `discard` removes it once the crop window is
        closed, whether the user validated or cancelled it.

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
            logger.exception("Cannot stage an uploaded avatar.")
            if temporary_path is not None and os.path.exists(temporary_path):
                try:
                    os.remove(temporary_path)
                except OSError:
                    logger.warning("Cannot remove '%s'.", temporary_path)
            raise AvatarUploadError(
                f"Cannot stage the uploaded avatar: {exc}", "account.upload_failed"
            ) from exc
        return Path(temporary_path)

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
        self._remove_empty_directory(self.staging_dir)

    def read(self, path: Path) -> bytes:
        """Reads a staged original image.

        Args:
            path (Path): The path returned by `stage`.

        Returns:
            bytes: The content of the image.
        """
        return path.read_bytes()

    def store(
        self,
        upload: UploadedAvatar,
        user_uuid: str,
        previous: str | None,
        max_size: int,
    ) -> str:
        """Stores an image and removes the avatar it replaces.

        Args:
            upload (UploadedAvatar): The image to store.
            user_uuid (str): The UUID of the user owning the image.
            previous (str | None): The reference of the avatar replaced, if
                any.
            max_size (int): The maximum size allowed, in bytes.

        Returns:
            str: The reference of the stored image, to put in the
            configuration.

        Raises:
            AvatarUploadError: If the image is invalid or cannot be written.
        """
        name = validate_avatar(upload, max_size)
        directory = self.user_directory(user_uuid)
        self.delete(previous)
        directory.mkdir(parents=True, exist_ok=True)
        self._clear(directory)

        temporary_path: str | None = None
        try:
            handle, temporary_path = tempfile.mkstemp(
                dir=str(directory), prefix=".avatar-", suffix=Path(name).suffix
            )
            with os.fdopen(handle, "wb") as stream:
                stream.write(upload.data)
            os.replace(temporary_path, directory / name)
        except OSError as exc:
            logger.exception("Cannot store the avatar of the user %s.", user_uuid)
            raise AvatarUploadError(
                f"Cannot store the uploaded avatar: {exc}", "account.upload_failed"
            ) from exc
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                try:
                    os.remove(temporary_path)
                except OSError:
                    logger.warning("Cannot remove '%s'.", temporary_path)
        return make_reference(str(uuid.UUID(user_uuid)), name)

    def delete(self, reference: str | None) -> None:
        """Removes the file of an uploaded avatar, when it exists.

        Args:
            reference (str | None): The reference of the avatar to remove.
        """
        parsed = parse_reference(reference)
        if parsed is None:
            return
        identifier, name = parsed
        path = self.users_dir / identifier / name
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Cannot remove the avatar file '%s'.", path)
        self._remove_empty_directory(path.parent)

    def delete_user(self, user_uuid: str) -> None:
        """Removes every image stored for a user.

        Args:
            user_uuid (str): The UUID of the user whose avatar is removed.
        """
        try:
            directory = self.user_directory(user_uuid)
        except ValueError:
            return
        self._clear(directory)
        self._remove_empty_directory(directory)

    def path(self, reference: str | None) -> Path | None:
        """Returns the path of an uploaded avatar, when the file exists.

        Args:
            reference (str | None): The reference of the avatar.

        Returns:
            Path | None: The path of the image, or `None` when the reference
            is invalid or the file is missing.
        """
        relative = relative_path(reference)
        if relative is None:
            return None
        path = self.users_dir.parent / relative
        return path if path.is_file() else None

    @staticmethod
    def _clear(directory: Path) -> None:
        """Removes the files directly held by a directory.

        Args:
            directory (Path): The directory to empty.
        """
        if not directory.is_dir():
            return
        for path in directory.iterdir():
            if path.is_file():
                try:
                    path.unlink()
                except OSError:
                    logger.warning("Cannot remove the avatar file '%s'.", path)

    @staticmethod
    def _remove_empty_directory(directory: Path) -> None:
        """Removes a directory when it has no content left.

        Args:
            directory (Path): The directory to remove.
        """
        try:
            directory.rmdir()
        except OSError:
            pass
