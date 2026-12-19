"""Tests of the access to the images of the user interface."""

from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

from multiplayer_frontend.assets import AssetLibrary
from multiplayer_frontend.banner_colors import PALETTES
from multiplayer_frontend.constants import (
    DEFAULT_ILLUSTRATION_FILE_NAME,
    IMAGES_URL_PREFIX,
    images_directory,
)
from multiplayer_frontend.illustration_presets import CATALOGS, illustration_preset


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

    assert library.avatars
    assert library.illustrations
    assert library.default_avatar == "avatar_default.svg"
    assert library.default_avatar_file == "avatar_default.svg"
    assert library.default_avatar_url == f"{IMAGES_URL_PREFIX}/avatars/avatar_default.svg"
    assert library.default_illustration == DEFAULT_ILLUSTRATION_FILE_NAME
    assert library.default_illustration_file == DEFAULT_ILLUSTRATION_FILE_NAME
    assert (
        library.default_illustration_url
        == f"{IMAGES_URL_PREFIX}/illustrations/{DEFAULT_ILLUSTRATION_FILE_NAME}"
    )


def test_preset_resolution() -> None:
    """A preset is self-contained and unknown keys use the neutral image."""
    library = AssetLibrary(images_directory())
    assert (library.avatar_url("preset:green:rook") or "").startswith("data:image/svg+xml,")
    assert library.avatar_url("preset:green:unknown") == library.default_avatar_url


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


def test_illustration_catalogs_are_distinct_vector_images() -> None:
    """Both catalogs have ten drawings in each of the five banner colors."""
    assert set(CATALOGS) == {"game", "group"}
    images = set()
    for kind, drawings in CATALOGS.items():
        assert len(drawings) == 10
        for name in drawings:
            for color, (dark, light) in PALETTES.items():
                url = illustration_preset(f"{kind}:{color}:{name}")
                assert url and url.startswith("data:image/svg+xml,")
                svg = unquote(url.split(",", 1)[1])
                assert dark in svg and light in svg
                assert ElementTree.fromstring(svg).tag == "{http://www.w3.org/2000/svg}svg"
                images.add(svg)
    assert len(images) == 100
    assert illustration_preset("group:blue:dice") is None
    assert illustration_preset("game:blue:castle") is None
