FROM python:3.11.11-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src
COPY src ./src
COPY tests ./tests
# Build fails if any invariant / API / fuzz test fails.
RUN python -m unittest discover -s tests
EXPOSE 8000
# Default (evaluator): headless 50 accounts x 504 days + audit + fuzz, ~1s.
CMD ["python", "src/cli.py", "--days", "504", "--seed", "7"]
# Web UI: docker run --rm -p 8000:8000 investflow python src/server.py --host 0.0.0.0
