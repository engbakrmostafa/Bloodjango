# Deployment and operations

Use a private test domain and fictional records first. The reference stack runs a single web process and a separate worker behind Caddy on Linux x86-64, with PostgreSQL 16 and an authenticated Redis cache. The web and worker images run as a non-root user with a read-only root filesystem. Keep database and Redis ports private.

## Isolated smoke test

A clean disposable clone with Docker Compose v2 and Python 3 can run the following without opening a public port. This creates a unique project, checks the deployment gates, uses a synthetic admin, verifies Redis reads, queues a job and removes the project volumes. It refuses an existing secrets directory.

```sh
bash tests/compose.sh
```

## First deployment

Use a dedicated Docker host. Replace inventory.example.org with a domain under your control. Resolve it to the host and allow inbound HTTPS only through the edge service. Caddy may also use port 80 for redirects and certificate issuance. Run these steps in a private shell on the same host. Secrets are generated once. Restrict the parent directory and back it up before continuing.

```sh
export BJ_HOST=inventory.example.org
python3 deploy/prepare.py
docker compose build web
docker compose up -d --wait postgres redis
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py createsuperuser admin
docker compose run --rm web python manage.py check-deploy
docker compose up -d web worker edge
curl --fail "https://$BJ_HOST/healthz"
```

Complete QR enrollment immediately. The production path starts with an empty catalog. Use a separate operator account and viewer to exercise permissions. Test revocation, backup restoration to an isolated instance, low-stock jobs and stale revision handling. Do not publish .state or reuse the development signing key for any mobile distribution.

## Runtime settings

| Setting | Operator action |
| --- | --- |
| BJ_ENV and BJ_ORIGIN | Set production and the exact lower-case HTTPS origin without a path. The proxy must preserve Host. Keep the backend private. |
| BJ_POSTGRES_DSN_FILE | Path to a libpq connection string for the dedicated app role. Configure TLS for remote database connections. |
| BJ_MASTER_KEY_FILE | Path to a Fernet key. Provide it before the first migration. All instances using one database need the same key. |
| BJ_REDIS_FILE | Optional path to a Redis URL. Restrict access and use TLS outside the isolated network. |
| BJ_CACHE_SECONDS | Report cache lifetime in seconds, default 30, maximum 300. Zero disables both result caches. |
| BJ_OLLAMA_URL | Host-controlled local Ollama endpoint, default http://127.0.0.1:11434. Containers need an operator-provided local service such as http://ollama:11434 on a private network. |
| BJ_APP and BJ_PROJECT | Select a registered app and project root. Keep unrelated workspaces in distinct projects with separate databases, keys and hosts. |

The cache key includes a database-specific identity, version, role, account, model and parameters. Successful resource writes advance the version in the transaction. External SQL writes bypass invalidation. A Redis failure falls back to the local cache or direct computation. Monitor status in Studio and inspect database queue depth. Per-process PostgreSQL pools allow up to 12 connections. Writes use a database-wide transaction lock, which limits write scalability.

## Lifecycle

- Run `python manage.py worker` alongside runserver, or use launch for a local embedded worker. Jobs support checking the model, low-stock queries, reports and grouping. A claim lasts 120 seconds. Three attempts are allowed. Expired work may run again. Only the current lease can commit a result. Completed or failed jobs expire after about a day. Treat stored reports as private.
- Back up the database and master key separately with restricted access. Keep the previous code and a verified restore point. Stop writes and workers before updates, migrate with the same key, run check-deploy, then restart services. A numeric field addition changes the database permanently. Reverting a layout will not drop a column. Studio field definitions live in the database and travel with the design as proposed additions. Review and confirm each missing field, then import again.
- The proxy should enforce network-level rate limits. Login has a per-account backoff and a per-process request ceiling. Browser sessions last one hour. The app uses secure cookies in deployment mode, CSRF and Origin validation, content security policy and HSTS. Do not expose the planner or direct container port. WebSocket notifications are process-local. Schedule schema changes in a maintenance window and restart any independent processes after schema edits.
- Before serving real users, verify key custody, disaster recovery, monitoring, alerting, dependency provenance, concurrent writes, tenant separation, network isolation and mobile behavior. Perform an independent security review and a sustained soak test on the intended infrastructure. The short read benchmarks alone do not establish capacity.
