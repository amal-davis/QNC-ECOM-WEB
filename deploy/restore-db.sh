#!/usr/bin/env bash
# Replace the database with a backup. Stops the site while it runs.
#   sudo -u store bash /srv/store/app/deploy/restore-db.sh /srv/store/backups/FILE.sql.gz
# To restore a copy from the backup bucket, download it first (docs/DEPLOYMENT.md).
set -Eeuo pipefail

# shellcheck source=deploy/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_store_user
load_env

backup="${1:-}"
[[ -n "$backup" ]] || die "Usage: bash $0 /path/to/backup.sql.gz"
[[ -r "$backup" ]] || die "Can't read $backup."
gzip -t "$backup" || die "$backup is not a complete gzip file."

log "This replaces EVERY table in the database '$DB_NAME' with the contents of:"
log "  $backup"
read -r -p "Type the database name ($DB_NAME) to continue: " answer
[[ "$answer" == "$DB_NAME" ]] || die "Cancelled. Nothing was changed."

log "Saving the current database first, in case you need it back."
safety="$(bash "$APP_DIR/deploy/backup-db.sh" before-restore)"
log "Saved: $safety"

options="$(mysql_options_file)"
trap 'rm -f "$options"' EXIT

log "Stopping the site and background jobs."
sudo -n /usr/bin/systemctl stop "${SITE_UNITS[@]}"
trap 'rm -f "$options"; log "The site is still stopped. When the database is fixed, run: sudo -n /usr/bin/systemctl start ${SITE_UNITS[*]}"' ERR

# Recreate the database, so tables added after the backup are gone too.
mysql --defaults-extra-file="$options" -e \
    "DROP DATABASE \`$DB_NAME\`; CREATE DATABASE \`$DB_NAME\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
gzip -dc "$backup" | mysql --defaults-extra-file="$options" "$DB_NAME"
log "Database restored."

trap 'rm -f "$options"' ERR
sudo -n /usr/bin/systemctl start "${SITE_UNITS[@]}"
log "Site started. Check it, then check that the code matches the backup (docs/DEPLOYMENT.md, Rollback)."
