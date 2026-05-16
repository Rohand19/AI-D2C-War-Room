FROM python:3.11-slim

WORKDIR /app
ENV PYTHONPATH=/app/backend

COPY pyproject.toml ./
COPY backend ./backend
COPY replay_data ./replay_data
COPY .env.example ./.env.example
RUN pip install --no-cache-dir .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
