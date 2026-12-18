# Shared settings for the deploy and backup scripts. Sourced, never run on its own.
# Placeholders: change these four lines if the server uses other names (docs/DEPLOYMENT.md).
# shellcheck shell=bash
# The variables below are used by the scripts that source this file.
# shellcheck disable=SC2034

STORE_USER=store
STORE_HOME=/srv/store
STORE_DOMAIN=staging.example.com
ENV_FILE=/etc/store/store.env

APP_DIR="$STORE_HOME/app"
VENV="$STORE_HOME/venv"
BACKUP_DIR="$STORE_HOME/backups"
SERVICES=(store-gunicorn.service store-celery-worker.service store-celery-beat.service)
# For stopping the site completely: with the socket running, a visitor would start Gunicorn again.
SITE_UNITS=(store-gunicorn.socket "${SERVICES[@]}")
export DJANGO_SETTINGS_MODULE=config.settings.staging

log() {
    printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"
}

die() {
    log "ERROR: $*" >&2
    exit 1
}

require_store_user() {
    [[ "$(id -un)" == "$STORE_USER" ]] || die "Run this as $STORE_USER: sudo -u $STORE_USER bash $0"
}

# Load the secrets file into the environment. Values must not contain spaces, quotes, $ or
# backslashes, because systemd reads the same file (see .env.example).
load_env() {
    [[ -r "$ENV_FILE" ]] || die "Can't read $ENV_FILE."
    set -a
    # shellcheck source=/dev/null
    . "$ENV_FILE"
    set +a
}

# Write MySQL credentials to a private temporary file, so the password never appears in a
# command line (other users can see those with ps). Prints the file name.
mysql_options_file() {
    local file
    file="$(mktemp)"
    chmod 600 "$file"
    printf '[client]\nuser=%s\npassword=%s\nhost=%s\nport=%s\n' \
        "$DB_USER" "$DB_PASSWORD" "${DB_HOST:-127.0.0.1}" "${DB_PORT:-3306}" >"$file"
    printf '%s' "$file"
}
