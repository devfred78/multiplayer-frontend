"""Graphical layer of multiplayer-frontend, built with NiceGUI.

The window is divided into the four areas described by the specifications:
the server information area at the top left, the menu area on the left, the
connection area at the top right and the main area filling the rest of the
window.

Each area is a class owning a NiceGUI container and able to redraw itself.
`multiplayer_frontend.ui.layout.PageView` assembles them and redraws the
areas that a user action or a server notification made obsolete.
"""

from .layout import PageView

__all__ = ["PageView"]
