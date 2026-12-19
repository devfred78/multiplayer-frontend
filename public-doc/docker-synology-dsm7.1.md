# Installing `multiplayer-frontend` on a Synology NAS (DSM 7.1)

This document describes **every step**, from installation to first use, needed
to run the frontend in a Docker container on a Synology NAS running **DSM 7.1**
with the **Docker** package (not "Container Manager", which only exists from
DSM 7.2 onwards).

The Docker package in DSM 7.1 has **Container**, **Image**, **Registry** and
**Settings** tabs, but **no "Project" tab**: it cannot read
`docker-compose.yml` files. The container must therefore be deployed either
with the graphical "Create container" wizard or from the command line with
`docker run`. Both methods are described below.

> For a NAS running **DSM 7.2 or later**, use `docker-synology-dsm7.2.md`:
> the Container Manager package supports Docker Compose projects, which makes
> updates simpler.

---

## 1. How it works

The container holds **only the frontend** (the NiceGUI web interface). The
`multiplayer` game server runs **elsewhere**: on another machine on the local
network, on the NAS itself outside this container, or on a remote server.

```
  Browser ──HTTP/WebSocket──> Synology NAS:8088 ──> frontend container:8080
                                                       │
                                                       │ TCP (e.g. 65432)
                                                       ▼
                                                multiplayer server
                                                (another machine)
```

Two points are essential and explain most connection problems:

1. **`127.0.0.1` inside the container means the container itself**, not the NAS
   or the game server. Always provide a reachable address (the server's IP, a
   DNS name, or `host.docker.internal` with the setup described in § 8.2).
2. **Automatic server discovery over multicast does not work reliably from a
   container** (multicast traffic does not cross the Docker bridge by default).
   The recommended method is to provide the address and port explicitly with
   the `SERVER_HOST` and `SERVER_PORT` variables. The interface also lets you
   enter a server manually.

Data stored in the container's `/data` volume:

| Path in the container | Content |
| --- | --- |
| `/data/frontend-server.json` | connection to the multiplayer server (host, port, TLS, password) |
| `/data/frontend-settings.json` | available languages, index of the server profiles |
| `/data/frontend-data.json` | accounts, groups, games, chosen avatars and illustrations |
| `/data/profiles/` | one directory per other server used (its connection, accounts, groups and games) |
| `/data/images/` | illustrations, default avatars and uploaded avatars (`images/avatars/users/`) |

