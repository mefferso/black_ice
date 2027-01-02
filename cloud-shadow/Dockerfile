FROM python:3.12-slim
WORKDIR /app
COPY cloud-shadow/requirements.txt /app/cloud-shadow/requirements.txt
RUN pip install --no-cache-dir -r /app/cloud-shadow/requirements.txt
COPY blackice /app/blackice
COPY tools /app/tools
ENV PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn --workers 1 --threads 1 --bind 0.0.0.0:${PORT:-8080} tools.cloud_shadow:application"]
