# Distributed facility reservation service

A cloud-style reservation API for shared recreational resources (courts, pools, and similar). The design emphasizes **correctness under concurrency** (no double booking), **caching** for read-heavy availability queries, and **asynchronous** follow-up work via a message queue.

## Stack

| Component | Purpose |
|-----------|---------|
| **FastAPI** | REST API (users, facilities, resources, slots, reservations) |
| **PostgreSQL** | Persistent data; unique constraints prevent duplicate bookings |
| **Redis** | Distributed locks per booking key; optional availability cache |
| **RabbitMQ** | `reservation.created` events for workers (cache invalidation, future notifications) |
| **Worker** | Consumes queue messages and invalidates Redis availability cache |
| **Docker Compose** | Local orchestration of all services |

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose v2

For a **local virtualenv** (without Docker), use **Python 3.11 or 3.12**; copy `.env.example` to `.env` and run Postgres, Redis, and RabbitMQ yourself (or point URLs at hosted services).

## Quick start

```bash
cp .env.example .env   # optional; Compose sets env for api/worker
docker compose up -d --build
```

- **API docs (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Health:** [http://localhost:8000/health](http://localhost:8000/health)

On first startup the API creates tables and **seeds** demo facilities, resources, and time slots (see `app/seed.py`).

### Ports (Compose)

| Service | Port |
|---------|------|
| API | 8000 |
| PostgreSQL | 5432 |
| Redis | 6379 |
| RabbitMQ (AMQP) | 5672 |
| RabbitMQ management UI | 15672 (guest / guest) |

## Configuration

Environment variables are read from the process environment or a `.env` file in the project root (see `app/config.py`).

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | SQLAlchemy URL; use `postgresql+psycopg://...` for the bundled driver |
| `REDIS_URL` | Redis connection URL |
| `RABBITMQ_URL` | AMQP URL (e.g. `amqp://guest:guest@localhost:5672/`) |
| `JWT_SECRET` | Secret for signing access tokens (change in production) |
| `BOOKING_LOCK_TTL_SECONDS` | Redis lock TTL for a booking attempt (default `30`) |

## API usage (typical flow)

Base path: **`/api/v1`**.

1. **Register:** `POST /api/v1/users` with JSON `{ "email", "password", "full_name?" }`.
2. **Token:** `POST /api/v1/auth/token` (OAuth2 form: `username` = email, `password`).
3. **Browse:** `GET /api/v1/facilities`, `GET /api/v1/resources/facility/{facility_id}/list`, `GET /api/v1/resources/{resource_id}/slots`.
4. **Book:** `POST /api/v1/reservations` with header `Authorization: Bearer <token>` and body `{ "slot_id": <id> }`.
5. **List my reservations:** `GET /api/v1/reservations/me`.

Concurrent requests for the same slot are serialized with a **Redis lock**; the database **unique constraint** on reservations prevents double booking if the lock path is bypassed.

## Project layout

```
app/                 # FastAPI application (models, routers, booking, messaging)
worker/              # Queue consumer (cache invalidation; extend for notifications)
docker-compose.yml   # Postgres, Redis, RabbitMQ, API, worker
Dockerfile           # API default image (worker reuses image with different command)
requirements.txt
```

## Development notes

- **Stop services:** `docker compose down` (add `-v` to remove the Postgres volume).
- **Logs:** `docker compose logs -f api worker`
- **Production:** set a strong `JWT_SECRET`, restrict CORS in `app/main.py`, use TLS at the load balancer, and run database migrations (e.g. Alembic) instead of relying solely on `create_all` in the API lifespan.

## Kubernetes (fully configured deployment)

The `k8s/` directory is a complete deployment for:

- `reservation-api` (FastAPI, 2 replicas)
- `reservation-worker`
- PostgreSQL (`StatefulSet` + persistent volume claim)
- Redis
- RabbitMQ (AMQP + management port)
- Ingress (`reservation-api.local`)

Docker Hub images are already set in manifests:

- `docker.io/calliejones/distributed-scheduling-application-api:v1`
- `docker.io/calliejones/distributed-scheduling-application-worker:v1`

### 1) Build and push the API/worker images

```bash
docker build -t docker.io/calliejones/distributed-scheduling-application-api:v1 .
docker build -t docker.io/calliejones/distributed-scheduling-application-worker:v1 .
docker push docker.io/calliejones/distributed-scheduling-application-api:v1
docker push docker.io/calliejones/distributed-scheduling-application-worker:v1
```

### 2) Deploy everything

```bash
kubectl apply -k k8s/
kubectl rollout status deployment/reservation-api -n reservation-app
kubectl rollout status deployment/reservation-worker -n reservation-app
kubectl get pods -n reservation-app
```

### 3) Access the API

If you have an ingress controller and `reservation-api.local` mapped to your cluster ingress:

- Docs: `http://reservation-api.local/docs`
- Health: `http://reservation-api.local/health`

If you do not have DNS/ingress configured yet, use port-forward:

```bash
kubectl port-forward svc/reservation-api 8000:80 -n reservation-app
```

Then open:

- `http://localhost:8000/docs`
- `http://localhost:8000/health`
