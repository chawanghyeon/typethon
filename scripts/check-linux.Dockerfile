FROM ubuntu:26.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y gcc clang git rsync ca-certificates libsqlite3-dev zlib1g-dev tzdata && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv
ENV CC=clang UV_PYTHON=3.14 UV_PYTHON_PREFERENCE=only-managed UV_PROJECT_ENVIRONMENT=/venv UV_PYTHON_INSTALL_DIR=/python UV_LINK_MODE=copy
RUN useradd --create-home checker && mkdir -p /work /venv /python && chown checker /work /venv /python
USER checker
RUN git config --global --add safe.directory /work
WORKDIR /work
COPY --chown=checker pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project
ENTRYPOINT ["bash", "-euo", "pipefail", "-c", "rsync -rlpt --exclude .venv --exclude build --exclude .claude /src/ /work/ && uv sync -q --locked && exec scripts/check \"$@\"", "check-linux"]
