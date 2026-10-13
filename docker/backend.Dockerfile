FROM python:3.12-slim-bookworm
WORKDIR /opt/bench
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY pyproject.toml ./
COPY shared ./shared
COPY backend ./backend
COPY worker ./worker
RUN pip install --no-deps . && useradd -u 10001 -m bench
USER 10001
EXPOSE 8000
CMD ["uvicorn","bench_backend.main:app","--host","0.0.0.0","--port","8000"]

