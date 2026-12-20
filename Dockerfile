FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AUDIT_LEDGER_BACKEND=sqlite \
    AUDIT_LEDGER_PATH=/data/audit_ledger.db

WORKDIR /app

COPY requirements.txt pyproject.toml ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY evals ./evals

RUN useradd --create-home --uid 10001 copilot \
    && mkdir -p /data \
    && chown -R copilot:copilot /app /data

USER copilot
EXPOSE 8000

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