A former single `/data/frontend.json` file is detected on first start: its
content is distributed into the three files above, and the original is kept as
`frontend.json.migrated-<timestamp>`. No data is deleted. These files must be
stored on the NAS (not in the container's writable layer), otherwise they are
lost whenever the image is updated.

---

## 2. Prerequisites

- A Synology NAS running **DSM 7.1** with an administrator account.
- The **Docker** package installed from the **Package Center**. It is simply
  named "Docker" and does not support Compose projects.
- A working `multiplayer` server, with:
  - its IP address or DNS name (e.g. `192.168.1.42`);
  - its TCP port (the library default is `65432`);
  - its optional password and, if TLS is enabled, the CA certificate.
- A free port on the NAS for the web interface: **8088** is used in this
  example (the container itself listens on 8080). Check that no other service
  uses that port.
- (Strongly recommended) SSH enabled: on DSM 7.1, some operations (logging in
  to a private registry, cleanly updating an image, troubleshooting) are much
  easier from the command line.

---

## 3. Preparing the NAS

### 3.1 Enable SSH

1. **Control Panel** → **Terminal & SNMP** → **Terminal** tab.
2. Check **Enable SSH service**.
3. Apply.

From a computer:

- Windows: open **PuTTY** or PowerShell and connect to the NAS over SSH;
- macOS / Linux: `ssh administrator@192.168.1.10`.

Then switch to root (the administrator password is requested):

```sh
sudo -i
```

All `docker` commands below are run as root over SSH.

### 3.2 Create the folder structure

In **Control Panel** → **Shared Folder**, create (or reuse) a shared folder,
for example `docker`. Then create the tree over SSH:

```sh
mkdir -p /volume1/docker/multiplayer-frontend/data
```

Replace `volume1` with your actual volume number if needed (visible in
**Storage & Space**).

Expected result:

```
/volume1/docker/multiplayer-frontend/
└── data/       ← persistent frontend data
```

Unlike the DSM 7.2 guide, no `docker-compose.yml` is required: the Docker
package in DSM 7.1 cannot read that format.

### 3.3 Write permissions on the `data` folder

The image runs as the internal user **uid 1000 / gid 1000**. The `data` folder
must belong to that user, otherwise the frontend cannot write its
configuration files or uploaded avatars:

```sh
sudo chown -R 1000:1000 /volume1/docker/multiplayer-frontend/data
sudo chmod -R 775 /volume1/docker/multiplayer-frontend/data
```

Check:

```sh
ls -ld /volume1/docker/multiplayer-frontend/data
# should show: drwxrwxr-x  ... 1000 1000 ... data
```

**Alternative.** If you prefer to run the container as an existing Synology
user, get its uid/gid:

```sh
id your_user
# uid=1026(your_user) gid=100(users) ...
```

Then add `--user 1026:100` to the `docker run` command (§ 6), or enter that
identity in the wizard if it offers the field, and replace the `chown` above
with `chown -R 1026:100 .../data`.

> **Secrets warning.** The server password is stored in plain text in
> `/data/frontend-server.json`. Restrict the shared folder permissions to the
> accounts that need access and do not share it publicly.

---

## 4. Getting the image from GitHub Container Registry

The published image is:

```
ghcr.io/devfred78/multiplayer-frontend:latest
```

Pinned versions also exist (for example `:1.0.0`, `:1.0`, `:sha-abcdef0`).

### 4.1 Simplest case: public image

No authentication is needed. Two options:

- **Over SSH (recommended)**:

  ```sh
  sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
  ```

- **In the Docker interface**: open the **Image** tab, click **Download** (or
  **Search**), enter `ghcr.io/devfred78/multiplayer-frontend:latest` and start
  the download. Depending on the package version, registry search may not find
  GitHub repositories: in that case use SSH.

Once present, the image appears in the **Image** tab and can be selected when
creating the container.

### 4.2 If the GHCR package is private

Create a GitHub **personal access token**:

1. GitHub → **Settings** → **Developer settings** → **Personal access tokens**
   → **Tokens (classic)** → **Generate new token**.
2. Select only the **`read:packages`** scope, generate the token and copy it
   immediately.

Log the NAS Docker daemon in to the registry (the password is read from
standard input so the token is not kept in the shell history):

```sh
echo "ghp_XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX" | sudo docker login ghcr.io \
  --username YOUR_GITHUB_LOGIN --password-stdin
sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
```

> On DSM 7.1, the Docker package's **Registry** tab does not manage all third
> party registries: `docker login` over SSH is the most reliable method for
> GHCR. The authentication is kept by the daemon until the NAS is rebooted;
> to make it persistent, replay the command from a scheduled startup task.

---

## 5. Running the container with the Docker package (graphical interface)

This method uses the DSM 7.1 Docker wizard. The SSH method in § 6 is
equivalent and easier to automate.

### 5.1 Create the container

1. Open the **Docker** application, then the **Image** tab.
2. Select the downloaded image,
   `ghcr.io/devfred78/multiplayer-frontend:latest`, then click **Launch**.
   If the image does not appear, download it first as in § 4.1.

**Network**

3. In the network list, choose **bridge** and click **Next**.

   The `bridge` mode with port forwarding is the most suitable: only the
   chosen port is exposed on the NAS. The `host` mode gives the container
   direct visibility of the NAS network; use it only for a specific need.

**General settings**

4. In the **Container name** field, enter `multiplayer-frontend`.
5. Check **Enable automatic restart** so the frontend restarts after a NAS
   reboot or an unexpected stop.
6. Click **Next**.

**Port settings**

7. Add the following mapping:

   | NAS local port | Container port | Protocol | Purpose |
   | --- | --- | --- | --- |
   | `8088` | `8080` | TCP | Web interface (NiceGUI) |

   The local port is the one you open in the browser; the container port
   stays 8080, the port the frontend listens on inside the container. If the
   local port is already in use, choose another NAS port, for example
   `8089:8080`; browsers will then use `NAS_IP:8089`.

8. Click **Next**.

**Volume settings**

9. Add the following mapping:

   | NAS local folder | Container mount path | Access |
   | --- | --- | --- |
   | `/volume1/docker/multiplayer-frontend/data` | `/data` | Read/write |

   This folder holds the connection and preferences files, accounts, groups,
   games and uploaded avatars. It must be writable by the container user
   (§ 3.3). If the server uses TLS with a private CA, also mount the
   certificate read-only as described in § 7.3.

10. Click **Next**.

**Environment variables**

11. Add one row per variable (name and value, without quotes):

    | Name | Example value |
    | --- | --- |
    | `SERVER_HOST` | `192.168.1.42` |
    | `SERVER_PORT` | `65432` |
    | `SERVER_USE_TLS` | `false` |
    | `SERVER_NAME` | `Game server` |
    | `SERVER_PASSWORD` | *(empty when there is no password)* |
    | `UI_PORT` | `8080` |
    | `LOG_LEVEL` | `INFO` |
    | `TZ` | `Europe/Paris` |

    These variables are applied at every start by the image entrypoint; they
    only change the connection to the game server and leave the other files
    stored in `/data` untouched (§ 7.1).

12. Click **Next**.

**Custom command**

13. For a basic installation, **leave the Command field empty**. The image
    already has an entrypoint that prepares `/data`, applies the `SERVER_*`
    variables and starts the web server on port 8080:

    ```text
    /usr/local/bin/entrypoint.sh
    ```

    > Depending on the DSM 7.1 interface version, the **Command** field may
    > replace the entrypoint rather than just the default command. If the
    > container starts with a "file not found" type error, prefix the line
    > with `/usr/local/bin/entrypoint.sh`.

14. Click **Next**.

**Finalisation**

15. Check the summary: `bridge` network, name `multiplayer-frontend`,
    automatic restart enabled, ports and volumes matching the tables above,
    and the environment variables.
16. Check **Run this container when the wizard is finished**.
17. Click **Done**.

The `multiplayer-frontend` container should appear as **Running** in the
**Container** tab of the Docker application.

**Adapt these values:**

- `SERVER_HOST`: IP or DNS name of the game server (never `127.0.0.1`; see § 8);
- `SERVER_PORT`: the server's actual TCP port;
- `SERVER_PASSWORD`: the server password, or an empty row;
- `8088`: the port exposed on the LAN. If it is already taken, use another one
  (e.g. `8089`) and leave `8080` on the right;
- the `/volume1/...` path must match your actual volume and shared folder.

> **Difference from DSM 7.2:** the Docker package in DSM 7.1 has no Compose
> editor and no "project". To change an environment variable later, edit the
> container in the interface or recreate it (§ 10.3).

### 5.2 Check the start-up

In the **Container** tab:

- the `multiplayer-frontend` container should be **Running**;
- click **Details** → **Log** to read the start-up messages.

The health status is not displayed in the DSM 7.1 Docker interface; check it
over SSH with the command in § 10.2.

Then open in a browser:

```
http://192.168.1.10:8088/
```

where `192.168.1.10` is the NAS IP address. The interface should appear.

---

## 6. Running the container from the command line (recommended for reproducibility)

Since the Docker package in DSM 7.1 has no Compose projects, `docker run` is
the most reliable way to document and replay a deployment.

```sh
sudo docker run --detach \
  --name multiplayer-frontend \
  --restart unless-stopped \
  --publish 8088:8080 \
  --env SERVER_HOST="192.168.1.42" \
  --env SERVER_PORT="65432" \
  --env SERVER_USE_TLS="false" \
  --env SERVER_NAME="Game server" \
  --env SERVER_PASSWORD="" \
  --env UI_PORT="8080" \
  --env LOG_LEVEL="INFO" \
  --env TZ="Europe/Paris" \
  --volume /volume1/docker/multiplayer-frontend/data:/data \
  ghcr.io/devfred78/multiplayer-frontend:latest
```

**Tip.** Save this command in
`/volume1/docker/multiplayer-frontend/run.sh` and make it executable
(`chmod +x`). You can then recreate the container after an update without
retyping every setting.

Useful commands:

```sh
sudo docker ps --filter name=multiplayer-frontend
sudo docker logs --tail 100 --follow multiplayer-frontend
sudo docker inspect --format '{{.State.Health.Status}}' multiplayer-frontend
```

---

## 7. Detailed configuration

### 7.1 Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SERVER_HOST` | *(none)* | IP address or DNS name of the external multiplayer server |
| `SERVER_PORT` | *(none)* | TCP port of the server (must be an integer) |
| `SERVER_USE_TLS` | *(none)* | `true` / `false` (also `1/0`, `yes/no`, `on/off`) |
| `SERVER_PASSWORD` | *(none)* | Server password; an **explicitly empty value clears** a stored password |
| `SERVER_NAME` | *(none)* | Display name of the server in the interface |
| `SERVER_CA_FILE` | *(none)* | Path of a mounted CA certificate (see § 7.3) |
| `UI_PORT` | `8080` | Port the embedded web server listens on **inside the container** |
| `LOG_LEVEL` | `INFO` | Console log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `MULTIPLAYER_FRONTEND_SERVER_CONFIG` | `/data/frontend-server.json` | Path of the connection file |
| `MULTIPLAYER_FRONTEND_SETTINGS_CONFIG` | `/data/frontend-settings.json` | Path of the preferences file |
| `MULTIPLAYER_FRONTEND_DATA_CONFIG` | `/data/frontend-data.json` | Path of the user data file |
| `TZ` | *(none)* | Time zone, e.g. `Europe/Paris` |

Important points:

- **Only variables that are actually set are applied.** The other files
  (preferences, accounts, groups, created games) are preserved. If no `SERVER_*`
  variable is provided, the server can still be selected from the web
  interface.
- Variables are applied on **every start**. To change the server, edit the
  value in the wizard (**Container** → select the container → **Edit**) and
  restart it, or recreate the container with the `docker run` command in § 6.
- The interface itself can also change the server, and remembers every server
  used: each one has its own profile (connection, accounts, groups, games,
  avatars), found again when that server is chosen. The choice is written to
  `/data/frontend-server.json` (first profile) or to `/data/profiles/<id>/` and
  reused at the next start **unless a `SERVER_*` variable is defined**, which
  takes precedence: the start-up then goes back to the server of the
  `SERVER_*` variables, applied to the first profile. To use several servers
  from the interface, leave `SERVER_HOST` and `SERVER_PORT` undefined.
- If an old `/data/frontend.json` exists, it is converted automatically on the
  first start: only missing files are created from it, then the original is
  archived. An interrupted conversion resumes without data loss.

### 7.2 The three configuration files

They are created automatically on first launch. You can inspect and edit them
under:

```
/volume1/docker/multiplayer-frontend/data/frontend-server.json
/volume1/docker/multiplayer-frontend/data/frontend-settings.json
/volume1/docker/multiplayer-frontend/data/frontend-data.json
```

Structure of the connection file:

```json
{
  "version": 1,
  "server": {
    "host": "192.168.1.42",
    "port": 65432,
    "use_tls": false,
    "name": "Game server",
    "password": null
  }
}
```

`frontend-server.json` also holds the preferences of the server: `language`,
`site_name`, `site_icon` and `max_avatar_file_size`. `frontend-settings.json`
contains `version` and `available_languages`. `frontend-data.json` contains `version`,
`accounts`, `groups` and `games`.

The first server used keeps these three files. Each other server has its own
`/data/profiles/<id>/` directory, holding a `frontend-server.json` and a
`frontend-data.json` of the same structure, so these preferences are
independent for each server. `frontend-settings.json` is shared
by all the servers and also holds the index of the profiles (`profiles` and
`active_profile` keys): do not delete it without the `profiles/` directory.

> Edit these files **with the container stopped**: the application rewrites
> them on every change (language, avatar, etc.). Editing them while the
> frontend is running risks having your changes overwritten.

### 7.3 TLS and a private certificate authority

If the multiplayer server uses TLS 1.3 with a self-signed certificate or one
issued by a private CA:

1. Copy the CA certificate to the NAS, for example
   `/volume1/docker/multiplayer-frontend/ca.pem`.
2. Add a read-only mount and the matching variable to the `docker run`
   command:

   ```sh
   sudo docker run --detach \
     --name multiplayer-frontend \
     --restart unless-stopped \
     --publish 8088:8080 \
     --env SERVER_HOST="192.168.1.42" \
     --env SERVER_PORT="65432" \
     --env SERVER_USE_TLS="true" \
     --env SERVER_CA_FILE="/certs/ca.pem" \
     --volume /volume1/docker/multiplayer-frontend/data:/data \
     --volume /volume1/docker/multiplayer-frontend/ca.pem:/certs/ca.pem:ro \
     ghcr.io/devfred78/multiplayer-frontend:latest
   ```

3. Recreate the container. The entrypoint exports `SSL_CERT_FILE` to that
   path, so Python can validate the certificate without rebuilding the image
   or running the container as root.

In the wizard, add the same mount under **Volume links**
(`/volume1/docker/multiplayer-frontend/ca.pem` → `/certs/ca.pem`, read-only if
the option is offered) and the `SERVER_CA_FILE` variable.

### 7.4 External access: reverse proxy (optional)

To access the interface through a domain name:

1. **Control Panel** → **Login Portal** → **Advanced** → **Reverse Proxy** →
   **Create**.
2. Source: `https://game.example.com`, port `443`, protocol `HTTPS`.
3. Destination: `http://localhost`, port `8088`, protocol `HTTP`.
4. Make sure the WebSocket headers (`Upgrade`, `Connection`) are forwarded. If
   the page is blank behind the proxy, first test direct access at
   `http://NAS_IP:8088/` to isolate the problem.
5. Open the chosen port on the NAS firewall if needed (§ 8.3).

---

## 8. Connecting to the multiplayer server: concrete cases

### 8.1 Server on another machine on the LAN (typical case)

Use its LAN IP, for example:

```
SERVER_HOST=192.168.1.42
SERVER_PORT=65432
```

The container uses Docker's "bridge" network and can reach that address with
no extra configuration. Check from the NAS:

```sh
nc -zv 192.168.1.42 65432
```

(`nc` may not be installed; `telnet 192.168.1.42 65432` or a test from the
server itself works too.)

### 8.2 Server on the NAS itself, outside the container

`127.0.0.1` will not work: use the NAS LAN IP, which is reachable from the
container. Two solutions:

**Solution A (recommended): the NAS IP**

```
SERVER_HOST=192.168.1.10   # NAS LAN IP
SERVER_PORT=65432
```

**Solution B: `host.docker.internal`**

Add these options to the `docker run` command:

```sh
--add-host host.docker.internal:host-gateway \
--env SERVER_HOST="host.docker.internal" \
--env SERVER_PORT="65432"
```

Depending on the Docker engine shipped with DSM 7.1, `host-gateway` may not be
recognised. If in doubt, use solution A.

**If the server is in another container**, see § 8.5 (both containers on the
same NAS): put both containers on the same Docker network (option
`--network <name>`) and use the container name as `SERVER_HOST`.

### 8.3 Firewall and ports

- **Inbound**: allow the chosen access port (8088 in this example) from the
  networks that need the interface. Control Panel → **Security** →
  **Firewall**.
- **Outbound**: allow TCP to the game server port if restrictive rules are in
  place.
- If DSM and the server are on the same machine, traffic leaves the container
  for the NAS LAN IP: an overly strict firewall rule can block it.

### 8.4 Automatic discovery

The frontend can search for servers over multicast UDP, but on a NAS this is
unreliable (the Docker bridge does not propagate multicast). Proceed as
follows:

- always provide `SERVER_HOST` and `SERVER_PORT`;
- if no server is configured, connect manually with the interface form: enter
  the host, port, tick TLS if needed, then validate;
- the choice is stored in `/data/frontend-server.json` and tried again
  automatically at the next start.

### 8.5 Both containers on the same NAS

The `multiplayer` server and the frontend run in two separate containers on the
same NAS. `127.0.0.1` means the frontend container itself and
`host.docker.internal` means the NAS: neither can reach the server. Two
solutions are possible.

**Solution A (recommended): a shared Docker network**

Put both containers on a dedicated Docker network: Docker's embedded DNS then
resolves the server container's name, and the traffic stays inside the NAS (no
LAN IP or firewall rule involved). The default Docker bridge does not resolve
container names, so a user-defined network is required.

