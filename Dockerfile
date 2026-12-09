FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends make pandoc texlive-xetex texlive-latex-recommended texlive-fonts-recommended lmodern \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /work
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --all-extras --frozen --no-install-project
COPY . .
RUN uv sync --all-extras --frozen
CMD ["make", "all"]
