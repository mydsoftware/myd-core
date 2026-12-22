# Production deployment with Docker Compose

This is a baseline single-node deployment, not a complete high-availability topology.

## Prepare environment

Copy .env.compose.example to a private .env file beside compose.yaml, then replace every placeholder with a different long random value:

    POSTGRES_DB=myd_core
    POSTGRES_USER=myd
    POSTGRES_PASSWORD=<long-random-database-password>
    MYD_BOOTSTRAP_TOKEN=<long-random-bootstrap-secret>
    MYD_SYSTEM_TOKEN=<different-long-random-system-secret>

Do not commit this file. Restrict filesystem permissions and use a managed secret store in production. If the database password contains URL-reserved characters, provide a correctly URL-encoded MYD_DATABASE_URL override instead of relying on Compose URL interpolation.

## Start

    docker compose up --build -d
    docker compose logs -f myd-core

The container runs Alembic migrations before starting Uvicorn. PostgreSQL and object storage use named persistent volumes.

## First-time bootstrap

Call POST /api/v1/identity/bootstrap with the X-MYD-Bootstrap-Token header and JSON containing tenant_name and principal_name. Store the returned bearer token securely; it is shown once.

## Production hardening still required

- Put the API behind a TLS-terminating reverse proxy or load balancer.
- Configure firewall rules so PostgreSQL is not exposed publicly.
- Back up PostgreSQL and the object-storage volume together; test restore procedures.
- Move bootstrap, system, and database credentials into a secret manager.
- Add rate limiting, centralized audit export, monitoring, alerting, and tested rotation.
- Use a managed PostgreSQL service and multi-instance architecture before scaling horizontally.
- Set explicit resource limits and operational retention policies.
