"""Access to the images used by the user interface.

The images are stored outside of the package, in the `images/` directory of
the project: the player avatars in the `avatars/` subdirectory and the group
illustrations in the `illustrations/` subdirectory.

The `avatars/` directory contains `manifest.json`, `backgrounds/`, `characters/`
and `masters/` subdirectories according to the avatar specifications.

This module lists the available images and resolves which illustration must
be displayed for a group or for a game. A game with no illustration of its own
inherits the illustration of its group, as required by the specifications.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .avatar_presets import preset_url
from .avatar_upload import is_uploaded_avatar, relative_path
from .constants import (
    AVATAR_VARIANT_SIZES,
    AVATARS_DIR_NAME,
    BACKGROUNDS_DIR_NAME,
    CHARACTERS_DIR_NAME,
    DEFAULT_AVATAR_FILE_NAME,
    DEFAULT_ILLUSTRATION_FILE_NAME,
    ILLUSTRATIONS_DIR_NAME,
    IMAGES_URL_PREFIX,
    MANIFEST_FILE_NAME,
    SITE_ICONS_DIR_NAME,
    images_directory,
)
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
        self.__manifest: dict[str, Any] | None = None
        self.__manifest_loaded: bool = False

    # ------------------------------------------------------------------ #
    # Manifest loading
    # ------------------------------------------------------------------ #
    def _load_manifest(self) -> dict[str, Any] | None:
        """Loads and caches the avatar manifest.json if present.

        Returns:
            dict[str, Any] | None: The parsed manifest dictionary, or `None`
            when the manifest file does not exist or cannot be parsed.
        """
        if self.__manifest_loaded:
            return self.__manifest

        manifest_path = self.root / AVATARS_DIR_NAME / MANIFEST_FILE_NAME
        if manifest_path.is_file():
            try:
                self.__manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                logger.exception("Failed to parse avatar manifest at '%s'.", manifest_path)
                self.__manifest = None
        else:
            self.__manifest = None

        self.__manifest_loaded = True
        return self.__manifest

    @property
    def manifest(self) -> dict[str, Any] | None:
        """The parsed avatar manifest, if available."""
        return self._load_manifest()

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
    def characters_archetypes(self) -> tuple[dict[str, str], ...]:
        """The list of character archetypes defined in the manifest."""
        manifest = self.manifest
        if manifest and isinstance(manifest.get("characters_archetypes"), list):
            return tuple(manifest["characters_archetypes"])
        return ()

    @property
    def backgrounds_archetypes(self) -> tuple[dict[str, str], ...]:
        """The list of background archetypes defined in the manifest."""
        manifest = self.manifest
        if manifest and isinstance(manifest.get("backgrounds_archetypes"), list):
            return tuple(manifest["backgrounds_archetypes"])
        return ()

    @property
    def characters(self) -> tuple[str, ...]:
        """The identifiers (archetype/reference) of available characters."""
        manifest = self.manifest
        if manifest and isinstance(manifest.get("characters"), list):
            return tuple(
                f"{item['archetype_id']}/{item['reference']}"
                for item in manifest["characters"]
                if isinstance(item, dict) and "archetype_id" in item and "reference" in item
            )

        # Fallback to scanning characters directory if manifest is absent
        char_dir = self.root / AVATARS_DIR_NAME / CHARACTERS_DIR_NAME
        if char_dir.is_dir():
            result: list[str] = []
            for arch in sorted(char_dir.iterdir()):
                if arch.is_dir():
                    for ref in sorted(arch.iterdir()):
                        if ref.is_dir():
                            result.append(f"{arch.name}/{ref.name}")
            if result:
                return tuple(result)
        return ()

    @property
    def backgrounds(self) -> tuple[str, ...]:
        """The identifiers (archetype/reference) of available backgrounds."""
        manifest = self.manifest
        if manifest and isinstance(manifest.get("backgrounds"), list):
            return tuple(
                f"{item['archetype_id']}/{item['reference']}"
                for item in manifest["backgrounds"]
                if isinstance(item, dict) and "archetype_id" in item and "reference" in item
            )

        # Fallback to scanning backgrounds directory if manifest is absent
        bg_dir = self.root / AVATARS_DIR_NAME / BACKGROUNDS_DIR_NAME
        if bg_dir.is_dir():
            result: list[str] = []
            for arch in sorted(bg_dir.iterdir()):
                if arch.is_dir():
                    for ref in sorted(arch.iterdir()):
                        if ref.is_dir():
                            result.append(f"{arch.name}/{ref.name}")
            if result:
                return tuple(result)
        return ()

    @property
    def default_background(self) -> str | None:
        """The first available background identifier, or `None`."""
        bgs = self.backgrounds
        return bgs[0] if bgs else None

    @property
    def default_character(self) -> str | None:
        """The first available character identifier, or `None`."""
        chars = self.characters
        return chars[0] if chars else None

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
    def default_composite_avatar(self) -> str | None:
        """The default composite avatar (background:character), or `None`."""
        default_bg = self.default_background
        default_char = self.default_character
        if default_bg and default_char:
            return f"{default_bg}:{default_char}"
        return default_char

    @property
    def avatars(self) -> tuple[str, ...]:
        """The available player avatar identifiers or legacy file names.

        Returns:
            tuple[str, ...]: The sorted avatar identifiers.
        """
        # If manifest or structured directories exist, return composite avatar strings
        chars = self.characters
        default_bg = self.default_background
        if chars and default_bg:
            return tuple(f"{default_bg}:{char}" for char in chars)
        if chars:
            return chars

        # Otherwise fallback to legacy flat files in avatars/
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
        """The avatar used when the user did not choose one, or for temporary players.

        Returns:
            str | None: The default avatar file name (such as `avatar_default.svg`),
            or the default composite avatar key, or `None`.
        """
        if self.default_avatar_file:
            return DEFAULT_AVATAR_FILE_NAME
        default_bg = self.default_background
        default_char = self.default_character
        if default_bg and default_char:
            return f"{default_bg}:{default_char}"
        if default_char:
            return default_char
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
    def _closest_variant_size(self, size: int) -> int:
        """Finds the closest available variant size in AVATAR_VARIANT_SIZES.

        Args:
            size (int): Target pixel size.

        Returns:
            int: The closest supported variant size (32, 64, 128, 256, 512, 1024).
        """
        return min(AVATAR_VARIANT_SIZES, key=lambda s: abs(s - size))

    def background_url(self, name: str | None, size: int = 32) -> str | None:
        """Returns the URL of a background variant.

        Args:
            name (str | None): Background key (e.g. 'blue/001') or None.
            size (int): Image dimension in pixels. Defaults to 32.

        Returns:
            str | None: The URL to the background image, or `None`.
        """
        target = name if (name and name in self.backgrounds) else self.default_background
        if target is None:
            return None
        variant_size = self._closest_variant_size(size)
        return f"{IMAGES_URL_PREFIX}/{AVATARS_DIR_NAME}/{BACKGROUNDS_DIR_NAME}/{target}/{variant_size}.webp"

    def character_url(self, name: str | None, size: int = 32) -> str | None:
        """Returns the URL of a character variant.

        Args:
            name (str | None): Character key (e.g. 'alchemist/001') or None.
            size (int): Image dimension in pixels. Defaults to 32.

        Returns:
            str | None: The URL to the character image, or `None`.
        """
        target = name if (name and name in self.characters) else self.default_character
        if target is None:
            # Fallback to legacy flat file if available
            legacy_names = self._names(AVATARS_DIR_NAME)
            if name in legacy_names or self.default_avatar in legacy_names:
                return self._url(AVATARS_DIR_NAME, name, legacy_names, self.default_avatar)
            return None
        variant_size = self._closest_variant_size(size)
        return f"{IMAGES_URL_PREFIX}/{AVATARS_DIR_NAME}/{CHARACTERS_DIR_NAME}/{target}/{variant_size}.webp"

    def split_avatar(self, avatar: str | None) -> tuple[str | None, str | None]:
        """Splits an avatar string into background and character keys.

        Args:
            avatar (str | None): Composite avatar string (e.g. 'blue/001:alchemist/001').

        Returns:
            tuple[str | None, str | None]: (background_key, character_key), or
            (None, None) when the avatar is not composite or recognized.
        """
        if not avatar or avatar == DEFAULT_AVATAR_FILE_NAME or avatar == "avatar_default":
            return None, None

        if ":" in avatar:
            bg_key, char_key = avatar.split(":", 1)
            bg = bg_key if bg_key in self.backgrounds else None
            char = char_key if char_key in self.characters else None
            return bg, char

        # If not composite, check if it matches a background or character
        if avatar in self.characters:
            return self.default_background, avatar
        if avatar in self.backgrounds:
            return avatar, self.default_character

        return None, None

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

    def avatar_urls(
        self, avatar: str | None, size: int = 32
    ) -> tuple[str | None, str | None]:
        """Returns the background and character URLs for a composite avatar.

        Args:
            avatar (str | None): Composite avatar string, SVG name, legacy
                avatar name, or reference to an uploaded image.
            size (int): Image size in pixels. Defaults to 32.

        Returns:
            tuple[str | None, str | None]: (background_url, character_url). An
            uploaded image is returned as the character URL, without a
            background, since it is a complete illustration.
        """
        if preset := preset_url(avatar):
            return None, preset
        if is_uploaded_avatar(avatar):
            return None, self.uploaded_avatar_url(avatar)

        default_name = avatar == DEFAULT_AVATAR_FILE_NAME or avatar == "avatar_default"
        if default_name and self.default_avatar_url:
            return None, self.default_avatar_url

        # If legacy flat image file exists, return (None, avatar_url)
        legacy_names = self._names(AVATARS_DIR_NAME)
        if avatar and avatar in legacy_names:
            return None, f"{IMAGES_URL_PREFIX}/{AVATARS_DIR_NAME}/{avatar}"

        bg_key, char_key = self.split_avatar(avatar)
        bg_url = self.background_url(bg_key, size=size) if bg_key else None
        char_url = self.character_url(char_key, size=size) if char_key else None
        if bg_url is None and char_url is None and self.default_avatar_url:
            return None, self.default_avatar_url
        return bg_url, char_url

    def avatar_url(self, name: str | None, size: int = 32) -> str | None:
        """Returns the URL of an avatar (character, default SVG, legacy image or upload).

        Args:
            name (str | None): The file name, composite key or uploaded image
                reference of the avatar.
            size (int): Image size in pixels. Defaults to 32.

        Returns:
            str | None: The URL to use in the interface, or `None`.
        """
        if preset := preset_url(name):
            return preset
        if is_uploaded_avatar(name):
            return self.uploaded_avatar_url(name) or self.default_avatar_url

        default_name = name == DEFAULT_AVATAR_FILE_NAME or name == "avatar_default"
        if default_name and self.default_avatar_url:
            return self.default_avatar_url

        legacy_names = self._names(AVATARS_DIR_NAME)
        if legacy_names and (name in legacy_names or not self.characters):
            return self._url(AVATARS_DIR_NAME, name, legacy_names, self.default_avatar)

        _, char_url = self.avatar_urls(name, size=size)
        return char_url or self.background_url(name, size=size) or self.default_avatar_url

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
