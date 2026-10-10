"""CLI script to generate avatar and background variants from master PNG files.

This script processes square master images in `images/avatars/masters`, resizes
them to standard resolutions (32, 64, 128, 256, 512, 1024 px) in WEBP format
inside `images/avatars/characters` and `images/avatars/backgrounds`, and creates
or updates `images/avatars/manifest.json`.

Usage examples:
    # Process all master files in images/avatars/masters
    uv run python scripts/generate_avatars.py

    # Force re-generation of all files
    uv run python scripts/generate_avatars.py --force

    # Clean existing directories and regenerate all files
    uv run python scripts/generate_avatars.py --clean

    # Add or update specific master files
    uv run python scripts/generate_avatars.py avatar_Alchemist_001_F_european.png

    # Dry-run validation only
    uv run python scripts/generate_avatars.py --dry-run
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `src` is in sys.path when running script directly from repo
ROOT: Path = Path(__file__).resolve().parents[1]
SOURCES: Path = ROOT / "src"
if str(SOURCES) not in sys.path:
    sys.path.insert(0, str(SOURCES))

from multiplayer_frontend.avatar_generator import main

if __name__ == "__main__":
    sys.exit(main())
