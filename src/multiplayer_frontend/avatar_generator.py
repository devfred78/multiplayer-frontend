"""Avatar generation and manifest management from master images.

This module processes square PNG master images located in the masters directory
and generates character and background variants in WEBP format across multiple
resolutions (32, 64, 128, 256, 512, 1024 px). It also validates master naming
conventions, checks image dimensions and aspect ratios, and generates or updates
the `manifest.json` file.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from .constants import (
    AVATAR_VARIANT_SIZES,
    BACKGROUNDS_DIR_NAME,
    CHARACTERS_DIR_NAME,
    MANIFEST_FILE_NAME,
    MASTERS_DIR_NAME,
    MIN_MASTER_IMAGE_SIZE,
    images_directory,
)
from .exceptions import AvatarGenerationError

logger = logging.getLogger(__name__)

# Valid gender codes for avatar master files.
VALID_GENDERS: frozenset[str] = frozenset({"M", "F", "NA"})

# Manifest schema version.
MANIFEST_VERSION: int = 1

# Regex pattern for 3-digit reference.
REFERENCE_PATTERN: re.Pattern[str] = re.compile(r"^\d{3}$")


@dataclass(frozen=True)
class MasterMetadata:
    """Parsed metadata from a master avatar or background file name.

    Attributes:
        path (Path): Absolute or relative path to the master file.
        file_name (str): The master file name (e.g. `avatar_warrior_001_M_elfe.png`).
        is_character (bool): `True` for avatar/character, `False` for background.
        archetype (str): Original archetype name extracted from the file name.
        archetype_id (str): Normalized unique archetype identifier (lowercase).
        default_display_name (str): Display name for the archetype in default language.
        reference (str): 3-digit reference number (e.g. `001`).
        gender (str): Gender code (`M`, `F`, or `NA`) for characters; empty for backgrounds.
        race (str): Race/origin for characters; empty for backgrounds.
        specificities (str): Optional specificities (empty string when absent).
    """

    path: Path
    file_name: str
    is_character: bool
    archetype: str
    archetype_id: str
    default_display_name: str
    reference: str
    gender: str = ""
    race: str = ""
    specificities: str = ""

    @property
    def target_category_dir(self) -> str:
        """Returns the subdirectory name under avatars for this item.

        Returns:
            str: Either `characters` or `backgrounds`.
        """
        return CHARACTERS_DIR_NAME if self.is_character else BACKGROUNDS_DIR_NAME

    @property
    def key(self) -> tuple[bool, str, str]:
        """Returns a unique key identifying the item within its category.

        Returns:
            tuple[bool, str, str]: `(is_character, archetype_id, reference)`.
        """
        return (self.is_character, self.archetype_id, self.reference)


def normalize_display_name(archetype: str) -> str:
    """Formats an archetype string into a user-friendly display name.

    Args:
        archetype (str): The raw archetype string.

    Returns:
        str: The formatted display name.
    """
    cleaned: str = archetype.replace("_", " ").strip()
    if not cleaned:
        return ""
    # If already mixed case (e.g. 'DarkKnight' or 'Alchemist'), preserve casing;
    # if lower case, capitalize first letter.
    if cleaned.islower():
        return cleaned.capitalize()
    return cleaned


def parse_master_filename(file_path: Path | str) -> MasterMetadata:
    """Parses and validates a master image file name according to specifications.

    Avatar file names must follow:
        `avatar_<archetype>_<reference>_<gender>_<race>[_<specificity>].png`
    Background file names must follow:
        `background_<archetype>_<reference>[_<specificity>].png`

    Args:
        file_path (Path | str): The path or file name of the master image.

    Returns:
        MasterMetadata: The parsed metadata.

    Raises:
        AvatarGenerationError: If the file name does not match the specifications.
    """
    path: Path = Path(file_path)
    file_name: str = path.name
    stem: str
    parts: list[str]
    is_character: bool
    archetype: str
    archetype_id: str
    display_name: str
    reference: str
    gender: str
    race: str
    specificities: str

    if path.suffix.lower() != ".png":
        raise AvatarGenerationError(
            f"Invalid file extension for master '{file_name}': expected '.png', got '{path.suffix}'."
        )

    stem = path.stem
    parts = stem.split("_")

    if stem.startswith("avatar_"):
        is_character = True
        if len(parts) < 5:
            raise AvatarGenerationError(
                f"Invalid avatar master file name '{file_name}': expected at least 5 elements "
                "('avatar_<archetype>_<reference>_<gender>_<race>[_<specificity>].png'), "
                f"got {len(parts)}."
            )
        archetype = parts[1].strip()
        reference = parts[2].strip()
        gender = parts[3].strip()
        race = parts[4].strip()
        specificities = "_".join(parts[5:]).strip() if len(parts) > 5 else ""

        if not archetype:
            raise AvatarGenerationError(
                f"Missing archetype in avatar master file name '{file_name}'."
            )
        if not REFERENCE_PATTERN.match(reference):
            raise AvatarGenerationError(
                f"Invalid reference '{reference}' in avatar master file name '{file_name}': "
                "expected exactly 3 digits (e.g. '001')."
            )
        if gender not in VALID_GENDERS:
            raise AvatarGenerationError(
                f"Invalid gender '{gender}' in avatar master file name '{file_name}': "
                f"expected one of {sorted(VALID_GENDERS)}."
            )
        if not race:
            raise AvatarGenerationError(
                f"Missing race in avatar master file name '{file_name}'."
            )

        archetype_id = archetype.lower()
        display_name = normalize_display_name(archetype)

        return MasterMetadata(
            path=path,
            file_name=file_name,
            is_character=is_character,
            archetype=archetype,
            archetype_id=archetype_id,
            default_display_name=display_name,
            reference=reference,
            gender=gender,
            race=race,
            specificities=specificities,
        )

    if stem.startswith("background_"):
        is_character = False
        if len(parts) < 3:
            raise AvatarGenerationError(
                f"Invalid background master file name '{file_name}': expected at least 3 elements "
                "('background_<archetype>_<reference>[_<specificity>].png'), "
                f"got {len(parts)}."
            )
        archetype = parts[1].strip()
        reference = parts[2].strip()
        specificities = "_".join(parts[3:]).strip() if len(parts) > 3 else ""

        if not archetype:
            raise AvatarGenerationError(
                f"Missing archetype in background master file name '{file_name}'."
            )
        if not REFERENCE_PATTERN.match(reference):
            raise AvatarGenerationError(
                f"Invalid reference '{reference}' in background master file name '{file_name}': "
                "expected exactly 3 digits (e.g. '001')."
            )

        archetype_id = archetype.lower()
        display_name = normalize_display_name(archetype)

        return MasterMetadata(
            path=path,
            file_name=file_name,
            is_character=is_character,
            archetype=archetype,
            archetype_id=archetype_id,
            default_display_name=display_name,
            reference=reference,
            gender="",
            race="",
            specificities=specificities,
        )

    raise AvatarGenerationError(
        f"Unrecognized master file name '{file_name}': must start with 'avatar_' or 'background_'."
    )


def validate_master_image(file_path: Path) -> None:
    """Validates that a master image file exists, is a valid PNG, is square and >= 1024px.

    Args:
        file_path (Path): Path to the image file to validate.

    Raises:
        AvatarGenerationError: If the image file fails any validation check.
    """
    image: Image.Image | None = None
    width: int
    height: int

    if not file_path.is_file():
        raise AvatarGenerationError(f"Master file not found: '{file_path}'.")

    try:
        image = Image.open(file_path)
        if image.format != "PNG":
            raise AvatarGenerationError(
                f"Master image '{file_path.name}' is not a PNG file (detected format: '{image.format}')."
            )
        width, height = image.size
        if width != height:
            raise AvatarGenerationError(
                f"Master image '{file_path.name}' is not square ({width}x{height} pixels)."
            )
        if width < MIN_MASTER_IMAGE_SIZE:
            raise AvatarGenerationError(
                f"Master image '{file_path.name}' side ({width}px) is smaller than required minimum "
                f"({MIN_MASTER_IMAGE_SIZE}px)."
            )
    except UnidentifiedImageError as err:
        raise AvatarGenerationError(
            f"Cannot identify or decode image file '{file_path.name}'."
        ) from err
    except Exception as err:
        if isinstance(err, AvatarGenerationError):
            raise
        raise AvatarGenerationError(
            f"Error inspecting master image '{file_path.name}': {err}"
        ) from err
    finally:
        if image is not None:
            image.close()


def generate_variants(
    master_path: Path,
    output_target_dir: Path,
    sizes: tuple[int, ...] = AVATAR_VARIANT_SIZES,
    force: bool = False,
) -> dict[str, dict[str, Any]]:
    """Generates resized WEBP variants for a single master image.

    Downsampling is performed progressively from highest to lowest resolution
    for optimal performance and visual quality.

    Args:
        master_path (Path): Path to the source master PNG image.
        output_target_dir (Path): Destination directory for the WEBP variants.
        sizes (tuple[int, ...]): Tuple of target square resolutions. Defaults to
            `AVATAR_VARIANT_SIZES`.
        force (bool): When `True`, regenerate variants even if they exist. Defaults to `False`.

    Returns:
        dict[str, dict[str, Any]]: The variants dictionary formatted for `manifest.json`.

    Raises:
        AvatarGenerationError: If variant generation fails.
    """
    variants: dict[str, dict[str, Any]] = {}
    master_image: Image.Image | None = None
    sorted_sizes: list[int]
    current_image: Image.Image | None = None
    previous_image: Image.Image | None = None
    variant_file: str
    variant_path: Path

    output_target_dir.mkdir(parents=True, exist_ok=True)

    # Populate variants dictionary in ascending resolution order
    for size in sorted(sizes):
        variant_file = f"{size}.webp"
        variants[str(size)] = {
            "file": variant_file,
            "width": size,
            "height": size,
        }

    # If not forcing regeneration and all files already exist, skip image processing
    if not force and all((output_target_dir / f"{s}.webp").is_file() for s in sizes):
        return variants

    sorted_sizes = sorted(sizes, reverse=True)

    try:
        master_image = Image.open(master_path)
        current_image = master_image

        for size in sorted_sizes:
            variant_file = f"{size}.webp"
            variant_path = output_target_dir / variant_file

            if current_image.size != (size, size):
                resized = current_image.resize((size, size), Image.Resampling.LANCZOS)
                if previous_image is not None and previous_image is not master_image:
                    previous_image.close()
                previous_image = resized
                current_image = resized

            if force or not variant_path.is_file():
                current_image.save(variant_path, "WEBP", quality=90)
    except Exception as err:
        logger.exception("Failed to generate variants for '%s'", master_path)
        raise AvatarGenerationError(
            f"Failed to generate variants for '{master_path.name}': {err}"
        ) from err
    finally:
        if previous_image is not None and previous_image is not master_image:
            previous_image.close()
        if master_image is not None:
            master_image.close()

    return variants


class AvatarProcessor:
    """Manages avatar generation and manifest synchronization.

    Attributes:
        avatars_dir (Path): Root directory for avatars containing `masters/`,
            `characters/`, `backgrounds/` and `manifest.json`.
        masters_dir (Path): Directory containing master PNG images.
        characters_dir (Path): Directory containing generated character variants.
        backgrounds_dir (Path): Directory containing generated background variants.
        manifest_path (Path): Path to `manifest.json`.
    """

    def __init__(self, avatars_dir: Path | None = None, masters_dir: Path | None = None):
        """Initializes the processor.

        Args:
            avatars_dir (Path | None): The avatars root directory. When `None`,
                defaults to `images_directory() / 'avatars'`.
            masters_dir (Path | None): The masters directory. When `None`,
                defaults to `avatars_dir / 'masters'`.
        """
        root_avatars: Path = (
            avatars_dir if avatars_dir is not None else images_directory() / "avatars"
        )
        self.avatars_dir: Path = root_avatars
        self.masters_dir: Path = (
            masters_dir if masters_dir is not None else self.avatars_dir / MASTERS_DIR_NAME
        )
        self.characters_dir: Path = self.avatars_dir / CHARACTERS_DIR_NAME
        self.backgrounds_dir: Path = self.avatars_dir / BACKGROUNDS_DIR_NAME
        self.manifest_path: Path = self.avatars_dir / MANIFEST_FILE_NAME

    def load_manifest(self) -> dict[str, Any]:
        """Loads the existing `manifest.json` file if it exists, or returns an empty template.

        Returns:
            dict[str, Any]: The loaded or newly created manifest dictionary.

        Raises:
            AvatarGenerationError: If the manifest cannot be read or contains invalid JSON.
        """
        content: str
        data: Any

        if not self.manifest_path.is_file():
            return {
                "version": MANIFEST_VERSION,
                "characters_archetypes": [],
                "backgrounds_archetypes": [],
                "characters": [],
                "backgrounds": [],
            }

        try:
            content = self.manifest_path.read_text(encoding="utf-8")
            data = json.loads(content)
            if not isinstance(data, dict):
                raise AvatarGenerationError(
                    f"Manifest '{self.manifest_path}' is corrupted: root element must be a JSON object."
                )
            data.setdefault("version", MANIFEST_VERSION)
            data.setdefault("characters_archetypes", [])
            data.setdefault("backgrounds_archetypes", [])
            data.setdefault("characters", [])
            data.setdefault("backgrounds", [])
            return data
        except Exception as err:
            if isinstance(err, AvatarGenerationError):
                raise
            raise AvatarGenerationError(
                f"Failed to read existing manifest '{self.manifest_path}': {err}"
            ) from err

    def save_manifest(self, manifest_data: dict[str, Any]) -> None:
        """Saves manifest data to `manifest.json`.

        Args:
            manifest_data (dict[str, Any]): The manifest structure to serialize.

        Raises:
            AvatarGenerationError: If saving the manifest fails.
        """
        temp_path: Path = self.manifest_path.with_suffix(".tmp")
        try:
            self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path.write_text(
                json.dumps(manifest_data, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            temp_path.replace(self.manifest_path)
        except Exception as err:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise AvatarGenerationError(
                f"Failed to save manifest to '{self.manifest_path}': {err}"
            ) from err

    def clean_output_directories(self) -> None:
        """Removes existing `characters/` and `backgrounds/` directories."""
        if self.characters_dir.exists():
            shutil.rmtree(self.characters_dir)
        if self.backgrounds_dir.exists():
            shutil.rmtree(self.backgrounds_dir)

    def scan_all_masters(self) -> list[Path]:
        """Scans and returns all `.png` files in the masters directory.

        Returns:
            list[Path]: Sorted list of master PNG files.

        Raises:
            AvatarGenerationError: If the masters directory does not exist.
        """
        if not self.masters_dir.is_dir():
            raise AvatarGenerationError(
                f"Masters directory does not exist: '{self.masters_dir}'."
            )
        return sorted(self.masters_dir.glob("*.png"))

    def resolve_master_paths(self, file_args: list[str | Path]) -> list[Path]:
        """Resolves specified file arguments against masters directory or current path.

        Args:
            file_args (list[str | Path]): List of filenames or paths.

        Returns:
            list[Path]: List of resolved absolute or relative `Path` objects.

        Raises:
            AvatarGenerationError: If any specified file does not exist.
        """
        resolved: list[Path] = []
        path_candidate: Path

        for arg in file_args:
            path_candidate = Path(arg)
            if not path_candidate.is_file():
                # Try relative to masters_dir
                path_candidate = self.masters_dir / arg
            if not path_candidate.is_file():
                raise AvatarGenerationError(f"Specified master file does not exist: '{arg}'.")
            resolved.append(path_candidate)
        return resolved

    def validate_and_parse_masters(
        self, master_paths: list[Path]
    ) -> tuple[list[MasterMetadata], list[str]]:
        """Parses and validates a list of master files, collecting any errors.

        Checks file name convention, image format, square aspect ratio, minimum size,
        and ensures no duplicate `(archetype_id, reference)` pairs exist within the set.

        Args:
            master_paths (list[Path]): Master files to validate.

        Returns:
            tuple[list[MasterMetadata], list[str]]: A tuple containing the list of valid
            metadata items and a list of error message strings.
        """
        valid_items: list[MasterMetadata] = []
        errors: list[str] = []
        seen_keys: dict[tuple[bool, str, str], MasterMetadata] = {}
        meta: MasterMetadata

        for path in master_paths:
            try:
                meta = parse_master_filename(path)
                validate_master_image(path)

                if meta.key in seen_keys:
                    conflict: MasterMetadata = seen_keys[meta.key]
                    category: str = "character" if meta.is_character else "background"
                    errors.append(
                        f"Duplicate reference conflict for {category} archetype '{meta.archetype_id}' "
                        f"and reference '{meta.reference}': file '{meta.file_name}' conflicts with "
                        f"'{conflict.file_name}'."
                    )
                else:
                    seen_keys[meta.key] = meta
                    valid_items.append(meta)
            except AvatarGenerationError as err:
                errors.append(str(err))
            except Exception as err:  # noqa: BLE001
                errors.append(f"Unexpected error validating '{path.name}': {err}")

        return valid_items, errors

    def process(
        self,
        master_files: list[str | Path] | None = None,
        force: bool = False,
        clean: bool = False,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Runs the full avatar generation and manifest synchronization pipeline.

        Args:
            master_files (list[str | Path] | None): Specific master files to add/update.
                When `None` or empty, all files in `masters_dir` are processed.
            force (bool): Force re-generation of all WEBP variants.
            clean (bool): Clean existing output directories before generation.
            dry_run (bool): Only validate and report without writing any files.

        Returns:
            dict[str, Any]: The resulting manifest dictionary.

        Raises:
            AvatarGenerationError: If validation fails or processing cannot complete.
        """
        target_paths: list[Path]
        metadata_list: list[MasterMetadata]
        errors: list[str]
        manifest_data: dict[str, Any]
        char_archetypes: dict[str, str] = {}
        bg_archetypes: dict[str, str] = {}
        char_entries: dict[tuple[str, str], dict[str, Any]] = {}
        bg_entries: dict[tuple[str, str], dict[str, Any]] = {}
        meta: MasterMetadata
        target_dir: Path
        variants: dict[str, dict[str, Any]]
        entry: dict[str, Any]

        if master_files:
            target_paths = self.resolve_master_paths(master_files)
        else:
            target_paths = self.scan_all_masters()

        if not target_paths:
            logger.warning("No master images found to process in '%s'.", self.masters_dir)
            return self.load_manifest()

        metadata_list, errors = self.validate_and_parse_masters(target_paths)
        if errors:
            formatted_errors: str = "\n- ".join(errors)
            raise AvatarGenerationError(
                f"Errors detected in master avatar files:\n- {formatted_errors}"
            )

        if dry_run:
            logger.info("Dry-run validation successful for %d files.", len(metadata_list))
            return self.load_manifest()

        if clean and not master_files:
            self.clean_output_directories()
            manifest_data = {
                "version": MANIFEST_VERSION,
                "characters_archetypes": [],
                "backgrounds_archetypes": [],
                "characters": [],
                "backgrounds": [],
            }
        else:
            manifest_data = self.load_manifest()

        # Build existing index
        for item in manifest_data.get("characters_archetypes", []):
            char_archetypes[item["id_name"]] = item["default_display_name"]
        for item in manifest_data.get("backgrounds_archetypes", []):
            bg_archetypes[item["id_name"]] = item["default_display_name"]
        for item in manifest_data.get("characters", []):
            char_entries[(item["archetype_id"], item["reference"])] = item
        for item in manifest_data.get("backgrounds", []):
            bg_entries[(item["archetype_id"], item["reference"])] = item

        # Generate variants and update index
        for meta in metadata_list:
            if meta.is_character:
                target_dir = self.characters_dir / meta.archetype_id / meta.reference
                variants = generate_variants(meta.path, target_dir, force=force)
                char_archetypes[meta.archetype_id] = meta.default_display_name
                entry = {
                    "archetype_id": meta.archetype_id,
                    "reference": meta.reference,
                    "gender": meta.gender,
                    "race": meta.race,
                    "specificities": meta.specificities,
                    "master_file": meta.file_name,
                    "variants": variants,
                }
                char_entries[(meta.archetype_id, meta.reference)] = entry
            else:
                target_dir = self.backgrounds_dir / meta.archetype_id / meta.reference
                variants = generate_variants(meta.path, target_dir, force=force)
                bg_archetypes[meta.archetype_id] = meta.default_display_name
                entry = {
                    "archetype_id": meta.archetype_id,
                    "reference": meta.reference,
                    "specificities": meta.specificities,
                    "master_file": meta.file_name,
                    "variants": variants,
                }
                bg_entries[(meta.archetype_id, meta.reference)] = entry

        # Rebuild sorted manifest
        manifest_data["characters_archetypes"] = [
            {"id_name": arch_id, "default_display_name": display_name}
            for arch_id, display_name in sorted(char_archetypes.items(), key=lambda x: x[0])
        ]
        manifest_data["backgrounds_archetypes"] = [
            {"id_name": arch_id, "default_display_name": display_name}
            for arch_id, display_name in sorted(bg_archetypes.items(), key=lambda x: x[0])
        ]
        manifest_data["characters"] = [
            char_entries[key]
            for key in sorted(char_entries.keys(), key=lambda x: (x[0], x[1]))
        ]
        manifest_data["backgrounds"] = [
            bg_entries[key]
            for key in sorted(bg_entries.keys(), key=lambda x: (x[0], x[1]))
        ]

        self.save_manifest(manifest_data)
        logger.info(
            "Avatar processing completed: %d characters, %d backgrounds.",
            len(manifest_data["characters"]),
            len(manifest_data["backgrounds"]),
        )
        return manifest_data


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line argument parser for avatar generation.

    Returns:
        argparse.ArgumentParser: The configured argument parser.
    """
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Generate avatar and background WEBP variants and update manifest.json "
        "from master images."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Optional list of specific master files to add/update. "
        "If omitted, all files in the masters directory are processed.",
    )
    parser.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="Force re-generation of all image variants and overwrite existing files.",
    )
    parser.add_argument(
        "-c",
        "--clean",
        action="store_true",
        help="Clean existing characters and backgrounds output directories before generation.",
    )
    parser.add_argument(
        "--avatars-dir",
        type=Path,
        default=None,
        help="Path to the avatars directory (default: images/avatars).",
    )
    parser.add_argument(
        "--masters-dir",
        type=Path,
        default=None,
        help="Path to the masters directory (default: images/avatars/masters).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate master files and print errors without generating images or modifying manifest.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for the avatar generation CLI tool.

    Args:
        argv (list[str] | None): Command line arguments. Defaults to `sys.argv[1:]`.

    Returns:
        int: Exit status code (0 for success, 1 on error).
    """
    parser: argparse.ArgumentParser = build_parser()
    args: argparse.Namespace = parser.parse_args(argv)
    processor: AvatarProcessor
    manifest: dict[str, Any]

    log_level: int = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(level=log_level, format="%(levelname)s: %(message)s")
    logging.getLogger("PIL").setLevel(logging.INFO)

    processor = AvatarProcessor(
        avatars_dir=args.avatars_dir,
        masters_dir=args.masters_dir,
    )

    try:
        manifest = processor.process(
            master_files=args.files if args.files else None,
            force=args.force,
            clean=args.clean,
            dry_run=args.dry_run,
        )
        print(
            f"Successfully processed avatars: {len(manifest.get('characters', []))} characters, "
            f"{len(manifest.get('backgrounds', []))} backgrounds."
        )
        return 0
    except AvatarGenerationError as err:
        sys.stderr.write(f"Error: {err}\n")
        return 1
    except Exception as err:
        logger.exception("Unexpected error during avatar generation")
        sys.stderr.write(f"Fatal error: {err}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
