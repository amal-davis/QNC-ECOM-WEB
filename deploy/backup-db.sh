#!/usr/bin/env bash
# Dump the database to $BACKUP_DIR as a compressed file, and print its name.
#   sudo -u store bash /srv/store/app/deploy/backup-db.sh [label]
# The label goes into the file name, such as "nightly" or "pre-deploy".
set -Eeuo pipefail

# shellcheck source=deploy/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_store_user
load_env

label="${1:-manual}"
[[ "$label" =~ ^[a-z0-9-]+$ ]] || die "The label may contain only a-z, 0-9 and -."

umask 077
mkdir -p "$BACKUP_DIR"
file="$BACKUP_DIR/${DB_NAME}-$(date -u '+%Y%m%dT%H%M%SZ')-${label}.sql.gz"

options="$(mysql_options_file)"
trap 'rm -f "$options" "$file.part"' EXIT

# --single-transaction: a consistent copy without locking the site.
# --no-tablespaces: not needed, and it would need an extra privilege.
mysqldump --defaults-extra-file="$options" --single-transaction --triggers \
    --no-tablespaces --set-gtid-purged=OFF "$DB_NAME" | gzip -9 >"$file.part"
gzip -t "$file.part"
mv "$file.part" "$file"
printf '%s\n' "$file"