Over SSH, as in § 6 (the DSM 7.1 Docker package cannot create such a network
from the graphical wizard):

```sh
# Once only
sudo docker network create multiplayer-net

# Add --network multiplayer-net and --name multiplayer to the command that
# creates the server container (recreate it if it already exists).

# Then recreate the frontend on the same network:
sudo docker stop multiplayer-frontend && sudo docker rm multiplayer-frontend

sudo docker run --detach \
  --name multiplayer-frontend \
  --restart unless-stopped \
  --network multiplayer-net \
  --publish 8088:8080 \
  --env SERVER_HOST="multiplayer" \
  --env SERVER_PORT="65432" \
  --env SERVER_USE_TLS="false" \
  --env SERVER_NAME="Game server" \
  --env SERVER_PASSWORD="" \
  --env UI_PORT="8080" \
  --env LOG_LEVEL="INFO" \
  --env TZ="Europe/Paris" \
  --volume /volume1/docker/multiplayer-frontend/data:/data \
  ghcr.io/devfred78/multiplayer-frontend:latest
```

- `SERVER_HOST`: the server container's name (`multiplayer`). Add
  `--network-alias multiplayer` to the server's `docker run` if you prefer a
  stable alias independent of the container name.
- `SERVER_PORT`: the port the server listens on **inside its container**
  (65432 by default), even if a different port is published on the host.
