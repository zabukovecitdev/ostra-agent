# syntax=docker/dockerfile:1

# ---- build: install dependencies and the project into /app/.venv with uv ----
FROM python:3.12-slim AS build

RUN pip install --no-cache-dir uv==0.11.32

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Dependencies first, so code changes don't invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-dev --no-cache

# scripts/ is not copied. upload_prompts.py runs on the host, not in this image.
COPY README.md ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable --no-cache

# ---- runtime: plain Python with only the virtualenv ----
FROM python:3.12-slim

# Remove setuid/setgid bits so no binary in the image can raise privileges,
# and create an unprivileged user with no login shell.
RUN find / -xdev -perm /6000 -type f -exec chmod a-s {} + \
 && groupadd --gid 10001 agent \
 && useradd --uid 10001 --gid agent --no-create-home --home-dir /tmp --shell /usr/sbin/nologin agent

# Owned by root and not writable by the agent user.
COPY --from=build /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp

EXPOSE 8000

# Numeric UID so Kubernetes `runAsNonRoot` can verify it.
USER 10001:10001
ENTRYPOINT ["research-agent"]
# The HTTP API is the `research-agent-api` entrypoint (see compose.yaml).
CMD ["--help"]
