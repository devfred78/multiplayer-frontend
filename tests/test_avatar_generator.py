"""Tests for the avatar generator and manifest management module."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from multiplayer_frontend.avatar_generator import (
    MANIFEST_VERSION,
    AvatarProcessor,
    MasterMetadata,
    generate_variants,
    main,
    normalize_display_name,
    parse_master_filename,
    validate_master_image,
)
from multiplayer_frontend.constants import AVATAR_VARIANT_SIZES
from multiplayer_frontend.exceptions import AvatarGenerationError


def create_dummy_png(
    path: Path,
    size: tuple[int, int] = (1024, 1024),
    color: tuple[int, int, int, int] = (255, 0, 0, 255),
    fmt: str = "PNG",
) -> Path:
    """Helper creating a test image file.

    Args:
        path (Path): Target path.
        size (tuple[int, int]): Image dimensions (width, height). Defaults to (1024, 1024).
        color (tuple[int, int, int, int]): RGBA fill color. Defaults to red.
        fmt (str): Image format to save. Defaults to 'PNG'.

    Returns:
        Path: The created image file path.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", size, color)
    try:
        img.save(path, format=fmt)
    finally:
        img.close()
    return path


# ---------------------------------------------------------------------- #
# Name parsing tests
# ---------------------------------------------------------------------- #


def test_normalize_display_name() -> None:
    """Normalizes archetype names to title case or preserves mixed case."""
    assert normalize_display_name("alchemist") == "Alchemist"
    assert normalize_display_name("Alchemist") == "Alchemist"
    assert normalize_display_name("dark_knight") == "Dark knight"
    assert normalize_display_name("DarkKnight") == "DarkKnight"
    assert normalize_display_name("") == ""


def test_parse_avatar_filename_standard() -> None:
    """Parses a standard avatar master filename without specificities."""
    meta: MasterMetadata = parse_master_filename("avatar_warrior_001_M_elfe.png")

    assert meta.is_character is True
    assert meta.archetype == "warrior"
    assert meta.archetype_id == "warrior"
    assert meta.default_display_name == "Warrior"
    assert meta.reference == "001"
    assert meta.gender == "M"
    assert meta.race == "elfe"
    assert meta.specificities == ""
    assert meta.target_category_dir == "characters"
    assert meta.key == (True, "warrior", "001")


def test_parse_avatar_filename_with_specificity() -> None:
    """Parses an avatar master filename with single or multiple specificities."""
    meta: MasterMetadata = parse_master_filename(
        "avatar_Alchemist_002_F_european_potion_master.png"
    )

    assert meta.is_character is True
    assert meta.archetype == "Alchemist"
    assert meta.archetype_id == "alchemist"
    assert meta.default_display_name == "Alchemist"
    assert meta.reference == "002"
    assert meta.gender == "F"
    assert meta.race == "european"
    assert meta.specificities == "potion_master"


def test_parse_background_filename_standard() -> None:
    """Parses a background master filename without specificities."""
    meta: MasterMetadata = parse_master_filename("background_blue_001.png")

    assert meta.is_character is False
    assert meta.archetype == "blue"
    assert meta.archetype_id == "blue"
    assert meta.default_display_name == "Blue"
    assert meta.reference == "001"
    assert meta.gender == ""
    assert meta.race == ""
    assert meta.specificities == ""
    assert meta.target_category_dir == "backgrounds"
    assert meta.key == (False, "blue", "001")


def test_parse_background_filename_with_specificity() -> None:
    """Parses a background master filename with specificity."""
    meta: MasterMetadata = parse_master_filename("background_forest_003_night.png")

    assert meta.is_character is False
    assert meta.archetype == "forest"
    assert meta.archetype_id == "forest"
    assert meta.default_display_name == "Forest"
    assert meta.reference == "003"
    assert meta.specificities == "night"


def test_parse_filename_invalid_extension() -> None:
    """Rejects non-PNG files."""
    with pytest.raises(AvatarGenerationError, match="Invalid file extension"):
        parse_master_filename("avatar_warrior_001_M_elfe.jpg")


def test_parse_filename_invalid_prefix() -> None:
    """Rejects filenames that do not start with avatar_ or background_."""
    with pytest.raises(AvatarGenerationError, match="Unrecognized master file name"):
        parse_master_filename("other_warrior_001.png")


