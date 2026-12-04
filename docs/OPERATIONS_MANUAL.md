# Operations manual

How to keep ShopSense healthy once it is deployed: routine checks, the scheduled workflows, logs, and what to do when something goes wrong. Commands assume the production Docker Compose deployment; prefix them with `docker compose -f deployment/docker-compose.prod.yml --env-file deployment/.env exec api` (shortened below to `exec api`). Locally, run them directly.

## Where to look

| What | Where |
| --- | --- |
| Health of every component | Dashboard **System status** (refreshes every 30 s), or `GET /api/system-status` |
| Model health (MAE, accuracy, AUC, hit rate) | **System status > Analytical validation**, `GET /api/monitoring/models` |
| Workflow runs and success rate | **Models & workflows > Workflows**, `GET /api/workflows` |
| Model versions | **Models & workflows > Model registry**, MLflow UI on port 5000 |
| Logs | `logs/shopsense.log`, `logs/access.log`, **System status > Recent application log** |
| Liveness / readiness | `GET /health`, `GET /ready` |

## Scheduled workflows

| Job | Schedule (UTC) | What it does | If it fails |
| --- | --- | --- | --- |
| `refresh_snapshots` | every 10 minutes | recompute every analytics result for the marketplace and each vendor | dashboards keep the last result and show "N orders behind"; see runbook 3 |
| `data_quality` | every hour | negative stock, order totals vs lines, orders without lines, stock ledger vs stock, products without inventory | findings are in its metrics; a non-zero count is a data problem, see runbook 6 |
| `retrain_forecast` | daily 02:00 | train, log and register InventoryForecast; promote only if as good | production model stays in place |
| `retrain_churn` | daily 02:30 | same for ChurnRisk | production model stays in place |
| `evaluate_models` | daily 03:00 | log segmentation and recommender quality | no impact on users |
| `monitor_models` | daily 03:30 | measure model health on recent weeks; retrain the forecast at once if "Retraining required" | see runbook 4 |
| `scheduled_reports` | daily 06:00 | write Excel and PDF business reports to `reports/generated/` (last 7 kept) | download reports on demand instead |

Every run is stored in `workflow_runs` with status, attempts, duration and message; failures are retried twice with exponential backoff. Run any job now: `exec api python -m app.scheduler --run JOB` (or `--run all`), or **Models & workflows > Run now**. List them: `python -m app.scheduler --list`.

## Daily

1. Open **System status**. Overall should be OK. Anything amber or red: follow the runbook below.
2. Check **Analytical validation**: every model Healthy. "Watch" two days in a row: read runbook 4.
3. Check **Models & workflows > Workflows**: no failed runs in the last 24 hours.
4. Glance at the **Executive dashboard** for unusual numbers (a sudden drop can be a data problem, not a business one).
5. Scan `logs/shopsense.log` for `level=ERROR` and `event=slow_request`: `grep -E "level=ERROR|slow_request" logs/shopsense.log | tail`.

## Weekly

1. Confirm backups exist for each day (`ls backups/`); see the Deployment guide.
2. Validate the APIs: `python -m deployment.smoke_test --api ... --email ... --password ...` (exit code 0).
3. Review the **Models & workflows > Model registry**: if a challenger has beaten production twice, consider promoting it after checking its metrics.
4. Read acceptance-testing comments (**Acceptance testing > Results**) and plan fixes.
5. Check disk space for the database, `mlruns/` and `logs/` (logs rotate at 5 MB × 5 files each).

## Monthly

1. **Performance test** on a copy of production data or the 100k demo set: `python -m scripts.evaluate_milestone4 --stages scale` and, with the API running, `--stages load`. Compare with the previous month (`reports/MILESTONE4_EVALUATION.md`).
2. **Restore test**: restore last night's backup into a scratch database and run the smoke test against it.
3. **Retrain review**: compare this month's model metrics with last month's in the MLflow UI.
4. Rotate secrets if your policy requires (`JWT_SECRET` signs everyone out; `ADMIN_PASSWORD` only affects bootstrap).
5. Update dependencies on a branch, run `pytest -q`, then deploy.
6. Regenerate and validate documentation: `python -m scripts.build_api_docs` and `python -m scripts.validate_docs`.

## Logs

* `logs/shopsense.log`: application events in `key=value` form, for example `event=api_start version=1.0.0`, `workflow refresh_snapshots success in 35500 ms`, `event=slow_request method=GET path=/api/executive status=200 ms=1203.4`, `event=server_error ...`.
* `logs/access.log`: one line per request: method, path, status, milliseconds, process id. Tokens, passwords and query strings are never logged.
* Both rotate at 5 MB and keep 5 old files. Containers also print the application log to standard output, so `docker compose logs api` and Render's log view show it.
* Level: `LOG_LEVEL` (`INFO` by default; `DEBUG` for investigations).

## Runbooks

**1. API is down or `/ready` fails.** Check `docker compose ps`; read `docker compose logs api --tail 100`. Most common causes: database unreachable (check the `db` container and `DATABASE_URL`), a missing secret in production (`JWT_SECRET` too short), a failed migration (fix, then restart). Restart: `docker compose ... restart api`.

**2. Pages are slow.** Look for `event=slow_request` in the log and note which path. Check **System status > Analytics snapshots**; if hundreds of orders behind, run `refresh_snapshots`. Check CPU and memory (`docker stats`). Raise `WEB_CONCURRENCY` if CPU allows. Reference: p95 169 ms at 25 users and the Milestone 4 load results.

**3. A workflow failed.** Open **Models & workflows > Workflows**; the message shows the error. Fix the cause, then run the job now. Two failures in a row of `refresh_snapshots` usually mean the database was unavailable.

**4. A model shows Watch or Retraining required.** `monitor_models` already retrains the forecast when it is "Retraining required". Otherwise run `retrain_forecast` / `retrain_churn`. If the new version is kept as challenger, the data itself may have changed (a new category, a promotion): check **data_quality**, then review in the MLflow UI. To roll back, move the `production` alias to the previous version.

**5. Wrong numbers on a dashboard.** Compare with **Live KPIs** (always exact). If only a snapshot panel differs, it is behind: run `refresh_snapshots`. If live numbers are wrong, run `data_quality` and inspect the order in question.

**6. `data_quality` reports issues.** `negative_stock` or `ledger_mismatch`: a manual stock edit bypassed the ledger; correct the stock through **Inventory** so a movement is recorded. `order_total_mismatch` or `orders_without_items`: a failed import; investigate the affected orders before reporting on them.

**7. Disk full.** Remove old files in `reports/generated/` and `backups/`, prune Docker images (`docker image prune`), and check that log rotation is working.

**8. Restore from backup.** Stop the API and scheduler, restore the SQL dump (command at the top of `deployment/backup.sh`), unpack the MLflow archive into the `mlflow` volume, start everything, run the smoke test.