- Save the frontend command in `/volume1/docker/multiplayer-frontend/run.sh`
  (§ 6): `SERVER_*` variables are reapplied on every start, so changing
  `SERVER_HOST` requires recreating the container.

**Solution B (no need to recreate the server): the NAS LAN IP**

If the `multiplayer` container already publishes its TCP port on the NAS (for
example `--publish 65432:65432`), the default Docker bridge is enough:

```
SERVER_HOST=192.168.1.10   # NAS LAN IP
SERVER_PORT=65432          # port published on the NAS
```

The traffic then leaves the frontend container for the NAS LAN IP and enters
the server's published port: it therefore depends on outbound firewall rules
(§ 8.3). Solution A avoids this detour.

| Setup | `SERVER_HOST` |
| --- | --- |
| Shared Docker network (recommended) | `multiplayer` (server container name or alias) |
| Server port published on the NAS, default bridge | `192.168.1.10` (NAS LAN IP) |
| Do not use | `127.0.0.1`, `host.docker.internal` |

Verification (in both cases):

```sh
sudo docker logs --tail 50 --follow multiplayer-frontend
sudo docker inspect --format '{{.State.Health.Status}}' multiplayer-frontend
```

The log should contain a line such as
`Reconnected to the multiplayer server multiplayer:65432.` (or
`192.168.1.10:65432.` with solution B).