def test_parse_avatar_filename_missing_fields() -> None:
    """Rejects avatar filenames missing required components."""
    with pytest.raises(AvatarGenerationError, match="expected at least 5 elements"):
        parse_master_filename("avatar_warrior_001_M.png")


def test_parse_background_filename_missing_fields() -> None:
    """Rejects background filenames missing required components."""
    with pytest.raises(AvatarGenerationError, match="expected at least 3 elements"):
        parse_master_filename("background_blue.png")


def test_parse_avatar_filename_invalid_reference() -> None:
    """Rejects non-3-digit reference numbers."""
    with pytest.raises(AvatarGenerationError, match="Invalid reference '1'"):
        parse_master_filename("avatar_warrior_1_M_elfe.png")

    with pytest.raises(AvatarGenerationError, match="Invalid reference '0001'"):
        parse_master_filename("avatar_warrior_0001_M_elfe.png")

    with pytest.raises(AvatarGenerationError, match="Invalid reference 'abc'"):
        parse_master_filename("avatar_warrior_abc_M_elfe.png")


def test_parse_avatar_filename_invalid_gender() -> None:
    """Rejects genders other than M, F, or NA."""
    with pytest.raises(AvatarGenerationError, match="Invalid gender 'X'"):
        parse_master_filename("avatar_warrior_001_X_elfe.png")


# ---------------------------------------------------------------------- #
# Image validation tests
# ---------------------------------------------------------------------- #


def test_validate_master_image_valid(tmp_path: Path) -> None:
    """Accepts a square PNG >= 1024px."""
    img_path: Path = create_dummy_png(tmp_path / "valid.png", size=(1024, 1024))
    validate_master_image(img_path)


def test_validate_master_image_missing(tmp_path: Path) -> None:
    """Raises error if file does not exist."""
    with pytest.raises(AvatarGenerationError, match="Master file not found"):
        validate_master_image(tmp_path / "absent.png")


def test_validate_master_image_not_square(tmp_path: Path) -> None:
    """Raises error if image is not square."""
    img_path: Path = create_dummy_png(tmp_path / "rect.png", size=(1024, 1200))
    with pytest.raises(AvatarGenerationError, match="not square"):
        validate_master_image(img_path)


def test_validate_master_image_too_small(tmp_path: Path) -> None:
    """Raises error if image side is < 1024px."""
    img_path: Path = create_dummy_png(tmp_path / "small.png", size=(512, 512))
    with pytest.raises(AvatarGenerationError, match="smaller than required minimum"):
        validate_master_image(img_path)


def test_validate_master_image_corrupted(tmp_path: Path) -> None:
    """Raises error if file is not an image."""
    corrupt_path: Path = tmp_path / "corrupt.png"
    corrupt_path.write_bytes(b"not an image file")
    with pytest.raises(AvatarGenerationError, match="Cannot identify or decode"):
        validate_master_image(corrupt_path)


# ---------------------------------------------------------------------- #
# Variant generation tests
# ---------------------------------------------------------------------- #


def test_generate_variants(tmp_path: Path) -> None:
    """Generates all specified WEBP variant resolutions."""
    master: Path = create_dummy_png(tmp_path / "master.png", size=(1024, 1024))
    out_dir: Path = tmp_path / "out"

    variants: dict[str, dict[str, Any]] = generate_variants(master, out_dir, sizes=(32, 64))

    assert "32" in variants
    assert "64" in variants
    assert (out_dir / "32.webp").is_file()
    assert (out_dir / "64.webp").is_file()

    with Image.open(out_dir / "32.webp") as img32:
        assert img32.size == (32, 32)
    with Image.open(out_dir / "64.webp") as img64:
        assert img64.size == (64, 64)


# ---------------------------------------------------------------------- #
# Pipeline and conflict detection tests
# ---------------------------------------------------------------------- #


