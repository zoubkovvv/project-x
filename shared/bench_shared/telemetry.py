"""JSON application logs and bounded Prometheus label sets."""
import json
import logging
from datetime import datetime, timezone
from prometheus_client import Counter, Histogram

class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps({"time": datetime.now(timezone.utc).isoformat(),
                           "level": record.levelname, "logger": record.name,
                           "message": record.getMessage()}, ensure_ascii=False)

def configure_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True

created = Counter("jobs_created_total", "Confirmed work commands")
completed = Counter("jobs_completed_total", "Completed jobs")
failed = Counter("jobs_failed_total", "Terminally failed jobs")
publish_errors = Counter("rabbitmq_publish_errors_total", "Failed AMQP publications")
processed = Counter("worker_jobs_processed_total", "Successful benchmark executions", ["algorithm"])
worker_failures = Counter("worker_job_failures_total", "Failed benchmark executions", ["algorithm"])
reconnects = Counter("worker_reconnects_total", "Worker AMQP reconnects")
duration = Histogram("job_processing_seconds", "Benchmark runtime", ["algorithm"], buckets=(1,5,10,30,60,120,240,600))
