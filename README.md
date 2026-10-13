# RabbitMQ OpenSSL Bench

Небольшой стенд для проверки RabbitMQ publish/consume, распределения задач,
manual ACK, retry/DLQ и восстановления после отказов. UI показывает результаты
OpenSSL, worker/pod/node и состояния задач.

## Architecture

```text
Browser → nginx → FastAPI → jobs.execute (quorum) → workers → openssl speed
                    ↑                                |
                    └──── jobs.events (Stream) ←─────┘
                              |
                      replay → in-memory view
```

В Kubernetes RabbitMQ уже должен существовать. Приложение само объявляет durable
exchanges, quorum queues `jobs.execute` / `jobs.dead` и Stream `jobs.events`.
RabbitMQ Streams доступны через AMQP 0.9.1: отдельный Stream protocol порт не нужен.
Backend один; worker масштабируются. SQLite, Redis, PostgreSQL не используются.

## Local run

Требуются Docker Engine + Compose plugin. Из корня проекта:

```bash
cp .env.example .env
openssl rand -hex 24
# Впишите результат в RABBITMQ_PASSWORD в .env.
docker compose up --build -d --scale worker=3
docker compose ps
```

UI: http://localhost:8088, RabbitMQ Management: http://localhost:15672
(учётные данные из .env). Порты привязаны к loopback.
Не коммитьте .env. Образы приложений работают не от root.

```bash
docker compose logs -f backend worker
docker compose down
```

Обычный `down` сохраняет volume RabbitMQ и историю. Не удаляйте volume, если история нужна.

## Configuration

| Environment | Назначение | Default |
|---|---|---|
| AMQP_URL | Полный amqp/amqps URL, приоритет над отдельными полями | не задан |
| RABBITMQ_HOST | Broker Service/DNS | rabbitmq |
| RABBITMQ_PORT | AMQP port | 5672 |
| RABBITMQ_USER, RABBITMQ_PASSWORD | Обязательны без AMQP_URL | нет |
| RABBITMQ_VHOST | Virtual host | / |
| MAX_RETRIES | Дополнительные попытки после первой | 3 |
| EVENT_RETENTION | Retention Stream по времени | 7D |
| EVENT_MAX_BYTES | Retention Stream по объёму | 1073741824 |
| POD_NAME, NODE_NAME | Downward API | вне Kubernetes отсутствуют |

Все участники используют одну конфигурацию топологии. Retention удаляет старые
сегменты, а не отдельные job. Для существующих ресурсов параметры задавайте
согласованно; несовместимые изменения типа очереди требуют миграции.

## API

```bash
curl -X POST http://localhost:8088/api/jobs \
  -H 'Content-Type: application/json' \
  -d '{"algorithm":"aes-256-gcm","seconds":1,"multi":1}'
curl -X POST http://localhost:8088/api/jobs/batch \
  -H 'Content-Type: application/json' -d '{"mode":"benchmark_set"}'
curl -X POST http://localhost:8088/api/jobs/batch \
  -H 'Content-Type: application/json' -d '{"mode":"random_100"}'
curl http://localhost:8088/api/jobs
curl http://localhost:8088/api/stats
```

`GET /api/jobs/{job_id}` возвращает состояние и raw stdout/stderr.
Алгоритмы: aes-128-cbc, aes-256-cbc, aes-128-gcm, aes-256-gcm,
sha256, sha512, rsa2048, rsa4096, ecdsap256.
Seconds: 1/3/5/10/20; multi: 1/2/4. Запуск только массивом аргументов без shell.
Для GCM используется `-evp`. Seconds — время каждого измерения, не всей задачи:
symmetric/hash выполняют несколько размеров блоков. Неизвестный формат при
exit code 0 сохраняется как done с raw output и null parsed_result.

## Retry and DLQ

Доставка at-least-once. Worker публикует processing, запускает benchmark,
подтверждает запись done и только затем ACK. При ошибке публикует queued и
заменяющую команду с attempt+1; после подтверждений ACK исходной доставки.
После четвёртой неудачной попытки записывает failed и публикует команду с причиной
в jobs.dead. Невалидная команда отклоняется без requeue и маршрутизируется DLX.

Общей транзакции очереди и Stream нет. Crash между publish и ACK может вызвать
повторное выполнение. Повторный event_id игнорируется, более поздняя попытка
приоритетнее; в той же попытке состояние не регрессирует, первое терминальное
событие сохраняется. Это не exactly-once и не механизм блокировки дубликатов.

Backend сначала подтверждает команду, затем queued. При сбое второго publish
HTTP может вернуть 503, хотя команда уже принята. Перед повторным нажатием
проверьте список задач. Worker processing/done содержит параметры для восстановления.
Batch может быть принят частично при обрыве связи.

## Metrics

Backend: :8000/metrics, worker: :8001/metrics. Chart добавляет scrape annotations.
Есть /health и /ready; readiness backend требует replay до контрольной записи,
worker — активного consumer. Liveness не зависит от временной недоступности брокера.

Метрики: jobs_created_total, jobs_completed_total, jobs_failed_total,
rabbitmq_publish_errors_total, worker_jobs_processed_total,
worker_job_failures_total, worker_reconnects_total, job_processing_seconds.
Worker throughput/runtime имеют label algorithm; pod/node можно добавить при
scrape через Kubernetes discovery. job_id не используется. Счётчики сбрасываются
при рестарте; статистика UI строится из проекции истории.


## Limitations

- Demo без authentication/rate limits; предназначен для доверенной тестовой сети.
- Один backend. Проекция в RAM ограничена 5000 задачами и 50000 event IDs;
  статистика UI относится к этой выборке. Replay читает весь удержанный Stream.
- Stream retention не предоставляет SQL/key-value запросов и не гарантирует
  сохранение всей истории каждой job. После restart доступна только удержанная часть.
- Нет общей транзакции или дедупликации вычислений: дубликаты команд допустимы.
  Счётчик application retry не считает abrupt crash/requeue одной доставки.
- Продолжительная недоступность Stream останавливает обработку и readiness.
- Результаты зависят от CPU модели/частоты, throttling, virtualization,
  noisy neighbours, OpenSSL версии и multi. Сравнивайте при одинаковых условиях.
