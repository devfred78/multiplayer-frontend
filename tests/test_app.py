"""Tests of the entry point assembling and starting the frontend.

The embedded web server is never started: `nicegui.ui.run` is replaced by a
recorder, so the tests check how the application is assembled and which
parameters it would be started with.
"""

import json
import logging
from pathlib import Path
from typing import Any

import pytest
from conftest import ADMIN_PASSWORD, ADMIN_USERNAME, ServerHandle
from nicegui.testing.user_simulation import user_simulation

from multiplayer_frontend import app as application
from multiplayer_frontend.constants import (
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
    IMAGES_URL_PREFIX,
)
from multiplayer_frontend.state import ApplicationState


class Recorder:
    """Callable remembering the arguments of each of its calls.

    Attributes:
        calls (list[tuple[tuple[Any, ...], dict[str, Any]]]): The positional
            and keyword arguments of each call, in order.
    """

    def __init__(self) -> None:
        """Initializes a recorder without any call."""
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def __call__(self, *arguments: Any, **keywords: Any) -> None:
        """Records a call.

        Args:
            *arguments: The positional arguments of the call.
            **keywords: The keyword arguments of the call.
        """
        self.calls.append((arguments, keywords))


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> dict[str, Recorder]:
    """Replaces the functions starting and publishing the web server.

    The shared state of the application is also reset, and restored when the
    test ends.

    Args:
        monkeypatch (pytest.MonkeyPatch): The patching fixture.

    Returns:
        dict[str, Recorder]: The recorders of `ui.run` and of
        `app.add_static_files`, indexed by `"run"` and `"static"`.
    """
    recorders = {"run": Recorder(), "static": Recorder()}
    monkeypatch.setattr(application.ui, "run", recorders["run"])
    monkeypatch.setattr(application.app, "add_static_files", recorders["static"])
    monkeypatch.setattr(application, "_state", None)
    return recorders


def _close_shared_state() -> None:
    """Disconnects the shared state built by `main`, when there is one."""
    if application._state is not None:
        application._state.disconnect()


# ---------------------------------------------------------------------- #
# State
# ---------------------------------------------------------------------- #
def test_the_state_is_built_from_the_given_files(
    config_path: Path, server_config_path: Path, tmp_path: Path
) -> None:
    """The state reads the given configuration file and images directory."""
    images = tmp_path / "images"
    (images / "avatars").mkdir(parents=True)
    (images / "avatars" / "robot.png").write_bytes(b"png")

    built = application.build_state(config_path, images)

    assert isinstance(built, ApplicationState)
    assert built.config.path == server_config_path
    assert built.assets.avatars == ("robot.png",)
    assert built.is_connected is False


def test_the_available_languages_follow_the_catalogues(config_path: Path) -> None:
    """The languages offered are the ones having a catalogue."""
    config_path.write_text(
        json.dumps({"version": 1, "available_languages": ["en"]}), encoding="utf-8"
    )

    built = application.build_state(config_path)

    assert set(built.config.available_languages) == set(
        built.translator.available_languages
    )
    assert {"en", "fr"} <= set(built.config.available_languages)


def test_the_shared_state_is_built_once(
    monkeypatch: pytest.MonkeyPatch, config_path: Path
) -> None:
    """Every browser session shares the same state."""
    builds = Recorder()
    original = application.build_state

    def build() -> ApplicationState:
        """Builds the state from the temporary configuration file.

        Returns:
            ApplicationState: The built state.
        """
        builds()
        return original(config_path)

    monkeypatch.setattr(application, "_state", None)
    monkeypatch.setattr(application, "build_state", build)

    first = application.state()

    assert application.state() is first
    assert len(builds.calls) == 1


async def test_the_page_shows_the_window_of_the_shared_state(
    monkeypatch: pytest.MonkeyPatch, config_path: Path
) -> None:
    """The single page of the interface draws the shared state."""
    shared = application.build_state(config_path)
    monkeypatch.setattr(application, "_state", shared)

    async with user_simulation(root=application.index) as user:
        client = await user.open("/")
        await user.should_see(shared.translate("connect.title"))
        await user.should_not_see(shared.translate("menu.title"))
        assert client.title == "frontend"


# ---------------------------------------------------------------------- #
# Command line
# ---------------------------------------------------------------------- #
def test_the_command_line_has_defaults() -> None:
    """Without any argument, the documented defaults are used."""
    arguments = application.build_parser().parse_args([])

    assert arguments.host == DEFAULT_UI_HOST
    assert arguments.port == DEFAULT_UI_PORT
    assert arguments.config is None
    assert arguments.settings_config is None
    assert arguments.data_config is None
    assert arguments.images is None
    assert arguments.no_browser is False
    assert arguments.log_level == "INFO"


