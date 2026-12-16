FROM ghcr.io/astral-sh/uv:0.11.6 AS uv
FROM python:3.13-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ src/
RUN uv sync --locked --no-dev --no-editable --no-cache --no-python-downloads && mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV LOOMLEDGER_DATA=/data PATH="/app/.venv/bin:$PATH"
ENTRYPOINT ["loomledger"]
CMD ["serve","--bind","0.0.0.0"]
