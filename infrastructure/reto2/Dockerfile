FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=America/Managua

COPY equipo/app/ /app/

CMD ["python", "-u", "main.py"]
