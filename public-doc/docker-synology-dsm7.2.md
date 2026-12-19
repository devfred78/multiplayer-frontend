# Installing `multiplayer-frontend` on a Synology NAS (DSM 7.2)

This document describes **every step**, from installation to first use, needed
to run the frontend in a Docker container on a Synology NAS running **DSM 7.2**
with the **Container Manager** package (French name: "Gestionnaire de
conteneurs"). This package replaces the old "Docker" package and adds, among
other things, **Docker Compose project** management in the interface.

> For a NAS still running **DSM 7.1**, use `docker-synology-dsm7.1.md`: the
> Docker package in that version has no "Project" tab and requires a different
> deployment method.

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

- A Synology NAS running **DSM 7.2** with an administrator account.
- The **Container Manager** package installed from the **Package Center**. Its
  French name is "Gestionnaire de conteneurs". The `docker` and
  `docker compose` commands are available with this package.
- A working `multiplayer` server, with:
  - its IP address or DNS name (e.g. `192.168.1.42`);
  - its TCP port (the library default is `65432`);
  - its optional password and, if TLS is enabled, the CA certificate.
- A free port on the NAS for the web interface: **8088** is used in this
  example (the container itself listens on 8080). Check that no other service
  uses that port.
- (Recommended) SSH enabled for advanced operations and troubleshooting.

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
├── docker-compose.yml      ← created in § 5
└── data/                   ← persistent frontend data
```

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

Then add `user: "1026:100"` to the `docker-compose.yml` and replace the
`chown` above with `chown -R 1026:100 .../data`.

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

No authentication is needed. Container Manager downloads the image
automatically when the project is created (§ 5), or you can pull it in advance
over SSH:

```sh
sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
```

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

> On DSM, the Docker authentication is kept by the daemon until the NAS is
> rebooted. To make it persistent, replay the command from a scheduled task or
> use Container Manager's credential storage.

---

## 5. Running the container with Container Manager (graphical interface)

### 5.1 Write the `docker-compose.yml`

In **File Station**, open `/volume1/docker/multiplayer-frontend/` and create a
`docker-compose.yml` file with the following content. You can also paste it
directly into the editor offered by Container Manager at step 5.2.

```yaml
services:
  multiplayer-frontend:
    image: ghcr.io/devfred78/multiplayer-frontend:latest
    container_name: multiplayer-frontend
    restart: unless-stopped

    ports:
      # "port on the NAS:port in the container"
      - "8088:8080"

    environment:
      # Address of the multiplayer server EXTERNAL to the container.
      SERVER_HOST: "192.168.1.42"
      SERVER_PORT: "65432"
      SERVER_USE_TLS: "false"
      SERVER_NAME: "Game server"
      # Leave empty when there is no password.
      SERVER_PASSWORD: ""

      UI_PORT: "8080"
      LOG_LEVEL: "INFO"
      TZ: "Europe/Paris"

    volumes:
      # persistent data: configuration + images/avatars
      - /volume1/docker/multiplayer-frontend/data:/data
```

**Adapt these values:**

- `SERVER_HOST`: IP or DNS name of the game server (never `127.0.0.1`; see § 8);
- `SERVER_PORT`: the server's actual TCP port;
- `SERVER_PASSWORD`: the server password, or an empty string;
- `8088`: the port exposed on the LAN. If it is already taken, use another one
  (e.g. `8089`) and leave `8080` on the right;
- the `/volume1/...` path must match your actual volume and shared folder.

> If a value contains a `$`, double it in a Compose file (`$$`) so it is not
> interpreted as an environment variable. Quote values containing spaces or
> colons.

### 5.2 Create the project

1. Open **Container Manager / Gestionnaire de conteneurs**.
2. In the **Project** tab, click **Create**.
3. Project name: `multiplayer-frontend`.
4. Source folder: select `/volume1/docker/multiplayer-frontend` (the folder
   containing the `docker-compose.yml`).
5. If the wizard offers a file editor, paste the content of § 5.1 there (or let
   it use the file already present).
6. Check **Start the project after creation** and launch the creation.
7. Container Manager downloads the image and starts the container. Wait a few
   seconds.

### 5.3 Check the start-up

In the **Container** tab:

- the `multiplayer-frontend` container should be **Running**;
- the health status (**Health**) should become **healthy**;
- click **Details** → **Log** to read the start-up messages.

Then open in a browser:

```
http://192.168.1.10:8088/
```

where `192.168.1.10` is the NAS IP address. The interface should appear.

---

## 6. Running the container from the command line (alternative over SSH)

This method is useful for a quick deployment or for automating an install.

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
  --env TZ="Europe/Paris" \
  --volume /volume1/docker/multiplayer-frontend/data:/data \
  ghcr.io/devfred78/multiplayer-frontend:latest
```

Compose equivalent over SSH (using the file created in § 5.1):

```sh
cd /volume1/docker/multiplayer-frontend
sudo docker compose up -d
```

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
- Variables are applied on **every start**. To change the server, change the
  variable and recreate the container (`docker compose up -d` after editing
  the file).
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
2. Add a read-only mount and the matching variable to the
   `docker-compose.yml`:

```yaml
    environment:
      SERVER_USE_TLS: "true"
      SERVER_CA_FILE: "/certs/ca.pem"
    volumes:
      - /volume1/docker/multiplayer-frontend/data:/data
      - /volume1/docker/multiplayer-frontend/ca.pem:/certs/ca.pem:ro
```

3. Recreate the container. The entrypoint exports `SSL_CERT_FILE` to that
   path, so Python can validate the certificate without rebuilding the image
   or running the container as root.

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

```yaml
SERVER_HOST: "192.168.1.42"
SERVER_PORT: "65432"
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

```yaml
SERVER_HOST: "192.168.1.10"   # NAS LAN IP
SERVER_PORT: "65432"
```

**Solution B: `host.docker.internal`**

Add this to the `docker-compose.yml`:

```yaml
    extra_hosts:
      - "host.docker.internal:host-gateway"
    environment:
      SERVER_HOST: "host.docker.internal"
      SERVER_PORT: "65432"
```

Depending on the Docker version shipped with DSM 7.2, `host-gateway` may not
be recognised. If in doubt, use solution A.

**If the server is in another container**, see § 8.5 (both containers on the
same NAS): put both containers on the same Docker network and use the service
name as `SERVER_HOST`.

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

Containers of the same Compose project are already connected to a common
network and resolve each other by **service name**. If both services are
described in the same `docker-compose.yml`, simply replace the address with the
server's service name (simplified extract):

```yaml
services:
  multiplayer:
    image: <your multiplayer server image>
    # ... usual server configuration ...

  multiplayer-frontend:
    image: ghcr.io/devfred78/multiplayer-frontend:latest
    # ...
    environment:
      SERVER_HOST: "multiplayer"   # service name, never 127.0.0.1
      SERVER_PORT: "65432"
```

Then reapply the file:

```sh
cd /volume1/docker/multiplayer-frontend
sudo docker compose up -d
```

If the server is deployed in **another Compose project** (its own folder and
`docker-compose.yml`), the two projects' default networks are distinct and a
service name does not resolve across projects. Create a shared network once,
then declare it as `external` in **both** files:

```sh
sudo docker network create multiplayer-net
```

```yaml
# Add to both docker-compose.yml files, at the same level as services:
networks:
  multiplayer-net:
    external: true

services:
  multiplayer:            # in the server project
    networks:
      - multiplayer-net
    # ...

  multiplayer-frontend:   # in the frontend project
    networks:
      - multiplayer-net
    environment:
      SERVER_HOST: "multiplayer"   # server service name
      SERVER_PORT: "65432"
```

- `SERVER_HOST`: the server's **service** name (`multiplayer`). A network alias
  (`networks: {multiplayer-net: {aliases: [multiplayer]}}` on the server
  service) works too if you want a name independent of the service.
- `SERVER_PORT`: the port the server listens on **inside its container**
  (65432 by default), even if a different port is published on the host.
- After editing the file, run `sudo docker compose up -d` again in each
  affected project (or **Project → Redeploy** in Container Manager):
  `SERVER_*` variables are reapplied on every start (§ 7.1).

**Solution B (no network changes): the NAS LAN IP**

If the `multiplayer` container already publishes its TCP port on the NAS (for
example `- "65432:65432"`), the default network is enough:

```yaml
environment:
  SERVER_HOST: "192.168.1.10"   # NAS LAN IP
  SERVER_PORT: "65432"          # port published on the NAS
```

The traffic then leaves the frontend container for the NAS LAN IP and enters
the server's published port: it therefore depends on outbound firewall rules
(§ 8.3). Solution A avoids this detour.

| Setup | `SERVER_HOST` |
| --- | --- |
| Same Compose project | `multiplayer` (service name) |
| Separate projects on a shared `external` network | `multiplayer` (service name or alias) |
| Server port published on the NAS, default network | `192.168.1.10` (NAS LAN IP) |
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

Interface: **Container Manager** → **Container** → `multiplayer-frontend` →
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
2. Stop the project in Container Manager, or over SSH:

   ```sh
   cd /volume1/docker/multiplayer-frontend
   sudo docker compose down
   ```

3. Download the new image:

   ```sh
   sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
   ```

4. Recreate the container (a simple "restart" would keep the old image):

   ```sh
   sudo docker compose up -d
   ```

5. Check the log and HTTP access. Data in `/data` is preserved.

In the graphical interface: **Image** → select the image → **Update**, then
**Project** → **Recreate** or restart the project.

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

This is the command-line equivalent of the manual update above (or a Container
Manager "Reset" action), while keeping the data stored in mounted NAS folders
such as `/volume1/docker/multiplayer-frontend/data`.

### 10.5 Backup and restore

Backup (schedule it with the Control Panel **Task Scheduler**, or run it
manually):

```sh
sudo tar czf /volume1/backup/multiplayer-frontend-$(date +%F).tar.gz \
  -C /volume1/docker/multiplayer-frontend data docker-compose.yml
```

Restore:

```sh
sudo docker compose down
sudo rm -rf /volume1/docker/multiplayer-frontend/data
sudo tar xzf /volume1/backup/multiplayer-frontend-AAAA-MM-JJ.tar.gz \
  -C /volume1/docker/multiplayer-frontend
sudo chown -R 1000:1000 /volume1/docker/multiplayer-frontend/data
sudo docker compose up -d
```

### 10.6 Uninstalling

```sh
cd /volume1/docker/multiplayer-frontend
sudo docker compose down --remove-orphans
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
| Cannot connect with `host.docker.internal` | `host-gateway` unsupported | Use the NAS LAN IP (§ 8.2, solution A) |
| TLS / unknown certificate error | Self-signed certificate or private CA | Set `SERVER_USE_TLS: "true"` and mount the CA with `SERVER_CA_FILE` (§ 7.3) |
| "permission denied" on a config file or avatars | `data` folder not owned by the container user | `sudo chown -R 1000:1000 .../data` (or adjust `user:` in Compose) |
| Missing illustrations or avatars | Empty `data` volume or wrong mount path | Check the mount with `docker inspect`; restart: the entrypoint copies the default images if the folder is empty |
| Image download fails | Private GHCR package or expired token | Log in again with `docker login ghcr.io` and a PAT with `read:packages` (§ 4.2) |
| No server found in the discovery list | Multicast blocked by the Docker bridge | Expected: enter the server manually or set `SERVER_HOST` (§ 8.4) |
| Interface loads but data is frozen | Frontend is no longer connected to the server | Check the log, check the server, reconnect from the interface |
| Image is still old after an update | Container was not recreated | `docker compose down` then `docker compose up -d` after the `pull` |
| Old configuration missing after an update | The former `frontend.json` was archived during migration | Look for `frontend.json.migrated-*` in `/data`; data is split across the three `frontend-*.json` files |

---

## 12. Final checklist

- [ ] Container Manager installed, SSH enabled.
- [ ] `/volume1/docker/multiplayer-frontend/data` created and owned by
      `1000:1000`.
- [ ] `docker-compose.yml` present with the correct `SERVER_HOST` /
      `SERVER_PORT`.
- [ ] The three files `frontend-server.json`, `frontend-settings.json` and
      `frontend-data.json` present in `data/` (or the old `frontend.json`
      archived after automatic migration).
- [ ] Image `ghcr.io/devfred78/multiplayer-frontend:latest` downloaded (or GHCR
      credentials configured).
- [ ] Project created and started, container `healthy`.
- [ ] `http://NAS_IP:8088/` displays the interface.
- [ ] Connection to the multiplayer server verified (logs and groups shown).
- [ ] DSM firewall configured to allow port 8088 and outbound traffic to the
      server.
- [ ] Backup of `/data` scheduled.

### Useful commands (summary)

```sh
# Status
sudo docker ps --filter name=multiplayer-frontend
sudo docker logs --tail 50 --follow multiplayer-frontend

# Recreate after an update
cd /volume1/docker/multiplayer-frontend
sudo docker compose down
sudo docker pull ghcr.io/devfred78/multiplayer-frontend:latest
sudo docker compose up -d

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
