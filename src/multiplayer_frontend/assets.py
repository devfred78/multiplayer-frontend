"""Access to the images used by the user interface.

The images are stored outside of the package, in the `images/` directory of
the project: the player avatars in the `avatars/` subdirectory and the group
illustrations in the `illustrations/` subdirectory.

This module lists the available images and resolves which illustration must
be displayed for a group or for a game. A game with no illustration of its own
inherits the illustration of its group, as required by the specifications.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .avatar_presets import preset_url
from .avatar_upload import (
    UploadedAvatar,
    is_uploaded_avatar,
    relative_path,
    validate_avatar,
)
from .constants import (
    AVATARS_DIR_NAME,
    DEFAULT_AVATAR_FILE_NAME,
    DEFAULT_ILLUSTRATION_FILE_NAME,
    ILLUSTRATIONS_DIR_NAME,
    IMAGES_URL_PREFIX,
    SITE_ICONS_DIR_NAME,
    images_directory,
)
from .exceptions import AvatarUploadError
from .illustration_presets import illustration_preset
from .site_icon import is_valid_reference

logger = logging.getLogger(__name__)

# Extensions of the image files recognized by the frontend.
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".svg", ".webp")


class AssetLibrary:
    """Lists the avatars and illustrations available on the file system.

    Attributes:
        root (Path): The directory holding the `avatars/` and
            `illustrations/` subdirectories.
    """

    def __init__(self, root: Path | None = None):
        """Initializes the library.

        Args:
            root (Path | None): The images directory. When `None`, the
                directory returned by
                `multiplayer_frontend.constants.images_directory` is used.
                Defaults to `None`.
        """
        self.root: Path = root if root is not None else images_directory()

    def _names(self, subdirectory: str) -> tuple[str, ...]:
        """Lists the image file names of a subdirectory.

        Args:
            subdirectory (str): The name of the subdirectory to list.

        Returns:
            tuple[str, ...]: The sorted file names of the images found. An
            empty tuple is returned when the subdirectory does not exist.
        """
        directory = self.root / subdirectory
        if not directory.is_dir():
            logger.warning("The image directory '%s' does not exist.", directory)
            return ()
        return tuple(
            sorted(
                path.name
                for path in directory.iterdir()
                if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
            )
        )

    @property
    def default_avatar_file(self) -> str | None:
        """The default avatar SVG file name if present on disk, or `None`."""
        if (self.root / AVATARS_DIR_NAME / DEFAULT_AVATAR_FILE_NAME).is_file():
            return DEFAULT_AVATAR_FILE_NAME
        return None

    @property
    def default_avatar_url(self) -> str | None:
        """The URL of the default neutral avatar SVG image, or `None`."""
        if self.default_avatar_file:
            return f"{IMAGES_URL_PREFIX}/{AVATARS_DIR_NAME}/{DEFAULT_AVATAR_FILE_NAME}"
        return None

    @property
    def avatars(self) -> tuple[str, ...]:
        """List standalone avatar files."""
        return self._names(AVATARS_DIR_NAME)

    @property
    def illustrations(self) -> tuple[str, ...]:
        """The file names of the available group illustrations.

        Returns:
            tuple[str, ...]: The sorted illustration file names.
        """
        return self._names(ILLUSTRATIONS_DIR_NAME)

    @property
    def default_avatar(self) -> str | None:
        """Return the neutral SVG or the first available standalone image."""
        if self.default_avatar_file:
            return DEFAULT_AVATAR_FILE_NAME
        avatars = self._names(AVATARS_DIR_NAME)
        return avatars[0] if avatars else None

    @property
    def default_illustration_file(self) -> str | None:
        """The default illustration file name if present on disk.

        Returns:
            str | None: `game_group_default.png` when present in the
            illustrations directory, or `None`.
        """
        if DEFAULT_ILLUSTRATION_FILE_NAME in self.illustrations:
            return DEFAULT_ILLUSTRATION_FILE_NAME
        return None

    @property
    def default_illustration(self) -> str | None:
        """The illustration used when no illustration was chosen.

        Returns:
            str | None: The default illustration file name (`game_group_default.png`
            if available, or the first available illustration file name), or `None`
            when no illustration is available.
        """
        if DEFAULT_ILLUSTRATION_FILE_NAME in self.illustrations:
            return DEFAULT_ILLUSTRATION_FILE_NAME
        illustrations = self.illustrations
        return illustrations[0] if illustrations else None

    @property
    def default_illustration_url(self) -> str | None:
        """The URL of the default illustration.

        Returns:
            str | None: The URL to the default illustration, or `None` when
            no illustration is available.
        """
        default = self.default_illustration
        if default is None:
            return None
        return f"{IMAGES_URL_PREFIX}/{ILLUSTRATIONS_DIR_NAME}/{default}"

    # ------------------------------------------------------------------ #
    # URL resolution
    # ------------------------------------------------------------------ #
    def uploaded_avatar_url(self, reference: str | None) -> str | None:
        """Returns the URL of an avatar uploaded by a user.

        Args:
            reference (str | None): The reference of the uploaded image.

        Returns:
            str | None: The versioned URL of the image, or `None` when the
            reference is invalid or the file no longer exists. The version
            changes when the file is replaced, so a newly uploaded picture
            is not confused with the cached previous one.
        """
        relative = relative_path(reference)
        if relative is None:
            return None
        path = self.root / AVATARS_DIR_NAME / relative
        if not path.is_file():
            return None
        # Uploading a new picture keeps the same reference, hence the same
        # URL. Static files are cached by the browser for an hour, so add a
        # version derived from the file: a replacement gets a fresh URL and
        # is displayed immediately.
        try:
            details = path.stat()
            version = f"{details.st_mtime_ns}-{details.st_size}"
        except OSError:
            version = "0"
        return f"{IMAGES_URL_PREFIX}/{AVATARS_DIR_NAME}/{relative}?v={version}"

    def site_icon_file(self, reference: str | None) -> Path | None:
        """Returns the path of a site icon, when the file exists.

        Args:
            reference (str | None): The reference stored in the preferences.

        Returns:
            Path | None: The path of the icon, or `None` when the reference
            is invalid or the file is missing.
        """
        if not reference or not is_valid_reference(reference):
            return None
        path = self.root / SITE_ICONS_DIR_NAME / reference
        return path if path.is_file() else None

    def site_icon_url(self, reference: str | None) -> str | None:
        """Returns the URL of a site icon, with a cache-busting version.

        Args:
            reference (str | None): The reference stored in the preferences.

        Returns:
            str | None: The versioned URL of the icon, or `None` when the
            reference is invalid or the file is missing.
        """
        path = self.site_icon_file(reference)
        if path is None:
            return None
        try:
            details = path.stat()
            version = f"{details.st_mtime_ns}-{details.st_size}"
        except OSError:
            version = "0"
        return (
            f"{IMAGES_URL_PREFIX}/{SITE_ICONS_DIR_NAME}/{reference}?v={version}"
        )

    def avatar_url(self, name: str | None) -> str | None:
        """Resolve a vector preset, personal upload or standalone image."""
        if preset := preset_url(name):
            return preset
        if is_uploaded_avatar(name):
            return self.uploaded_avatar_url(name) or self.default_avatar_url
        return self._url(AVATARS_DIR_NAME, name, self.avatars, self.default_avatar)

    @contextmanager
    def prepare_illustration(
        self, choice: str | UploadedAvatar | None, max_size: int
    ) -> Iterator[str | None]:
        """Publish a crop under a fresh name and roll it back on failed creation."""
        if not isinstance(choice, UploadedAvatar):
            yield choice
            return
        suffix = Path(validate_avatar(choice, max_size)).suffix
        reference = f"uploads/{uuid4().hex}{suffix}"
        path = self.root / ILLUSTRATIONS_DIR_NAME / reference
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = path.open("xb")
        except OSError as exc:
            raise AvatarUploadError("Cannot store the illustration.") from exc
        try:
            try:
                with stream:
                    stream.write(choice.data)
            except OSError as exc:
                raise AvatarUploadError("Cannot write the illustration.") from exc
            yield reference
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def illustration_url(self, name: str | None, *, game: bool = False) -> str | None:
        """Returns the URL of an illustration.

        Args:
            name (str | None): The file name of the illustration, or `None`
                to use the default illustration.

        Returns:
            str | None: The URL to use in the interface, or `None` when the
            illustration does not exist and no default one is available.
        """
        if preset := illustration_preset(name):
            return preset
        if (
            name
            and re.fullmatch(r"uploads/[0-9a-f]{32}\.(?:jpg|png)", name)
            and (self.root / ILLUSTRATIONS_DIR_NAME / name).is_file()
        ):
            return f"{IMAGES_URL_PREFIX}/{ILLUSTRATIONS_DIR_NAME}/{name}"
        names = self.illustrations
        if game and name not in names and "game_default.svg" in names:
            return f"{IMAGES_URL_PREFIX}/{ILLUSTRATIONS_DIR_NAME}/game_default.svg"
        return self._url(
            ILLUSTRATIONS_DIR_NAME,
            name,
            names,
            self.default_illustration,
        )

    @staticmethod
    def _url(
        subdirectory: str,
        name: str | None,
        available: tuple[str, ...],
        default: str | None,
    ) -> str | None:
        """Builds the URL of an image, falling back to a default one.

        Args:
            subdirectory (str): The name of the subdirectory holding the
                image.
            name (str | None): The requested file name.
            available (tuple[str, ...]): The file names actually available.
            default (str | None): The file name to use as a fallback.

        Returns:
            str | None: The URL of the image, or `None` when neither the
            requested image nor the fallback exists.
        """
        selected = name if name in available else default
        if selected is None:
            return None
        return f"{IMAGES_URL_PREFIX}/{subdirectory}/{selected}"