---

## 9. First use

1. Open `http://NAS_IP:8088/`.
2. If automatic connection succeeded, the server's groups and games appear.
   The container log contains a line such as
   `Reconnected to the multiplayer server 192.168.1.42:65432.`
3. Otherwise, use the connection form in the interface: host, port, TLS and
   optional password.
4. Choose the language (`fr` is available), log in with an account or create
   one from the interface (depending on the rights granted by the server).
5. Check that avatars and illustrations are displayed: this confirms that
   `/data/images` is correctly mounted and writable.

The application is **single-user**: all browser windows share the same state.
Running several container replicas is neither useful nor desirable.

---

## 10. Routine maintenance

### 10.1 Viewing logs

Interface: **Docker** package → **Container** → `multiplayer-frontend` →
**Log**.

SSH:

```sh
sudo docker logs --tail 100 --follow multiplayer-frontend
```

### 10.2 Health status

The container has an internal HTTP healthcheck (port `8080`). Check it with:

```sh
sudo docker inspect --format '{{.State.Health.Status}}' multiplayer-frontend
# healthy / starting / unhealthy
```

### 10.3 Updating the image

1. Back up `/data` (§ 10.5).
2. Stop and remove the container:

   ```sh
   sudo docker stop multiplayer-frontend
   sudo docker rm multiplayer-frontend
   ```

