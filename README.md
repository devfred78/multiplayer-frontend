# Multiplayer Frontend

Web interface to access a server created by the `multiplayer` library.

## Docker

A container image is published to `ghcr.io/devfred78/multiplayer-frontend` on
every release. The frontend listens on port 8080 inside the container and
connects to a **separate** multiplayer server; `127.0.0.1` therefore never
designates the game server from inside the container.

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

Only the variables that are set are written to `frontend.json`; all other
preferences are preserved. `/data` stores `frontend.json` and the images
directory (including uploaded avatars), so it must be kept between updates.
When no server variable is provided, the server can still be selected from the
interface itself. Server discovery uses multicast and is generally not
reliable from a container: prefer an explicit `SERVER_HOST`.

To build the image locally:

```sh
docker build --build-arg MULTIPLAYER_REF=v3.0.1 -t multiplayer-frontend .
```

