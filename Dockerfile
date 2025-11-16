# Use a small official Python image
FROM python:3.12-slim

# Prevent Python from writing .pyc files and enable stdout/stderr streaming
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System deps (for pandas wheel to install cleanly)
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies directly (Flask, pandas, gunicorn)
RUN pip install --no-cache-dir Flask pandas gunicorn

# Copy application code
COPY . /app

# Ensure recut and odata directories exist (so docker-compose volume mounts map correctly)
RUN mkdir -p /app/recut /app/odata

# Expose port used by gunicorn
EXPOSE 5000

# Default command: run gunicorn serving the Flask app (4 workers).
# It will import `app` from app.py which should expose `app` (Flask instance).
CMD ["gunicorn", "--workers", "4", "--bind", "0.0.0.0:5000", "app:app"]

