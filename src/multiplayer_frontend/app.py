"""Entry point of multiplayer-frontend.

This module assembles the application: it reads the characteristics stored in
the configuration files, publishes the images directory, declares the single page of
the interface and starts the embedded web server hosting it.

The frontend is a single-user application talking to one multiplayer server,
so the whole state is shared by every browser tab showing the interface.
"""

import argparse
import logging
from pathlib import Path

from nicegui import app, ui

from .assets import AssetLibrary
from .config import FrontendConfig
from .constants import (
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
    IMAGES_URL_PREFIX,
    images_directory,
)
from .exceptions import FrontendError
from .i18n import Translator
from .state import ApplicationState
from .ui import PageView

logger = logging.getLogger(__name__)

# State shared by every browser session showing the interface.
_state: ApplicationState | None = None


def build_state(
    config_path: Path | None = None,
    images_path: Path | None = None,
    *,
    settings_path: Path | None = None,
    data_path: Path | None = None,
) -> ApplicationState:
    """Builds the state of the application.

    Args:
        config_path (Path | None): The path of the server configuration file.
            When `None`, the default location is used. Defaults to `None`.
        images_path (Path | None): The images directory. When `None`, the
            default directory is used. Defaults to `None`.
        settings_path (Path | None): The path of the preferences file. When
            `None`, it is derived from `config_path`. Defaults to `None`.
        data_path (Path | None): The path of the user data file. When `None`,
            it is derived from `config_path`. Defaults to `None`.

    Returns:
        ApplicationState: The state of the application, already holding the
        stored characteristics and the localised texts.

    Raises:
        ConfigurationError: If the stored characteristics or the English
            language catalogue cannot be loaded.
    """
    config = FrontendConfig(
        config_path, settings_path=settings_path, data_path=data_path
    )
    translator = Translator(config.language)
    available = translator.available_languages
    if available and set(available) != set(config.available_languages):
        config.available_languages = available
    return ApplicationState(
        config=config,
        translator=translator,
        assets=AssetLibrary(images_path),
    )


def state() -> ApplicationState:
    """Returns the state shared by every browser session.

    Returns:
        ApplicationState: The state of the application, built on first use.

    Raises:
        ConfigurationError: If the state cannot be built.
    """
    global _state
    if _state is None:
        _state = build_state()
    return _state


@ui.page("/")
def index() -> None:
    """Draws the single page of the interface.

    Raises:
        ConfigurationError: If the state of the application cannot be built.
    """
    shared = state()
    ui.page_title(shared.translate("app.title"))
    PageView(shared)


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser of the frontend.

    Returns:
        argparse.ArgumentParser: The configured parser.
    """
    parser = argparse.ArgumentParser(
        description="Web interface to a server of the multiplayer library."
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_UI_HOST,
        help=f"address the interface listens on (default: {DEFAULT_UI_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_UI_PORT,
        help=f"TCP port of the interface (default: {DEFAULT_UI_PORT})",
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="path of the server configuration file, formerly frontend.json "
        "(default: in the current directory)",
    )
    parser.add_argument(
        "--settings-config",
        type=Path,
        help="path of the local preferences file (default: next to --config)",
    )
    parser.add_argument(
        "--data-config",
        type=Path,
        help="path of the accounts, groups and games file (default: next to --config)",
    )
    parser.add_argument(
        "--images",
        type=Path,
        help="path of the images directory (default: the images directory of "
        "the project)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="do not open a browser window on start",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="level of the messages written to the console (default: INFO)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Starts the frontend.

    Args:
        argv (list[str] | None): The command-line arguments. When `None`, the
            arguments of the process are used. Defaults to `None`.

    Returns:
        int: `0` when the frontend stopped normally, and `1` when it could not
        start.
    """
    global _state
    parser = build_parser()
    arguments = parser.parse_args(argv)
    logging.basicConfig(
        level=arguments.log_level.upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    try:
        _state = build_state(
            arguments.config,
            arguments.images,
            settings_path=arguments.settings_config,
            data_path=arguments.data_config,
        )
    except FrontendError:
        logger.exception("The frontend cannot start.")
        return 1

    directory = arguments.images or images_directory()
    if directory.is_dir():
        app.add_static_files(IMAGES_URL_PREFIX, str(directory))
    else:
        logger.warning("The images directory '%s' does not exist.", directory)

    if _state.reconnect_last_server():
        logger.info(
            "Reconnected to the multiplayer server %s:%s.",
            _state.session.host,
            _state.session.port,
        )

    ui.run(
        host=arguments.host,
        port=arguments.port,
        title=_state.translate("app.title"),
        show=not arguments.no_browser,
        reload=False,
        favicon="🎲",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
