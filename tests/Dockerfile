# AI: plik przygotowany z pomocą Claude (Anthropic) – kontener z testami API
FROM python:3.12-slim
WORKDIR /tests
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY test_api.py .
CMD ["pytest", "-v", "test_api.py"]
