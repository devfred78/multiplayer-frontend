FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /app

# Copy project files
COPY . .

# Install dependencies using uv
# We don't need to sync dev dependencies for the production image
RUN uv sync --no-dev

# Expose Streamlit port
EXPOSE 8501

# Default environment variables
ENV SERVER_HOST=localhost
ENV SERVER_PORT=65432
ENV FRONTEND_TITLE="Multiplayer Frontend"

# Command to run the application
ENTRYPOINT ["uv", "run", "streamlit", "run", "src/multiplayer_frontend/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
