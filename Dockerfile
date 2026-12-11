FROM python:3.11-slim
WORKDIR /app
COPY src /app/src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "filmrack", "--db", "/data/preview.sqlite", "serve", "--host", "0.0.0.0", "--port", "23253"]
