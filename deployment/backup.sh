#!/usr/bin/env sh
# Back up the production database and the MLflow registry (run from the repository root).
#   sh deployment/backup.sh            -> backups/shopsense-YYYYmmdd-HHMM.sql.gz and mlflow-....tar.gz
# Restore: gunzip -c FILE.sql.gz | docker compose -f deployment/docker-compose.prod.yml exec -T db psql -U shopsense shopsense
set -eu
COMPOSE="docker compose -f deployment/docker-compose.prod.yml --env-file deployment/.env"
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p backups
$COMPOSE exec -T db pg_dump -U shopsense --clean --if-exists shopsense | gzip > "backups/shopsense-$STAMP.sql.gz"
$COMPOSE exec -T api tar -czf - -C /mlflow . > "backups/mlflow-$STAMP.tar.gz"
find backups -name '*.gz' -mtime +30 -delete
echo "Backups written to backups/ (files older than 30 days removed)"