3. Download the new image:

   ```sh
   sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
   ```

4. Recreate the container with the command in § 6 (or the wizard). A simple
   "restart" would keep the old image.

   ```sh
   /volume1/docker/multiplayer-frontend/run.sh
   ```

5. Check the log and HTTP access. Data in `/data` is preserved.

In the graphical interface: **Image** → select the image → **Update**, then
delete the old container and recreate it with the same configuration.

### 10.4 Automated update with the local helper script (Windows)

The repository provides a local Windows script that automates the SSH update
workflow (pull image, stop container, remove container, recreate it with the
same settings while keeping mounted NAS data folders).

Files:

- `scripts/update_nas_server.bat` — Windows launcher (runs the Python script
  through `uv`).
- `scripts/update_nas_server.py` — Python script that performs the SSH/Docker
  operations.
- `scripts/nas_config.example.json` — example private configuration file.
- `scripts/nas_config.json` — your real private configuration file (local
  only, ignored by git, **never commit/push it**).

#### Configuration

1. Copy the example file:

   ```powershell
   Copy-Item scripts\nas_config.example.json scripts\nas_config.json
   ```

2. Edit `scripts/nas_config.json` and fill in the real values:

   ```json
   {
     "host": "192.168.1.10",
     "ssh_port": 22,
     "username": "admin",
     "password": "YOUR_NAS_PASSWORD"
   }
   ```

   Fields:
   - `host`: Synology NAS URL/IP address (the script also accepts `url`).
   - `ssh_port`: SSH port (usually `22`).
   - `username`: Synology administrator account used for SSH/sudo.
   - `password`: password for that account. If left empty or set to the
     placeholder, the script prompts for it interactively.

