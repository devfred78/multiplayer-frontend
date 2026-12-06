"""Tests for the local stack launcher and its data directory."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_local_stack.py"


@pytest.fixture
def launcher(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Loads the launcher with its default root paths patched out."""
    spec = importlib.util.spec_from_file_location("run_local_stack", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "DATA_DIR", Path("unused-data-dir"))
    monkeypatch.setattr(module, "SCRIPTS", Path("unused-scripts-dir"))
    monkeypatch.setattr(module, "LEGACY_PERSISTENCE_FILE", Path("unused.json"))
    return module


def test_default_paths_are_grouped_by_function(
    launcher: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "local_stack_data"
    monkeypatch.setattr(launcher, "DATA_DIR", data_dir)

    arguments = launcher.build_parser().parse_args([])
    launcher.resolve_data_paths(arguments)

    assert arguments.data_dir == data_dir
    assert arguments.persistence_file == data_dir / "server" / "multiplayer.json"
    assert arguments.config == data_dir / "frontend" / "frontend.json"
    assert arguments.images == data_dir / "images"


def test_explicit_paths_take_precedence(
    launcher: ModuleType, tmp_path: Path
) -> None:
    data_dir = tmp_path / "data"
    persistence = tmp_path / "custom-server.json"
    config = tmp_path / "custom-frontend.json"
    images = tmp_path / "custom-images"

    arguments = launcher.build_parser().parse_args(
        [
            "--data-dir",
            str(data_dir),
            "--persistence-file",
            str(persistence),
            "--config",
            str(config),
            "--images",
            str(images),
        ]
    )
    launcher.resolve_data_paths(arguments)

    assert arguments.persistence_file == persistence
    assert arguments.config == config
    assert arguments.images == images


def test_commands_use_the_resolved_paths(
    launcher: ModuleType, tmp_path: Path
) -> None:
    data_dir = tmp_path / "data"
    arguments = launcher.build_parser().parse_args(["--data-dir", str(data_dir)])
    launcher.resolve_data_paths(arguments)

    server = launcher.server_command(arguments)
    frontend = launcher.frontend_command(arguments)

    assert str(data_dir / "server" / "multiplayer.json") in server
    assert frontend[frontend.index("--config") + 1] == str(
        data_dir / "frontend" / "frontend.json"
    )
    assert frontend[frontend.index("--settings-config") + 1] == str(
        data_dir / "frontend" / "frontend-settings.json"
    )
    assert frontend[frontend.index("--data-config") + 1] == str(
        data_dir / "frontend" / "frontend-data.json"
    )
    assert frontend[frontend.index("--images") + 1] == str(data_dir / "images")


def test_preparation_moves_legacy_data_and_seeds_images(
    launcher: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "local_stack_data"
    legacy = tmp_path / "scripts"
    legacy.mkdir()
    for name in (
        "multiplayer.json",
        "frontend.json",
        "frontend-server.json",
        "frontend.migrated-20260101-000000.json",
    ):
        (legacy / name).write_text("{}", encoding="utf-8")

    shipped = tmp_path / "shipped_images"
    (shipped / "avatars").mkdir(parents=True)
    (shipped / "avatars" / "manifest.json").write_text("{}", encoding="utf-8")
    (shipped / "illustrations").mkdir()
    (shipped / "illustrations" / "picture.svg").write_text("<svg/>", encoding="utf-8")
    user = shipped / "avatars" / "users" / "user-uuid"
    user.mkdir(parents=True)
    (user / "avatar.jpg").write_bytes(b"avatar")
    staging = shipped / "avatars" / "users" / ".staging"
    staging.mkdir()
    (staging / "original.img").write_bytes(b"temporary")

    monkeypatch.setattr(launcher, "SCRIPTS", legacy)
    monkeypatch.setattr(
        launcher, "LEGACY_PERSISTENCE_FILE", legacy / "multiplayer.json"
    )
    monkeypatch.setattr(launcher, "SHIPPED_IMAGES_DIR", shipped)

    arguments = launcher.build_parser().parse_args(["--data-dir", str(data_dir)])
    launcher.resolve_data_paths(arguments)
    launcher.prepare_data_directories(arguments)

    assert not (legacy / "multiplayer.json").exists()
    assert (data_dir / "server" / "multiplayer.json").is_file()
    for name in (
        "frontend.json",
        "frontend-server.json",
        "frontend.migrated-20260101-000000.json",
    ):
        assert not (legacy / name).exists()
        assert (data_dir / "frontend" / name).is_file()

    images = data_dir / "images"
    assert (images / "avatars" / "manifest.json").is_file()
    assert (images / "illustrations" / "picture.svg").is_file()
    assert (images / "avatars" / "users" / "user-uuid" / "avatar.jpg").read_bytes() == (
        b"avatar"
    )
    assert not (images / "avatars" / "users" / ".staging").exists()

    # A second start must not erase the avatars produced in the meantime.
    (images / "avatars" / "users" / "new-uuid").mkdir()
    (images / "avatars" / "users" / "new-uuid" / "avatar.png").write_bytes(b"new")
    launcher.prepare_data_directories(arguments)
    assert (images / "avatars" / "users" / "new-uuid" / "avatar.png").read_bytes() == (
        b"new"
    )
