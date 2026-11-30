FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY app.py .
RUN chmod 0555 /app/app.py
RUN useradd --create-home --uid 10001 appuser
USER 10001
ENTRYPOINT ["python", "app.py"]