def test_processor_detects_duplicate_references(tmp_path: Path) -> None:
    """Reports conflict when two masters share archetype and reference."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    create_dummy_png(masters_dir / "avatar_warrior_001_M_elfe.png")
    create_dummy_png(masters_dir / "avatar_warrior_001_F_human.png")

    processor: AvatarProcessor = AvatarProcessor(avatars_dir=avatars_dir, masters_dir=masters_dir)

    with pytest.raises(AvatarGenerationError, match="Duplicate reference conflict"):
        processor.process()


def test_processor_full_generation(tmp_path: Path) -> None:
    """Generates characters, backgrounds and manifest from masters."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    create_dummy_png(masters_dir / "avatar_warrior_001_M_elfe.png")
    create_dummy_png(masters_dir / "avatar_mage_001_F_human.png")
    create_dummy_png(masters_dir / "background_forest_001.png")

    processor: AvatarProcessor = AvatarProcessor(avatars_dir=avatars_dir, masters_dir=masters_dir)
    manifest: dict[str, Any] = processor.process()

    assert manifest["version"] == MANIFEST_VERSION
    assert len(manifest["characters_archetypes"]) == 2
    assert len(manifest["backgrounds_archetypes"]) == 1
    assert len(manifest["characters"]) == 2
    assert len(manifest["backgrounds"]) == 1

    # Verify directory structure
    for size in AVATAR_VARIANT_SIZES:
        assert (avatars_dir / "characters" / "warrior" / "001" / f"{size}.webp").is_file()
        assert (avatars_dir / "characters" / "mage" / "001" / f"{size}.webp").is_file()
        assert (avatars_dir / "backgrounds" / "forest" / "001" / f"{size}.webp").is_file()

    # Verify manifest file on disk
    manifest_on_disk: dict[str, Any] = json.loads(
        (avatars_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest_on_disk == manifest


def test_processor_partial_addition(tmp_path: Path) -> None:
    """Adds specific master files to an existing manifest without removing existing items."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    file1: Path = create_dummy_png(masters_dir / "avatar_warrior_001_M_elfe.png")
    file2: Path = create_dummy_png(masters_dir / "avatar_mage_001_F_human.png")

    processor: AvatarProcessor = AvatarProcessor(avatars_dir=avatars_dir, masters_dir=masters_dir)

    # Process first file
    manifest1: dict[str, Any] = processor.process(master_files=[file1])
    assert len(manifest1["characters"]) == 1
    assert manifest1["characters"][0]["archetype_id"] == "warrior"

    # Add second file
    manifest2: dict[str, Any] = processor.process(master_files=[file2.name])
    assert len(manifest2["characters"]) == 2
    archetypes: list[str] = [c["archetype_id"] for c in manifest2["characters"]]
    assert archetypes == ["mage", "warrior"]  # sorted alphabetically


def test_processor_clean_option(tmp_path: Path) -> None:
    """Cleans existing output directories before full regeneration."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    create_dummy_png(masters_dir / "avatar_warrior_001_M_elfe.png")
    processor: AvatarProcessor = AvatarProcessor(avatars_dir=avatars_dir, masters_dir=masters_dir)
    processor.process()

    # Create dummy stray file in characters
    stray_file: Path = avatars_dir / "characters" / "old_stray.txt"
    stray_file.write_text("old")

    # Run with clean=True
    processor.process(clean=True)
    assert not stray_file.exists()


# ---------------------------------------------------------------------- #
# CLI main tests
# ---------------------------------------------------------------------- #


def test_main_cli_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CLI exits with 0 on successful processing."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    create_dummy_png(masters_dir / "avatar_warrior_001_M_elfe.png")

    args: list[str] = [
        "--avatars-dir",
        str(avatars_dir),
        "--masters-dir",
        str(masters_dir),
    ]

    ret: int = main(args)
    assert ret == 0
    assert (avatars_dir / "manifest.json").is_file()


def test_main_cli_error(tmp_path: Path) -> None:
    """CLI exits with 1 on validation error."""
    avatars_dir: Path = tmp_path / "avatars"
    masters_dir: Path = avatars_dir / "masters"
    masters_dir.mkdir(parents=True)

    # Invalid file (not 3-digit ref)
    create_dummy_png(masters_dir / "avatar_warrior_1_M_elfe.png")

    args: list[str] = [
        "--avatars-dir",
        str(avatars_dir),
        "--masters-dir",
        str(masters_dir),
    ]

    ret: int = main(args)
    assert ret == 1
