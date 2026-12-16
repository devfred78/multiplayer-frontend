# syntax=docker/dockerfile:1

# ---------------------------------------------------------------------------
# Build stage
#
# The project declares `multiplayer` as an editable dependency located in the
# sibling directory `../multiplayer`. With /app as the working directory, the
# repository must therefore be cloned into /multiplayer. `--no-editable` makes
# uv copy the package into the virtual environment, so the runtime stage does
# not depend on that source directory.
# ---------------------------------------------------------------------------
FROM python:3.14-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

# CI passes the latest published release (or an explicitly requested ref) as
# a build argument. This default only applies to local builds made without
# --build-arg; change it to build against another tag or commit of
# https://github.com/devfred78/multiplayer.
ARG MULTIPLAYER_REF=v3.0.1

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone --quiet --depth 1 https://github.com/devfred78/multiplayer.git /multiplayer \
 && git -C /multiplayer fetch --quiet --depth 1 origin "${MULTIPLAYER_REF}" \
 && git -C /multiplayer checkout --quiet --detach FETCH_HEAD \
 && echo "Building against multiplayer ${MULTIPLAYER_REF} ($(git -C /multiplayer rev-parse --short HEAD))"

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY images ./images

RUN uv sync --frozen --no-dev --no-editable

# ---------------------------------------------------------------------------
# Runtime stage
#
# /data holds everything that must survive an update of the image:
#   /data/frontend-server.json    connection to the multiplayer server
#   /data/frontend-settings.json  local preferences
#   /data/frontend-data.json      accounts, groups and games
#   /data/profiles/               one directory per other server used
#   /data/images/                 illustrations and user-uploaded avatars
# A former single /data/frontend.json is migrated and archived on start-up.
# The entrypoint seeds /data/images from the read-only /app/images on first
# start, so a fresh volume still contains the default assets.
# ---------------------------------------------------------------------------
FROM python:3.14-slim-bookworm AS runtime

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}" \
    MULTIPLAYER_FRONTEND_SERVER_CONFIG=/data/frontend-server.json \
    MULTIPLAYER_FRONTEND_SETTINGS_CONFIG=/data/frontend-settings.json \
    MULTIPLAYER_FRONTEND_DATA_CONFIG=/data/frontend-data.json \
    MULTIPLAYER_FRONTEND_IMAGES=/data/images \
    UI_PORT=8080 \
    LOG_LEVEL=INFO

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --gid 1000 frontend \
 && useradd --uid 1000 --gid 1000 --home-dir /app --no-create-home frontend \
 && mkdir -p /data/images \
 && chown -R 1000:1000 /data

WORKDIR /app

COPY --from=builder --chown=1000:1000 /app/.venv /app/.venv
COPY --from=builder --chown=1000:1000 /app/images /app/images
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh

RUN chmod +x /usr/local/bin/entrypoint.sh

USER 1000:1000

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('UI_PORT', '8080') + '/', timeout=5)"

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
