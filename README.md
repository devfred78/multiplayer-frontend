# Multiplayer Frontend

Web interface to access a server created by the [`multiplayer`](https://github.com/devfred78/multiplayer) library (version 3.0 or newer, see the [releases](https://github.com/devfred78/multiplayer/releases)).

## About

`multiplayer-frontend` is a lightweight, self-hostable web application for the
[`multiplayer`](https://github.com/devfred78/multiplayer) server. It embeds its
own web server, so nothing else than a browser is needed on the client side:
Python, the library and a few configuration files are enough to offer a complete
interface to a game server.

The frontend is a **single-user** application talking to **one** multiplayer
server at a time. Its whole state is shared by every browser tab showing the
interface: changes made in one tab are immediately visible in the others. It is
not designed to expose a multiplayer server to several distinct users: the
accounts it manages are the accounts of the game server itself.

Unlike a classic web application, no database and no user session are involved.
The interface talks to the server through the `multiplayer` client protocol and
keeps its own preferences and local data in three small JSON files (see
[Configuration files](#configuration-files)).

## Features

- **Connection to a server**: manual address, TCP port, TLS 1.3, password and
  display name, or discovery of servers on the local network by multicast. The
  last server is reconnected automatically on start-up.
- **Home screen**: groups and games of the server, their state and capacity,
  participation roles, and the actions available for each game (start, stop,
  join, leave, configure, etc.). Games created by the local user are framed in
  gold.
- **Administration**: management of server accounts and roles, groups, games
  and server settings, with the menus adapted to the access level of the
  connected user.
- **Templates**: creation of players and games from the templates offered by
  the server, when it supports them.
- **Avatars**: automatic generation of an avatar, or upload of an image with
  interactive cropping. Uploaded images are stored with the other images of the
  frontend.
- **Internationalisation**: the interface is available in English and French;
  the selected language is stored as a local preference.
- **Embedded web server**: the interface is served by NiceGUI on a configurable
  host and port, and can also be deployed as a Docker image.

## Running locally

Python 3.14 or newer is required, together with the `multiplayer` library. With
[uv](https://docs.astral.sh/uv/) installed:

```sh
uv sync
uv run multiplayer-frontend --no-browser
```

The interface is then available at `http://127.0.0.1:8080/`. Useful options are
`--host`, `--port`, `--config`, `--settings-config`, `--data-config`, `--images`
and `--log-level` (run `multiplayer-frontend --help` for the full list). By
default the configuration files and the images directory are located in the
current directory and in the project directory respectively.

Development checks are run with `uv run pytest`, `uv run mypy src` and
`uv run ruff check .`.

## Docker

A container image is published to `ghcr.io/devfred78/multiplayer-frontend` on
every release. It is built against the latest published release of the
`multiplayer` library (a specific tag can be requested with the
`multiplayer_ref` input when running the Docker workflow manually). The
frontend listens on port 8080 inside the container and connects to a
**separate** multiplayer server; `127.0.0.1` therefore never designates the
game server from inside the container.

```sh
docker run --detach --name multiplayer-frontend \
  --publish 8080:8080 \
  --volume multiplayer-frontend-data:/data \
  --env SERVER_HOST=192.168.1.42 \
  --env SERVER_PORT=65432 \
  ghcr.io/devfred78/multiplayer-frontend:latest
```

The frontend is then available at `http://<docker-host>:8080/`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SERVER_HOST` | *(none)* | Address of the external multiplayer server |
| `SERVER_PORT` | *(none)* | TCP port of that server |
| `SERVER_USE_TLS` | *(none)* | `true`/`false`, enables TLS 1.3 |
| `SERVER_PASSWORD` | *(none)* | Server password (empty value clears a stored one) |
| `SERVER_NAME` | *(none)* | Display name of the server |
| `SERVER_CA_FILE` | *(none)* | Path of a mounted CA certificate for private PKIs |
| `UI_PORT` | `8080` | Port the embedded web server listens on |
| `LOG_LEVEL` | `INFO` | Console log level |

Only the variables that are set are written to the server file; the other
files are left untouched. When no server variable is provided, the server can
still be selected from the interface itself. Server discovery uses multicast
and is generally not reliable from a container: prefer an explicit
`SERVER_HOST`.

### Configuration files

The frontend persists its data in three JSON files under `/data`:

| File | Content |
| --- | --- |
| `frontend-server.json` | Connection to the multiplayer server |
| `frontend-settings.json` | Language and other local preferences |
| `frontend-data.json` | Accounts, groups and games |

A former single `frontend.json` is detected at start-up, split into these
three files and archived as `frontend.json.migrated-<timestamp>`. Their paths
can be overridden individually with `MULTIPLAYER_FRONTEND_SERVER_CONFIG`,
`MULTIPLAYER_FRONTEND_SETTINGS_CONFIG` and `MULTIPLAYER_FRONTEND_DATA_CONFIG`.
Keep the whole `/data` directory between updates: it also holds the images,
including uploaded avatars.

To build the image locally against a specific `multiplayer` version (the
Dockerfile default is used when the argument is omitted):

```sh
docker build --build-arg MULTIPLAYER_REF=v3.0.1 -t multiplayer-frontend .
```

Detailed English installation guides for Synology NAS are available in
`public-doc/`: `docker-synology-dsm7.1.md` (DSM 7.1, Docker package) and
`docker-synology-dsm7.2.md` (DSM 7.2, Container Manager).

## Credits

This project builds on the work of the following libraries and their authors:

- [`multiplayer`](https://github.com/devfred78/multiplayer) — by devfred78:
  the client library and protocol used to communicate with the game server.
- [NiceGUI](https://github.com/zauberzeug/nicegui) — created and maintained by
  Rodja Trappe and Falko Schindler at Zauberzeug: the Python framework behind
  the embedded web interface. NiceGUI itself builds on
  [Vue.js](https://vuejs.org/) (Evan You and the Vue team),
  [Quasar](https://quasar.dev/) (Razvan Stoica and contributors) and
  [Tailwind CSS](https://tailwindcss.com/) (Adam Wathan and contributors).
- [Pillow](https://github.com/python-pillow/Pillow) — the friendly fork by
  Jeffrey "Alex" Clark and contributors of the original Python Imaging Library
  by Fredrik Lundh: image handling, in particular avatar generation and
  cropping of uploaded images.

Thanks also to the contributors of the development tools used in this
repository: [pytest](https://github.com/pytest-dev/pytest),
[mypy](https://github.com/python/mypy) and [ruff](https://github.com/astral-sh/ruff).

## AI assistance

This project was developed with the help of artificial intelligence (Claude),
which assisted with writing code, documentation and tests. The design,
decisions and final validation remain the responsibility of the author.