#### Prerequisites

- Windows with [`uv`](https://docs.astral.sh/uv/) available on `PATH`.
- SSH access to the Synology NAS (see § 3.1).
- The NAS admin account must be able to run Docker commands with `sudo`.

#### Usage

From the repository root (or any directory):

```bat
scripts\update_nas_server.bat
```

Useful options (forwarded to the Python script):

```bat
scripts\update_nas_server.bat --yes
scripts\update_nas_server.bat --config C:\path\to\nas_config.json
scripts\update_nas_server.bat --config C:\path\to\nas_config.json --yes
```

- `--config <path>`: use a specific private config file. Default:
  `scripts/nas_config.json` next to the Python script.
- `--yes`: skip the confirmation prompt before applying the update.

#### What the automated update does

1. Loads the private local config (never committed).
2. Connects to the NAS over SSH.
3. Finds the most recently created Docker container (`docker ps -a --latest`).
4. Reads its configuration (`docker inspect`) to preserve name, image, ports,
   bind mounts/volumes, restart policy, environment variables and command.
5. Shows the planned actions and asks for confirmation (unless `--yes` is used).
6. Pulls the latest image.
7. Stops the old container.
8. Removes the old container (mounted NAS folders are **not** deleted).
9. Recreates and starts a new container with the same settings.
10. Displays the new container status.

This is the command-line equivalent of the manual update above, while keeping
the data stored in mounted NAS folders such as
`/volume1/docker/multiplayer-frontend/data`.

### 10.5 Backup and restore

Backup (schedule it with the Control Panel **Task Scheduler**, or run it
manually):

```sh
sudo tar czf /volume1/backup/multiplayer-frontend-$(date +%F).tar.gz \
  -C /volume1/docker/multiplayer-frontend data run.sh
```

Restore:

```sh
sudo docker stop multiplayer-frontend
sudo docker rm multiplayer-frontend
sudo rm -rf /volume1/docker/multiplayer-frontend/data
sudo tar xzf /volume1/backup/multiplayer-frontend-AAAA-MM-JJ.tar.gz \
  -C /volume1/docker/multiplayer-frontend
sudo chown -R 1000:1000 /volume1/docker/multiplayer-frontend/data
/volume1/docker/multiplayer-frontend/run.sh
```

### 10.6 Uninstalling

```sh
sudo docker stop multiplayer-frontend
sudo docker rm multiplayer-frontend
sudo docker rmi ghcr.io/devfred78/multiplayer-frontend:latest
```

The `data/` folder is not deleted: remove it manually only if you give up the
data permanently (local accounts, illustrations, avatars).

---

## 11. Troubleshooting

| Symptom | Likely cause | Solution |
| --- | --- | --- |
| "port is already allocated" on creation | NAS port 8088 is in use | Use another host port (e.g. `8089:8080`) and check with `sudo netstat -tlnp \| grep 8088` |
| Container stops immediately | Unreadable configuration file or invalid port | Read `docker logs`; fix or delete the affected file (a copy will be recreated) |
| Blank web page | WebSocket problem behind a proxy, or wrong port | Test direct access `http://NAS_IP:8088/` first; check that `Upgrade` and `Connection` headers are forwarded |
| "The stored server ... is not reachable" in the logs | Wrong host/port, server down, firewall | Check `SERVER_HOST`/`SERVER_PORT`, test TCP from the NAS, use the NAS LAN IP if the server is on the same machine |
| Cannot connect with `host.docker.internal` | `host-gateway` unsupported by the DSM 7.1 Docker engine | Use the NAS LAN IP (§ 8.2, solution A) |
| TLS / unknown certificate error | Self-signed certificate or private CA | Set `SERVER_USE_TLS="true"` and mount the CA with `SERVER_CA_FILE` (§ 7.3) |
| "permission denied" on a config file or avatars | `data` folder not owned by the container user | `sudo chown -R 1000:1000 .../data` (or add `--user 1026:100` to `docker run`) |
| Missing illustrations or avatars | Empty `data` volume or wrong mount path | Check the mount with `docker inspect`; restart: the entrypoint copies the default images if the folder is empty |
| Image download fails | Private GHCR package or expired token | Log in again with `docker login ghcr.io` and a PAT with `read:packages` (§ 4.2) |
| No server found in the discovery list | Multicast blocked by the Docker bridge | Expected: enter the server manually or set `SERVER_HOST` (§ 8.4) |
| Interface loads but data is frozen | Frontend is no longer connected to the server | Check the log, check the server, reconnect from the interface |
| Image is still old after an update | Container was not recreated | `docker stop` + `docker rm` + `docker pull`, then run `run.sh` again |
| Old configuration missing after an update | The former `frontend.json` was archived during migration | Look for `frontend.json.migrated-*` in `/data`; data is split across the three `frontend-*.json` files |
| `docker compose` not found on DSM 7.1 | The DSM 7.1 Docker package does not include Compose | Use `docker run` (§ 6), or move to DSM 7.2 / Container Manager |

---

## 12. Final checklist

- [ ] **Docker** package installed (not Container Manager), SSH enabled.
- [ ] `/volume1/docker/multiplayer-frontend/data` created and owned by
      `1000:1000`.
- [ ] Container created with the correct `SERVER_HOST` / `SERVER_PORT` and the
      `/data` mount (wizard or `docker run`).
- [ ] The three files `frontend-server.json`, `frontend-settings.json` and
      `frontend-data.json` present in `data/` (or the old `frontend.json`
      archived after automatic migration).
- [ ] Image `ghcr.io/devfred78/multiplayer-frontend:latest` downloaded (or GHCR
      credentials configured).
- [ ] Container running and `healthy` (check over SSH).
- [ ] `http://NAS_IP:8088/` displays the interface.
- [ ] Connection to the multiplayer server verified (logs and groups shown).
- [ ] DSM firewall configured to allow port 8088 and outbound traffic to the
      server.
- [ ] Backup of `/data` and `run.sh` scheduled.

### Useful commands (summary)

```sh
# Status
sudo docker ps --filter name=multiplayer-frontend
sudo docker logs --tail 50 --follow multiplayer-frontend

# Recreate after an update
sudo docker stop multiplayer-frontend
sudo docker rm multiplayer-frontend
sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
/volume1/docker/multiplayer-frontend/run.sh

# Health
sudo docker inspect --format '{{.State.Health.Status}}' multiplayer-frontend

# Data permissions
sudo chown -R 1000:1000 /volume1/docker/multiplayer-frontend/data
```

### Values used in this document

| Item | Example value |
| --- | --- |
| NAS IP | `192.168.1.10` |
| Multiplayer server IP | `192.168.1.42` |
| Multiplayer server port | `65432` |
| Interface access port (NAS) | `8088` |
| Listening port inside the container | `8080` |
| Data folder | `/volume1/docker/multiplayer-frontend/data` |
| Image | `ghcr.io/devfred78/multiplayer-frontend:latest` |
