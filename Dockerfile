FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsm6 \
    libxext6 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install gunicorn

# Copy source code and UI
COPY src/ ./src/
COPY ui/ ./ui/
RUN mkdir -p work outputs

# Environment variables
ENV PYTHONPATH=/app/src
ENV OLLAMA_URL=http://host.docker.internal:11434/api/generate

EXPOSE 5000

# Run with gunicorn
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--timeout", "600", "src.api.app:app"]
