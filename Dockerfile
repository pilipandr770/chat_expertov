FROM python:3.11-slim

WORKDIR /app

# Install dependencies first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY . .

# State persisted in a Docker volume
VOLUME ["/data"]

CMD ["python", "main.py"]
