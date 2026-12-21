# The AddsUp Space (T402): the API, the MCP endpoint and the static site on two CPU cores.
# Built by the Hub from this folder plus the repository; nothing a user sends is stored.
FROM python:3.12-slim
RUN pip install --no-cache-dir uv==0.9.*
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY web ./web
RUN uv sync --locked --no-dev --extra api
# The snapshot is published as a Hub data set (T406); the Space mounts or downloads it to
# /data/snapshot. Without it the Space serves the invented demo companies and says so.
ENV ADDSUP_SNAPSHOT=/data/snapshot \
    ADDSUP_WEB=/app/web
EXPOSE 7860
CMD ["sh", "-c", "[ -d \"$ADDSUP_SNAPSHOT\" ] || export ADDSUP_SNAPSHOT=demo; exec uv run --no-dev uvicorn addsup.api:app --host 0.0.0.0 --port 7860 --no-access-log"]
