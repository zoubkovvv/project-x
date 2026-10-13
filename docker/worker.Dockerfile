FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends openssl && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/bench
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY pyproject.toml ./
COPY shared ./shared
COPY backend ./backend
COPY worker ./worker
RUN pip install --no-deps . && useradd -u 10001 -m bench
USER 10001
EXPOSE 8001
CMD ["uvicorn","bench_worker.main:app","--host","0.0.0.0","--port","8001"]

