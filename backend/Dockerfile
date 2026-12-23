FROM python:3.12.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY backend/app ./app
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY scripts/bootstrap_catalogue.py scripts/inspect_dataset.py scripts/seed_database.py ./scripts/
COPY deploy/render_start.py ./render_start.py
COPY data/processed/dataset_summary.json ./data/processed/
USER 10001:10001
STOPSIGNAL SIGTERM
CMD ["python", "-m", "app.serve"]
