#!/usr/bin/env bash
# The nightly backup, run by store-backup.timer: dump the database, copy it to the backup
# bucket, delete copies older than 30 days there, and keep 7 days of local copies.
set -Eeuo pipefail

# shellcheck source=deploy/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_store_user
load_env

file="$(bash "$APP_DIR/deploy/backup-db.sh" nightly)"
log "Database dumped to $file"

"$VENV/bin/python" "$APP_DIR/deploy/offsite_backup.py" upload "$file"
"$VENV/bin/python" "$APP_DIR/deploy/offsite_backup.py" prune --keep-days 30

# Local copies are only for quick restores. The bucket keeps the 30 days.
find "$BACKUP_DIR" -maxdepth 1 -name '*.sql.gz' -mtime +7 -print -delete
log "Nightly backup finished."
