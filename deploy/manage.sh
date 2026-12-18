#!/usr/bin/env bash
# Run a Django management command on the server, with the secrets file loaded.
#   sudo -u store bash /srv/store/app/deploy/manage.sh createsuperuser
#   sudo -u store bash /srv/store/app/deploy/manage.sh showmigrations
set -Eeuo pipefail

# shellcheck source=deploy/common.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_store_user
load_env
cd "$APP_DIR"
exec "$VENV/bin/python" manage.py "$@"
