FROM mcr.microsoft.com/playwright/python:v1.61.0-noble

WORKDIR /app

COPY requirements.txt pyproject.toml ./
COPY src ./src
COPY configs/example.json ./configs/example.json

RUN python -m pip install --no-cache-dir -r requirements.txt && \
    python -m pip install --no-cache-dir -e .

ENV PYTHONUNBUFFERED=1

CMD ["ees-stay-verification"]
