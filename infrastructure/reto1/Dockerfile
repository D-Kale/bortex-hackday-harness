FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=America/Managua

# Runtime overlay: ./equipo/app → /app (the PR folder)
COPY equipo/app/ /app/

EXPOSE 8080

CMD ["python", "-u", "main.py"]
