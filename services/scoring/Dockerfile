FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir . psycopg[binary]
# Default: ingest yesterday's NBA stat lines. Override period via args.
ENTRYPOINT ["python", "-m", "continuous_fantasy_scoring.jobs"]
