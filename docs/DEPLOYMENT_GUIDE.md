# Deployment guide

Three ways to run ShopSense 1.0.0, from simplest to production. Commands for Windows PowerShell are given where they differ.

## 1. Local (development)

```bash
git clone https://github.com/Jaymin1651/ShopSense.git && cd ShopSense
python -m venv .venv
source .venv/bin/activate            # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -r requirements-dashboard.txt
alembic upgrade head
python -m scripts.seed_milestone2    # demo data (development only)
python -m app.scheduler --run all    # train + register models, fill analytics, write reports
uvicorn app.main:app                 # API on http://localhost:8000, Swagger on /docs
```

Second terminal: activate the environment, then `streamlit run dashboard/dashboard.py` (http://localhost:8501). Optional third: `mlflow ui --backend-store-uri sqlite:///mlflow.db` (http://localhost:5000).

## 2. Docker Compose

**Development** (`docker-compose.yml`): `docker compose up --build`, then `docker compose exec api python -m scripts.seed_milestone2`.

**Production on one server** (`deployment/docker-compose.prod.yml`): PostgreSQL, API with 2 worker processes, the scheduler, the MLflow UI and the dashboard, all with `restart: unless-stopped`; ports bound to 127.0.0.1 so only a reverse proxy can reach them.

```bash
cp deployment/.env.production.example deployment/.env    # fill in every value
docker compose -f deployment/docker-compose.prod.yml --env-file deployment/.env up -d --build
docker compose -f deployment/docker-compose.prod.yml --env-file deployment/.env ps   # all "healthy"/"running"
```

Then put a TLS reverse proxy in front (Caddy example: `shopsense.example.com { reverse_proxy 127.0.0.1:8501 }` and `api.shopsense.example.com { reverse_proxy 127.0.0.1:8000 }`). The compose file refuses to start if a required secret is missing.

## 3. Render

`render.yaml` describes a managed PostgreSQL database, the API and the dashboard as Docker web services.

1. Push the repository to GitHub.
2. In Render: **New > Blueprint**, choose the repository. Render reads `render.yaml`.
3. Enter `ADMIN_EMAIL` and `ADMIN_PASSWORD` when asked; `JWT_SECRET` is generated, `DATABASE_URL` is wired from the database.
4. Deploy. The API container runs migrations, creates the admin, then starts. Health check: `/ready` (API) and `/_stcore/health` (dashboard).
5. Open the dashboard URL and sign in with the admin you entered.

Notes for the free plan: services sleep when idle (the first request after a pause is slow); free web services cannot run a pre-deploy command, which is why migrations run inside the container's start command. The scheduler runs inside the API (`SCHEDULER_IN_API=true`), so do not raise `WEB_CONCURRENCY` above 1 there, or each worker starts its own scheduler. The MLflow registry lives in the container's `/tmp`, so it is rebuilt after each deploy by the nightly jobs or **Models & workflows > Run now**; for a permanent registry use the Docker Compose deployment or a dedicated MLflow server. If the dashboard cannot reach the API through Render's internal address, set `API_URL` on the dashboard to the API's public `https://` URL. Automatic deploys after green CI: add the deploy hook URLs as `RENDER_API_DEPLOY_HOOK` and `RENDER_DASHBOARD_DEPLOY_HOOK` repository secrets (`.github/workflows/deploy-render.yml`).

## Environment variables

| Variable | Used by | Default | Meaning |
| --- | --- | --- | --- |
| `DATABASE_URL` | API, scheduler | `sqlite:///./shopsense.db` | Database. `postgres://` and `postgresql://` URLs are converted to the psycopg driver. |
| `JWT_SECRET` | API | dev value | Token signing key; production refuses to start unless it is 32+ characters. |
| `JWT_EXPIRES_MINUTES` | API | `120` | Sign-in lifetime. |
| `ENVIRONMENT` | API | `development` | `production` enables the secret check and blocks demo seeding. |
| `CORS_ORIGINS` | API | `http://localhost:8501` | Browser origins allowed to call the API (comma-separated). |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | API start | none | Create the first admin if both are set. |
| `WEB_CONCURRENCY` | API container | `1` | Uvicorn worker processes. |
| `KEEP_ALIVE_SECONDS` | API container | `75` | How long Uvicorn keeps an idle client connection open. Keep it longer than the load balancer's idle timeout, or clients can reuse a connection the server is closing ("connection reset", found in the 500-user load test). |
| `PORT` | containers | 8000 / 8501 | Set by the hosting platform. |
| `LOG_DIR` | API, scheduler | `logs` | Folder for `shopsense.log` and `access.log` (rotated at 5 MB, 5 kept). |
| `LOG_LEVEL` | API, scheduler | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |
| `DASHBOARD_URL` | API | empty | Lets System status check the dashboard (`http://dashboard:8501` in Compose). |
| `MAX_RECORDS` | API | `250000` | Largest transaction count the deployment is sized and tested for. |
| `MLFLOW_ENABLED` | API, scheduler | `1` | `0` disables the registry; the API then trains in-process. |
| `MLFLOW_TRACKING_URI` | API, scheduler | `sqlite:///mlflow.db` | MLflow store; keep it separate from the shop database. |
| `MLFLOW_ARTIFACT_ROOT` | scheduler | `./mlruns` | Where model files are stored. |
| `SCHEDULER_IN_API` | API | `false` | Run the workflows inside the API process (single-process hosting). |
| `SHOPSENSE_BACKGROUND_REFRESH` | API | `1` | `0` recomputes stale analytics inside the request (tests only). |
| `SHOPSENSE_MIN_REFRESH_SECONDS` | API | `60` | Minimum gap between background refreshes of one analytics result. |
| `SHOPSENSE_MAX_AGE_SECONDS` | API | `21600` | After this, a stale result is recomputed in the request. |
| `SHOPSENSE_MODEL_REFRESH_SECONDS` | API | `900` | Minimum gap between in-API model rebuilds after new orders (the scheduler still retrains nightly). |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | API, scheduler | `20`, `20` | Database connections kept open per process, and extra ones allowed at peaks. Keep pool size × processes below the database's connection limit (PostgreSQL default 100). |
| `API_URL` / `API_HOSTPORT` | dashboard | `http://localhost:8000` | Where the dashboard finds the API (`API_HOSTPORT` is what Render provides). |

## Smoke test

After every deployment:

```bash
python -m deployment.smoke_test --api https://YOUR-API --dashboard https://YOUR-DASHBOARD --email ADMIN --password '...'
```

It checks `/ready`, `/health` (version), Swagger, admin sign-in, that a protected route rejects anonymous calls, System status, Executive KPIs, Live KPIs and the dashboard health, and exits non-zero on any failure.

## Upgrades and rollback

1. `git pull` (or merge to `main` for Render), then rebuild: `docker compose -f deployment/docker-compose.prod.yml --env-file deployment/.env up -d --build`.
2. Migrations run automatically at API start (`alembic upgrade head`). Every migration since 0002 checks before changing anything, so re-running is safe.
3. Run the smoke test.
4. **Rollback:** check out the previous tag/commit and rebuild. If a migration must be undone: `docker compose ... exec api alembic downgrade -1`. A bad model is rolled back in MLflow by moving the `production` alias to the previous version (MLflow UI > model > version > aliases).

## Backups

`sh deployment/backup.sh` writes a compressed PostgreSQL dump and an MLflow registry archive to `backups/` and removes files older than 30 days. Run it daily (cron: `30 1 * * * cd /srv/ShopSense && sh deployment/backup.sh`). Restore instructions are at the top of the script. Test a restore monthly (see the Operations manual). On Render, use the database's built-in backups.

## Sizing

Measured: 106,844 transactions on 2 CPU cores with SQLite processed every pipeline within its limit, using about 850 MB of memory at peak (`reports/MILESTONE4_EVALUATION.md`). Recommended for production: 2 vCPU, 2 GB RAM, PostgreSQL, `WEB_CONCURRENCY=2`.

Concurrent users, measured with Locust on the same 2-core machine (API with 2 workers, SQLite, and Locust itself), steady state, analytics requests:

| Users | Requests/s | p50 | p95 | Errors |
| --- | --- | --- | --- | --- |
| 100 | 16 | 28 ms | 180 ms | 0% |
| 250 | 40 | 33 ms | 265 ms | 0% |
| 500 | 70 | 210 ms | 2.6 s | 0% |

At 500 users the API used about 180% of the 200% CPU available, so requests queued for CPU; nothing failed. Each request costs roughly 25 ms of CPU on average, so 500 users (about 70 requests/s) keep close to two cores busy. To stay under 300 ms at 500 users, give the API about 4 vCPU (`WEB_CONCURRENCY=4`) and run PostgreSQL on its own server; this is an estimate from the measurements above, so re-run the load test on the target server before relying on it (`python -m scripts.evaluate_milestone4 --stages load --api https://… --users 500`). Sign-ins are slower on purpose (480,000-round password hashing) and use at most half the cores, so a burst of hundreds of sign-ins queues for a while without slowing the dashboards.
