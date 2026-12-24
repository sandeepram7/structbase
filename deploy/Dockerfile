# Only the Python packages live in the image. Code, index and PDFs are mounted read-only from the
# server's folder (see compose.yml), so changing the web page means copying one file, not rebuilding.
FROM python:3.11-slim
COPY requirements.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /app
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
