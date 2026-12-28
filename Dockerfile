FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY swingnotes ./swingnotes
COPY data/ranges.json ./data/ranges.json
# Ollama runs on the Mac itself so it can use the Apple GPU.
ENV OLLAMA_URL=http://host.docker.internal:11434
CMD ["uvicorn", "swingnotes.api:app", "--host", "0.0.0.0", "--port", "8000"]
