# Multiplayer Frontend

Web interface to access a server created by the `multiplayer` library.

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

