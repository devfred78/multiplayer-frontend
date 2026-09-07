"""Access to the images used by the user interface.

The images are stored outside of the package, in the `images/` directory of
the project: the player avatars in the `avatars/` subdirectory and the group
illustrations in the `illustrations/` subdirectory.

This module lists the available images and resolves which illustration must
be displayed for a group or for a game. A game with no illustration of its own
inherits the illustration of its group, as required by the specifications.
"""

import logging
from pathlib import Path

from .constants import (
    AVATARS_DIR_NAME,
    ILLUSTRATIONS_DIR_NAME,
    IMAGES_URL_PREFIX,
    images_directory,
)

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

    # ------------------------------------------------------------------ #
    # Listing
    # ------------------------------------------------------------------ #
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
    def avatars(self) -> tuple[str, ...]:
        """The file names of the available player avatars.

        Returns:
            tuple[str, ...]: The sorted avatar file names.
        """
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
        """The avatar used when the user did not choose one.

        Returns:
            str | None: The first available avatar file name, or `None` when
            no avatar is available.
        """
        avatars = self.avatars
        return avatars[0] if avatars else None

    @property
    def default_illustration(self) -> str | None:
        """The illustration used when no illustration was chosen.

        Returns:
            str | None: The first available illustration file name, or `None`
            when no illustration is available.
        """
        illustrations = self.illustrations
        return illustrations[0] if illustrations else None

    # ------------------------------------------------------------------ #
    # URL resolution
    # ------------------------------------------------------------------ #
    def avatar_url(self, name: str | None) -> str | None:
        """Returns the URL of an avatar.

        Args:
            name (str | None): The file name of the avatar, or `None` to use
                the default avatar.

        Returns:
            str | None: The URL to use in the interface, or `None` when the
            avatar does not exist and no default one is available.
        """
        return self._url(AVATARS_DIR_NAME, name, self.avatars, self.default_avatar)

    def illustration_url(self, name: str | None) -> str | None:
        """Returns the URL of an illustration.

        Args:
            name (str | None): The file name of the illustration, or `None`
                to use the default illustration.

        Returns:
            str | None: The URL to use in the interface, or `None` when the
            illustration does not exist and no default one is available.
        """
        return self._url(
            ILLUSTRATIONS_DIR_NAME,
            name,
            self.illustrations,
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
