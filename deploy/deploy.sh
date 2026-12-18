#!/usr/bin/env bash
# Deploy the latest develop branch to staging. Run it as the store user:
#   sudo -u store bash /srv/store/app/deploy/deploy.sh
#
# Steps: pull develop, install requirements, check settings, back up the database, migrate,
# collect static files, restart the services and check /healthz/. It stops at the first
# failure and prints the commit that was live before, for a rollback (docs/DEPLOYMENT.md).
set -Eeuo pipefail

# shellcheck source=deploy/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
BRANCH=develop
LOCK_FILE="$STORE_HOME/deploy.lock"

require_store_user

# Only one deploy at a time. The lock is released when this script ends, however it ends.
exec 9>"$LOCK_FILE"
flock -n 9 || die "Another deploy is running. Wait for it to finish."

cd "$APP_DIR"
load_env

previous="$(git rev-parse HEAD)"
step="starting"
trap 'log "FAILED while $step. Later steps did not run."; log "Commit before this deploy: $previous"; log "To roll back, see docs/DEPLOYMENT.md, section Rollback."' ERR

log "Commit before this deploy: $previous"

step="pulling $BRANCH"
[[ -z "$(git status --porcelain --untracked-files=no)" ]] \
    || die "The server copy has local changes. Remove them first (git status)."
git fetch --prune origin "$BRANCH"
git checkout --quiet "$BRANCH"
git merge --ff-only --quiet "origin/$BRANCH"
current="$(git rev-parse HEAD)"
log "Deploying $current"
git log --oneline "$previous..$current" | sed 's/^/    /'

step="installing requirements"
"$VENV/bin/pip" install --quiet --require-virtualenv -r requirements.txt
if [[ -f requirements-planner.txt ]]; then
    "$VENV/bin/pip" install --quiet --require-virtualenv -r requirements-planner.txt
fi

step="checking the settings"
"$VENV/bin/python" manage.py check --deploy --fail-level ERROR

step="backing up the database"
backup="$(bash "$APP_DIR/deploy/backup-db.sh" pre-deploy)"
log "Database backed up to $backup"

step="migrating the database"
"$VENV/bin/python" manage.py migrate --noinput

step="collecting static files"
"$VENV/bin/python" manage.py collectstatic --noinput --verbosity 0

step="restarting the services"
sudo -n /usr/bin/systemctl restart "${SERVICES[@]}"

step="checking /healthz/"
for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if curl --fail --silent --show-error --max-time 5 \
        --resolve "$STORE_DOMAIN:443:127.0.0.1" "https://$STORE_DOMAIN/healthz/" >/dev/null; then
        log "Deployed $current. /healthz/ is OK."
        log "Commit before this deploy: $previous"
        exit 0
    fi
    log "/healthz/ not ready yet (attempt $attempt of 10)."
    sleep 3
done
false