def test_the_command_line_reads_every_option(tmp_path: Path) -> None:
    """Every option of the command line is parsed."""
    arguments = application.build_parser().parse_args(
        [
            "--host",
            "0.0.0.0",
            "--port",
            "9000",
            "--config",
            str(tmp_path / "frontend.json"),
            "--settings-config",
            str(tmp_path / "frontend-settings.json"),
            "--data-config",
            str(tmp_path / "frontend-data.json"),
            "--images",
            str(tmp_path),
            "--no-browser",
            "--log-level",
            "debug",
        ]
    )

    assert arguments.host == "0.0.0.0"
    assert arguments.port == 9000
    assert arguments.config == tmp_path / "frontend.json"
    assert arguments.settings_config == tmp_path / "frontend-settings.json"
    assert arguments.data_config == tmp_path / "frontend-data.json"
    assert arguments.images == tmp_path
    assert arguments.no_browser is True
    assert arguments.log_level == "debug"


def test_an_invalid_port_is_refused_by_the_command_line() -> None:
    """A port that is not a number stops the parsing."""
    with pytest.raises(SystemExit):
        application.build_parser().parse_args(["--port", "eighty"])


# ---------------------------------------------------------------------- #
# Start
# ---------------------------------------------------------------------- #
def test_the_frontend_starts_its_web_server(
    started: dict[str, Recorder], config_path: Path, tmp_path: Path
) -> None:
    """The web server is started with the options of the command line."""
    images = tmp_path / "images"
    images.mkdir()

    code = application.main(
        [
            "--config",
            str(config_path),
            "--images",
            str(images),
            "--host",
            "0.0.0.0",
            "--port",
            "9000",
            "--no-browser",
        ]
    )

    assert code == 0
    assert started["static"].calls == [((IMAGES_URL_PREFIX, str(images)), {})]
    [(_, options)] = started["run"].calls
    assert options["host"] == "0.0.0.0"
    assert options["port"] == 9000
    assert options["show"] is False
    assert options["reload"] is False
    assert options["title"] == application.state().site_name
    assert options["favicon"] == (application.state().site_icon_file or "🎲")


def test_the_configured_icon_is_used_as_favicon(
    started: dict[str, Recorder],
    config_path: Path,
    settings_config_path: Path,
    tmp_path: Path,
) -> None:
    """The icon selected in the settings is served as the favicon."""
    settings_config_path.write_text(
        json.dumps({"site_icon": "presets/star.svg"}), encoding="utf-8"
    )
    images = tmp_path / "images"
    presets = images / "site-icons" / "presets"
    presets.mkdir(parents=True)
    (presets / "star.svg").write_text("<svg/>", encoding="utf-8")

    code = application.main(
        ["--config", str(config_path), "--images", str(images), "--no-browser"]
    )

    assert code == 0
    [(_, options)] = started["run"].calls
    assert options["favicon"] == presets / "star.svg"


def test_a_missing_images_directory_is_reported(
    started: dict[str, Recorder],
    config_path: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The frontend still starts when its images cannot be published."""
    missing = tmp_path / "missing"

    with caplog.at_level(logging.WARNING, logger=application.__name__):
        code = application.main(
            ["--config", str(config_path), "--images", str(missing)]
        )

    assert code == 0
    assert started["static"].calls == []
    assert len(started["run"].calls) == 1
    assert str(missing) in caplog.text
    [(_, options)] = started["run"].calls
    assert options["show"] is True


def test_a_broken_configuration_prevents_the_start(
    started: dict[str, Recorder], config_path: Path
) -> None:
    """A configuration file that cannot be read stops the frontend."""
    config_path.write_text("{ not json", encoding="utf-8")

    code = application.main(["--config", str(config_path)])

    assert code == 1
    assert started["run"].calls == []


def test_the_frontend_reconnects_to_the_last_server(
    started: dict[str, Recorder],
    config_path: Path,
    running_server: ServerHandle,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The server stored in the configuration is reconnected on start."""
    config_path.write_text(
        json.dumps(
            {
                "version": 1,
                "server": {
                    "host": running_server.host,
                    "port": running_server.port,
                },
            }
        ),
        encoding="utf-8",
    )

    try:
        with caplog.at_level(logging.INFO, logger=application.__name__):
            code = application.main(["--config", str(config_path)])

        assert code == 0
        assert application.state().is_connected is True
        assert "Reconnected" in caplog.text
        application.state().login(ADMIN_USERNAME, ADMIN_PASSWORD)
        assert application.state().username == ADMIN_USERNAME
    finally:
        _close_shared_state()


def test_an_unreachable_last_server_does_not_prevent_the_start(
    started: dict[str, Recorder], config_path: Path
) -> None:
    """A stored server that does not answer leaves the frontend disconnected."""
    config_path.write_text(
        json.dumps({"version": 1, "server": {"host": "127.0.0.1", "port": 1}}),
        encoding="utf-8",
    )

    code = application.main(["--config", str(config_path)])

    assert code == 0
    assert application.state().is_connected is False
    assert len(started["run"].calls) == 1
