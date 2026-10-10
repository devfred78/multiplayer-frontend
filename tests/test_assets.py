"""Tests of the access to the images of the user interface."""

from pathlib import Path

from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.constants import (
    DEFAULT_ILLUSTRATION_FILE_NAME,
    IMAGES_URL_PREFIX,
    images_directory,
)


def build_library(root: Path, avatars: tuple[str, ...], illustrations: tuple[str, ...]) -> AssetLibrary:
    """Builds a library over a temporary images directory.

    Args:
        root (Path): The directory holding the subdirectories.
        avatars (tuple[str, ...]): The avatar file names to create.
        illustrations (tuple[str, ...]): The illustration file names to create.

    Returns:
        AssetLibrary: The library reading the created files.
    """
    (root / "avatars").mkdir(parents=True, exist_ok=True)
    (root / "illustrations").mkdir(parents=True, exist_ok=True)
    for name in avatars:
        (root / "avatars" / name).write_bytes(b"")
    for name in illustrations:
        (root / "illustrations" / name).write_bytes(b"")
    return AssetLibrary(root)


def test_the_images_of_the_project_are_found() -> None:
    """The images shipped with the project are listed."""
    library = AssetLibrary(images_directory())

    assert library.manifest is not None
    assert library.characters
    assert library.backgrounds
    assert library.characters_archetypes
    assert library.backgrounds_archetypes
    assert library.avatars
    assert library.illustrations
    assert library.default_background is not None
    assert library.default_character is not None
    assert library.default_avatar == "avatar_default.svg"
    assert library.default_avatar_file == "avatar_default.svg"
    assert library.default_avatar_url == f"{IMAGES_URL_PREFIX}/avatars/avatar_default.svg"
    assert library.default_composite_avatar is not None
    assert library.default_illustration == DEFAULT_ILLUSTRATION_FILE_NAME
    assert library.default_illustration_file == DEFAULT_ILLUSTRATION_FILE_NAME
    assert (
        library.default_illustration_url
        == f"{IMAGES_URL_PREFIX}/illustrations/{DEFAULT_ILLUSTRATION_FILE_NAME}"
    )


def test_avatar_urls_resolution() -> None:
    """Resolves background, character, default SVG and composite avatar URLs."""
    library = AssetLibrary(images_directory())
    bg_key = library.default_background
    char_key = library.default_character

    assert bg_key is not None
    assert char_key is not None

    bg_url = library.background_url(bg_key, size=64)
    assert bg_url is not None
    assert f"/backgrounds/{bg_key}/64.webp" in bg_url

    char_url = library.character_url(char_key, size=128)
    assert char_url is not None
    assert f"/characters/{char_key}/128.webp" in char_url

    avatar_bg, avatar_char = library.avatar_urls(f"{bg_key}:{char_key}", size=32)
    assert avatar_bg == library.background_url(bg_key, size=32)
    assert avatar_char == library.character_url(char_key, size=32)

    # Default SVG resolution and fallback
    svg_bg, svg_char = library.avatar_urls("avatar_default.svg", size=32)
    assert svg_bg is None
    assert svg_char == f"{IMAGES_URL_PREFIX}/avatars/avatar_default.svg"
    assert library.avatar_url("avatar_default.svg") == f"{IMAGES_URL_PREFIX}/avatars/avatar_default.svg"
    assert library.avatar_url("avatar_default") == f"{IMAGES_URL_PREFIX}/avatars/avatar_default.svg"

    # Split avatar
    assert library.split_avatar(f"{bg_key}:{char_key}") == (bg_key, char_key)
    assert library.split_avatar(None) == (None, None)
    assert library.split_avatar("avatar_default.svg") == (None, None)


def test_the_images_are_sorted(tmp_path: Path) -> None:
    """The images are listed in alphabetical order."""
    library = build_library(tmp_path, ("b.png", "a.png"), ("z.png", "y.png"))

    assert library.avatars == ("a.png", "b.png")
    assert library.illustrations == ("y.png", "z.png")


def test_files_that_are_not_images_are_ignored(tmp_path: Path) -> None:
    """Only the recognized image extensions are listed."""
    library = build_library(
        tmp_path,
        ("avatar.png", "notes.txt"),
        ("chess.svg", "rules.pdf", "poker.png"),
    )

    assert library.avatars == ("avatar.png",)
    assert library.illustrations == ("chess.svg", "poker.png")


def test_svg_and_png_illustrations_are_supported(tmp_path: Path) -> None:
    """Both SVG and PNG illustrations are listed and resolved."""
    library = build_library(
        tmp_path,
        (),
        ("chess_yellow.svg", "belote.png", "checkers_blue.svg"),
    )

    assert library.illustrations == (
        "belote.png",
        "checkers_blue.svg",
        "chess_yellow.svg",
    )
    assert (
        library.illustration_url("chess_yellow.svg")
        == f"{IMAGES_URL_PREFIX}/illustrations/chess_yellow.svg"
    )
    assert (
        library.illustration_url("belote.png")
        == f"{IMAGES_URL_PREFIX}/illustrations/belote.png"
    )


def test_a_missing_directory_gives_an_empty_list(tmp_path: Path) -> None:
    """A missing subdirectory is reported as holding no image."""
    library = AssetLibrary(tmp_path / "absent")

    assert library.avatars == ()
    assert library.illustrations == ()
    assert library.default_avatar is None
    assert library.default_illustration is None


def test_the_default_image_is_the_first_one(tmp_path: Path) -> None:
    """The default image is the first one in alphabetical order when no designated default exists."""
    library = build_library(tmp_path, ("b.png", "a.png"), ("chess.png", "checkers.png"))

    assert library.default_avatar == "a.png"
    assert library.default_illustration == "checkers.png"


def test_the_designated_default_illustration_is_used(tmp_path: Path) -> None:
    """The default illustration is game_group_default.png when present."""
    library = build_library(
        tmp_path,
        (),
        ("chess.png", "game_group_default.png", "a_illustration.png"),
    )

    assert library.default_illustration == "game_group_default.png"
    assert library.default_illustration_file == "game_group_default.png"
    assert (
        library.default_illustration_url
        == f"{IMAGES_URL_PREFIX}/illustrations/game_group_default.png"
    )


def test_the_url_of_an_image_is_built(tmp_path: Path) -> None:
    """The URL of an image points to the published images directory."""
    library = build_library(tmp_path, ("wq.png",), ("Chess.png",))

    assert library.avatar_url("wq.png") == f"{IMAGES_URL_PREFIX}/avatars/wq.png"
    assert (
        library.illustration_url("Chess.png")
        == f"{IMAGES_URL_PREFIX}/illustrations/Chess.png"
    )


def test_an_unknown_image_falls_back_to_the_default_one(tmp_path: Path) -> None:
    """An image that does not exist is replaced by the default one."""
    library = build_library(tmp_path, ("wq.png",), ("Chess.png",))

    assert library.avatar_url("absent.png") == f"{IMAGES_URL_PREFIX}/avatars/wq.png"
    assert library.avatar_url(None) == f"{IMAGES_URL_PREFIX}/avatars/wq.png"


def test_no_url_is_built_without_any_image(tmp_path: Path) -> None:
    """Without any image, no URL can be built."""
    library = build_library(tmp_path, (), ())

    assert library.avatar_url("wq.png") is None
    assert library.illustration_url(None) is None
