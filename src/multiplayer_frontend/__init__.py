"""Web interface to a server built with the multiplayer library.

multiplayer-frontend offers players a browser-accessible interface to a
server of the [multiplayer](https://github.com/devfred78/multiplayer)
library: it discovers servers on the local network, connects to one of them,
authenticates users, and lets them browse the groups and the games published
by the server, create new ones and administer the server.

The package is organised in two layers. The modules `config`, `i18n`,
`assets`, `models`, `session`, `viewmodel` and `state` hold every rule and
every exchange with the server, without depending on any graphical toolkit.
The `ui` subpackage draws the four areas of the window on top of them.
"""

from .constants import (
    AccessLevel,
    GameAction,
    GameColor,
    GameState,
    MainAreaMode,
    ParticipationRole,
    ServerAction,
    UserRole,
)
from .exceptions import (
    ConfigurationError,
    FrontendError,
    ServerCommunicationError,
)

__version__ = "1.0.0"

__all__ = [
    "AccessLevel",
    "ConfigurationError",
    "FrontendError",
    "GameAction",
    "GameColor",
    "GameState",
    "MainAreaMode",
    "ParticipationRole",
    "ServerAction",
    "ServerCommunicationError",
    "UserRole",
    "__version__",
]
