# Deployment: staging on Ubuntu 24.04

This guide sets up the staging server from nothing, then covers deploying updates, rolling
back, backups and restores. It is written for someone doing it for the first time: run the
commands in order and check each result before going on.

Commands start with `sudo` where they need root. Everything else runs as your own admin user,
or as the app user through `sudo -u store`.

## What you end up with

| Part | Where | Notes |
|---|---|---|
| Code | `/srv/store/app` | A Git checkout of the `develop` branch |
| Python packages | `/srv/store/venv` | Python 3.12 |
| Secrets | `/etc/store/store.env` | Readable by the `store` user only |
| Local backups | `/srv/store/backups` | 7 days. The backup bucket keeps 30 days |
| Django | Gunicorn on the Unix socket `/run/store/gunicorn.sock` | Only Nginx can connect |
| Background jobs | One Celery worker and one Celery beat | |
| Database | MySQL 8.4 LTS on 127.0.0.1:3306 | From MySQL's own APT repository |
| Cache and broker | Redis on 127.0.0.1:6379 | With a password |
| Web server | Nginx, HTTPS from Let's Encrypt | Staging: password on every page, and noindex |
| Uploads | Two S3-compatible buckets: public and private | Plus a third bucket for backups |

Everything runs as the `store` user, except Nginx, MySQL and Redis, which run as their own
system users. No part of the site runs as root.

## Placeholders

The files in `deploy/` use these names. Replace them everywhere before you start, or create
things with exactly these names.

| Placeholder | Meaning | Found in |
|---|---|---|
| `staging.example.com` | The staging domain | `deploy/nginx/store-staging.conf`, `deploy/common.sh`, the secrets file |
| `store` | The Linux user the site runs as | `deploy/systemd/*`, `deploy/sudoers/store-deploy`, `deploy/common.sh` |
| `/srv/store` | That user's home: code, Python packages, backups | `deploy/systemd/*`, `deploy/nginx/store-staging.conf`, `deploy/common.sh` |
| `YOUR-GITHUB-ACCOUNT` | The GitHub account or organisation that owns the repositories | This guide |
| `QNC-ECOM-WEB` | This repository | This guide |
| `COMMIT-HASH` | The full planner commit hash Akhil gives with each release | `requirements-planner.txt` |
| `you@example.com` | Your email, for Let's Encrypt expiry notices | This guide |

To list every place in the code: `grep -rn "staging.example.com\|/srv/store" deploy/`.

## Before you start

You need:

1. **An Ubuntu 24.04 server** with at least 2 GB of memory, and its IP address. You get a root
   password or root SSH key from the hosting company.
2. **The domain.** In the domain's DNS, create an `A` record for `staging.example.com`
   pointing at the server's IP address (and an `AAAA` record if the server has IPv6). Check it
   from your computer with `nslookup staging.example.com`. Wait until it shows the right IP.
3. **Three S3-compatible buckets** (Amazon S3, Cloudflare R2, DigitalOcean Spaces or similar),
   created in step 8.
4. **Admin access to both GitHub repositories**, to add deploy keys in step 7.
5. **An SSH key on your own computer.** If you don't have one: `ssh-keygen -t ed25519`.

## 1. First login and a non-root admin user

From your computer:

```bash
ssh root@SERVER_IP
```

On the server, update everything and turn on automatic security updates:

```bash
apt update && apt full-upgrade -y
apt install -y unattended-upgrades
dpkg-reconfigure -plow unattended-upgrades     # answer Yes
timedatectl set-timezone Asia/Kolkata
```

Create your own admin user (replace `yourname`), give it sudo, and copy root's SSH key to it:

```bash
adduser yourname
usermod -aG sudo yourname
rsync --archive --chown=yourname:yourname ~/.ssh /home/yourname
```

**Open a second terminal on your computer** and check that you can log in as that user and use
sudo, before you lock root out:

```bash
ssh yourname@SERVER_IP
sudo whoami      # prints: root
```

Then turn off root login and password login. Still on the server:

```bash
sudo tee /etc/ssh/sshd_config.d/90-hardening.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
EOF
sudo sshd -t && sudo systemctl reload ssh
```

From now on, log in as `yourname`. Keep the first terminal open until you have checked that a
new login still works.

## 2. Firewall

Allow only SSH, HTTP and HTTPS. MySQL and Redis are never reachable from outside.

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable          # answer y
sudo ufw status          # shows OpenSSH, 80 and 443 only
```

## 3. MySQL 8.4 LTS from MySQL's APT repository

Ubuntu 24.04's own `mysql-server` package is 8.0. The site needs 8.4 LTS, so add MySQL's
repository first.

1. On your computer, open https://dev.mysql.com/downloads/repo/apt/ and note the file name of
   the current `mysql-apt-config_*_all.deb`.
2. On the server (replace the file name):

   ```bash
   cd /tmp
   wget https://dev.mysql.com/get/mysql-apt-config_0.8.XX-1_all.deb
   sudo apt install -y ./mysql-apt-config_0.8.XX-1_all.deb
   ```

   A menu opens. Choose **MySQL Server & Cluster**, then **mysql-8.4-lts**, then **OK**.
3. Install the server and the client library:

   ```bash
   sudo apt update
   sudo apt install -y mysql-server libmysqlclient-dev
   ```

   It asks for a **root password**. Choose a strong one and keep it in your password manager.
4. Check the version and where it came from:

   ```bash
   mysql --version                    # must show 8.4.x
   apt policy mysql-server | head -5  # must show repo.mysql.com
   ```

5. Listen on this server only. Open the config file:

   ```bash
   sudo nano /etc/mysql/mysql.conf.d/mysqld.cnf
   ```

   Under `[mysqld]`, add the line `bind-address = 127.0.0.1`. Save, then:

   ```bash
   sudo systemctl restart mysql
   sudo ss -ltnp | grep 3306          # must show 127.0.0.1:3306 only
   ```

6. Create the database and its user. Make a password of letters and digits only:
   `openssl rand -hex 24`. Then:

   ```bash
   sudo mysql -u root -p
   ```

   ```sql
   CREATE DATABASE qnc_ecom CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
   CREATE USER 'qnc_ecom'@'127.0.0.1' IDENTIFIED BY 'THE-PASSWORD';
   GRANT ALL PRIVILEGES ON qnc_ecom.* TO 'qnc_ecom'@'127.0.0.1';
   EXIT;
   ```

   This user can only reach the `qnc_ecom` database. It can drop and recreate it, which the
   restore script needs.

## 4. Redis, on this server only, with a password

```bash
sudo apt install -y redis-server
sudo nano /etc/redis/redis.conf
```

Check or set these lines (search with Ctrl+W):

```
bind 127.0.0.1 -::1
protected-mode yes
supervised systemd
requirepass A-LONG-PASSWORD
```

Make the password with `openssl rand -hex 32`. Leave `maxmemory-policy` at its default
(`noeviction`): Celery's queue lives in the same Redis and must never be evicted. Then:

```bash
sudo systemctl restart redis-server
sudo ss -ltnp | grep 6379          # must show 127.0.0.1 and ::1 only
redis-cli -a A-LONG-PASSWORD ping  # prints PONG
```

## 5. Nginx, Certbot and build tools

```bash
sudo apt install -y nginx certbot apache2-utils git curl \
    python3.12-venv python3-dev build-essential pkg-config
nginx -v                           # 1.24 on Ubuntu 24.04
```

## 6. The app user and folders

```bash
sudo adduser --system --group --home /srv/store --shell /usr/sbin/nologin store
sudo chmod 711 /srv/store
sudo install -d -m 700 -o store -g store /srv/store/backups /srv/store/.ssh
```

`711` lets Nginx reach the static files inside without listing the folder.

## 7. Two read-only deploy keys

A GitHub deploy key gives access to **one repository only**, and GitHub refuses to add the same
key to a second repository. The server needs two: one to pull this repository, and one for
pip to install the pinned planner. Each key gets its own name in the SSH config, so Git and
pip know which key to use for which repository.

1. Make both keys, as the `store` user, without a passphrase (the deploy script runs unattended):

   ```bash
   sudo -u store ssh-keygen -t ed25519 -N "" -C "staging: store repo" -f /srv/store/.ssh/store_repo
   sudo -u store ssh-keygen -t ed25519 -N "" -C "staging: planner repo" -f /srv/store/.ssh/planner_repo
   ```

2. Tell SSH which key goes with which name:

   ```bash
   sudo -u store tee /srv/store/.ssh/config >/dev/null <<'EOF'
   Host github.com-store
       HostName github.com
       User git
       IdentityFile /srv/store/.ssh/store_repo
       IdentitiesOnly yes

   Host github.com-planner
       HostName github.com
       User git
       IdentityFile /srv/store/.ssh/planner_repo
       IdentitiesOnly yes
   EOF
   sudo chmod 600 /srv/store/.ssh/config
   ```

3. Trust GitHub's server key, and check it:

   ```bash
   sudo -u store sh -c 'ssh-keyscan github.com >> /srv/store/.ssh/known_hosts'
   sudo -u store ssh-keygen -lf /srv/store/.ssh/known_hosts
   ```

   Compare the printed fingerprints with
   https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints.
   If any differ, stop and ask for help.

4. Add the keys on GitHub. Print each public key:

   ```bash
   sudo cat /srv/store/.ssh/store_repo.pub
   sudo cat /srv/store/.ssh/planner_repo.pub
   ```

   - In **this** repository: **Settings → Deploy keys → Add deploy key**. Title
     `staging server`, paste `store_repo.pub`, and leave **Allow write access unticked**.
   - In the **planner** repository, do the same with `planner_repo.pub`. Akhil, or whoever
     administers that repository, does this step.

5. Test both. Each should say "successfully authenticated" and name its repository:

   ```bash
   sudo -u store ssh -T git@github.com-store
   sudo -u store ssh -T git@github.com-planner
   ```

6. Get the code:

   ```bash
   sudo -u store git clone --branch develop \
       git@github.com-store:YOUR-GITHUB-ACCOUNT/QNC-ECOM-WEB.git /srv/store/app
   sudo chmod 755 /srv/store/app
   ```

The planner is pinned in `requirements-planner.txt` in this repository (see "Installing the
planner" below). Its line uses the `github.com-planner` name, so pip uses the planner key.

## 8. Buckets

Create three buckets. Names below are examples.

| Bucket | Holds | Public access |
|---|---|---|
| `store-staging-public` | Product, banner and room images | Read-only, for everyone |
| `store-staging-private` | CVs, invoices, receipt vouchers | **None. Blocked.** |
| `store-staging-backups` | Nightly database backups | **None. Blocked.** |

**Public bucket.** Allow public reading of objects, and nothing else. On Amazon S3: turn off
"Block all public access" for this bucket only, then add a bucket policy allowing
`s3:GetObject` for everyone on `arn:aws:s3:::store-staging-public/*`. If you put a CDN in
front, set `S3_PUBLIC_DOMAIN` to its domain.

**Public bucket CORS (needed by the 3D planner and the product page's 3D viewer, C13 in
`INTEGRATION.md`).** Both fetch `.glb` models from the bucket, or from its CDN domain, so the
bucket must allow `GET` (and `HEAD`) from the store's own domains, and only those. Without this rule no model loads. On Amazon S3, in the bucket's
**Permissions → Cross-origin resource sharing (CORS)**:

```json
[
  {
    "AllowedOrigins": ["https://staging.example.com"],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 3600
  }
]
```

Add the production address (`https://` and the production domain) to `AllowedOrigins` when
production is set up. On other providers, set the same rule in their CORS settings. If a CDN
sits in front, make it pass on the `Origin` request header and the CORS response headers, or
it will cache a response without them.

**3D models and thumbnails (C13).** The planner puts models at `planner/models/<sha256>.glb` and
thumbnails at `planner/thumbs/<sha256>.webp`, with
`Cache-Control: public, max-age=31536000, immutable`: a changed file gets a new name, so
browsers may keep each one for a year.

**AVIF pictures.** The home page uses `.avif` pictures, with WebP for older browsers. Check that Nginx knows the type: `grep avif /etc/nginx/mime.types` must show `image/avif`. If it shows nothing, add `image/avif avif;` beside `image/webp` in that file, then `sudo nginx -t` and reload.

**3D model content types.** The site uploads `.glb` files as `model/gltf-binary` and `.usdz`
files as `model/vnd.usdz+zip` (`MODEL_CONTENT_TYPES` in `config/settings/base.py`), whatever
type the browser sends. The type is stored with the file at upload, so a model uploaded before
this change keeps its old type: **save it again** (upload the file again in the admin). A file
put in the bucket by hand needs its type set by hand. To check one:

```bash
curl -sI https://<public bucket or CDN address>/planner/models/<file>.glb | grep -i content-type
```

**Private bucket: block all public access.** These files are personal data. Only signed
links, made by the site after a permission check and valid for 5 minutes, may open them.

- On Amazon S3: in the bucket's **Permissions** tab, turn **Block all public access** on (all
  four boxes). Under **Object Ownership**, choose **Bucket owner enforced** (ACLs disabled).
  Add no bucket policy. Also check the account-level setting: **S3 → Block Public Access
  settings for this account** should be on.
- On other providers: keep the bucket private, don't enable any public URL (such as R2's
  `r2.dev` address), and don't put a CDN in front of it.
- Test it after step 13. Save a file, then try to open it without a signature:

  ```bash
  sudo -u store bash /srv/store/app/deploy/manage.sh shell -c \
    "from django.core.files.base import ContentFile; from django.core.files.storage import storages; \
     s = storages['private']; n = s.save('access-test.txt', ContentFile(b'test')); print(n); print(s.signed_url(n))"
  ```

  Open the printed signed link in a browser: it shows `test`. Then remove everything from `?`
  onwards and open it again: it **must** be refused (`AccessDenied`). If it opens, the bucket
  is public. Fix that before any real file is uploaded. Afterwards, delete the test file in
  the provider's console.

**Backup bucket.** Also block all public access. It needs its own key that reaches only this
bucket.

**Keys.** Make two access keys:

1. **Site key:** read, write, delete and list on the public and private buckets only.
2. **Backup key:** read, write, delete and list on the backup bucket only.

## 9. The secrets file

```bash
sudo install -d -m 755 /etc/store
sudo install -m 600 -o store -g store /dev/null /etc/store/store.env
sudo nano /etc/store/store.env
```

Copy `.env.example` from the repository into it, then fill in every line for the server. Write
each value plainly: no quotes, spaces, `$` or backslashes.

```ini
SECRET_KEY=                       # openssl rand -base64 48 | tr -d '/+=' | head -c 64
ALLOWED_HOSTS=staging.example.com
CSRF_TRUSTED_ORIGINS=https://staging.example.com
SECURE_HSTS_SECONDS=3600
ADMIN_URL=                        # such as staff-7f3k9q/ : hard to guess, ending in /
LOG_LEVEL=INFO

DB_NAME=qnc_ecom
DB_USER=qnc_ecom
DB_PASSWORD=                      # from step 3
DB_HOST=127.0.0.1
DB_PORT=3306

REDIS_CACHE_URL=redis://:REDIS-PASSWORD@127.0.0.1:6379/0
CELERY_BROKER_URL=redis://:REDIS-PASSWORD@127.0.0.1:6379/1

S3_ENDPOINT_URL=                  # leave out for Amazon S3
S3_REGION=ap-south-1
S3_ACCESS_KEY_ID=                 # site key
S3_SECRET_ACCESS_KEY=
S3_PUBLIC_BUCKET=store-staging-public
S3_PUBLIC_DOMAIN=                 # CDN domain, or leave out
S3_PRIVATE_BUCKET=store-staging-private

BACKUP_S3_ENDPOINT_URL=           # leave out for Amazon S3
BACKUP_S3_REGION=ap-south-1
BACKUP_S3_ACCESS_KEY_ID=          # backup key
BACKUP_S3_SECRET_ACCESS_KEY=
BACKUP_S3_BUCKET=store-staging-backups

EMAIL_URL=smtp+tls://SMTP-USER:SMTP-PASSWORD@smtp.example.com:587   # password reset emails
DEFAULT_FROM_EMAIL=QNC Interior <no-reply@staging.example.com>

PLANNER_ENABLED=False
SELLER_STATE_CODE=32
SHOW_SAMPLE_CONTENT=True          # staging only; production refuses to start if True
```

Remove the `#` comments, and any line you left empty. Don't add `MYSQL_ROOT_PASSWORD` or
`REDIS_PORT`: they are for local Docker only. Then check that only `store` can read the file:

```bash
sudo ls -l /etc/store/store.env     # -rw------- 1 store store
```

## 10. Install the site

```bash
sudo -u store python3.12 -m venv /srv/store/venv
sudo -u store /srv/store/venv/bin/pip install --upgrade pip
sudo -u store /srv/store/venv/bin/pip install -r /srv/store/app/requirements.txt
sudo -u store bash /srv/store/app/deploy/manage.sh check --deploy
sudo -u store bash /srv/store/app/deploy/manage.sh migrate
sudo -u store bash /srv/store/app/deploy/manage.sh collectstatic --noinput
sudo -u store bash /srv/store/app/deploy/manage.sh createsuperuser
```

`check --deploy` shows two warnings, both expected (see "HSTS" below): `security.W005`
(includeSubDomains) and `security.W021` (preload). Any other warning or error must be fixed
first.

## 11. Services

```bash
sudo install -m 644 /srv/store/app/deploy/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemd-analyze verify /etc/systemd/system/store-*.service /etc/systemd/system/store-*.socket /etc/systemd/system/store-*.timer
```

`verify` should print nothing. Let the `store` user restart its own services, and nothing else:

```bash
sudo install -m 440 /srv/store/app/deploy/sudoers/store-deploy /etc/sudoers.d/store-deploy
sudo visudo -c                       # must say: parsed OK
```

Start everything, and start it again at every boot:

```bash
sudo systemctl enable --now store-gunicorn.socket store-gunicorn.service \
    store-celery-worker.service store-celery-beat.service
systemctl status store-gunicorn store-celery-worker store-celery-beat --no-pager
```

All three must say `active (running)`. There is exactly one beat service. Never start a second
beat on this or any other server that uses the same database: every scheduled task would run
twice.

## 12. The HTTPS certificate

The full Nginx site needs a certificate before it can start, and Let's Encrypt needs a web
server to prove you own the domain. So start with a temporary site that only answers Let's
Encrypt:

```bash
sudo mkdir -p /var/www/letsencrypt
sudo rm -f /etc/nginx/sites-enabled/default
sudo tee /etc/nginx/sites-available/store-acme >/dev/null <<'EOF'
server {
    listen 80;
    listen [::]:80;
    server_name staging.example.com;
    location /.well-known/acme-challenge/ { root /var/www/letsencrypt; }
    location / { return 404; }
}
EOF
sudo ln -s /etc/nginx/sites-available/store-acme /etc/nginx/sites-enabled/store-acme
sudo nginx -t && sudo systemctl reload nginx

sudo certbot certonly --webroot -w /var/www/letsencrypt -d staging.example.com \
    --email you@example.com --agree-tos --no-eff-email \
    --deploy-hook "systemctl reload nginx"
```

Certbot renews the certificate automatically (`systemctl list-timers | grep certbot`). The
full site keeps answering Let's Encrypt on port 80, so renewals keep working. Test a renewal
after step 13 with `sudo certbot renew --dry-run`.

## 13. The Nginx site

```bash
sudo rm /etc/nginx/sites-enabled/store-acme /etc/nginx/sites-available/store-acme
sudo cp /srv/store/app/deploy/nginx/store-proxy.conf /etc/nginx/snippets/store-proxy.conf
sudo cp /srv/store/app/deploy/nginx/store-staging.conf /etc/nginx/sites-available/store-staging
sudo ln -s /etc/nginx/sites-available/store-staging /etc/nginx/sites-enabled/store-staging
```

Create the staging password. Use a username such as `reviewer`; it asks for the password twice:

```bash
sudo htpasswd -c /etc/nginx/store-staging.htpasswd reviewer
sudo chown root:www-data /etc/nginx/store-staging.htpasswd
sudo chmod 640 /etc/nginx/store-staging.htpasswd
sudo nginx -t && sudo systemctl reload nginx
```

To add another person later, run the `htpasswd` line again **without** `-c` (with `-c`, it
replaces the file).

The upload limit (25 MB) is set in one place: `client_max_body_size` in
`deploy/nginx/store-staging.conf`.

**Compression.** Nginx compresses only `/static/`: CSS, JavaScript, SVG and JSON files of 1 KB
or more. Pages are never compressed, because they carry CSRF tokens and compression can leak
them (the BREACH attack). Ubuntu's `/etc/nginx/nginx.conf` has `gzip on;`, which covers HTML, so
keep the site's own `gzip off;`, and put both parts in the production site too. On a server that
is already set up, copy the file into place again (section 13), then check:

```bash
# Prints "content-encoding: gzip"
curl -s -o /dev/null -D - -u reviewer -H "Accept-Encoding: gzip" \
  https://staging.example.com/static/admin/css/base.css | grep -i content-encoding
# Prints nothing
curl -s -o /dev/null -D - -u reviewer -H "Accept-Encoding: gzip" \
  https://staging.example.com/ | grep -i content-encoding
```

**The visitor's IP address.** The login, register and password reset limits (PRD ACC-06) count
tries per IP address. Behind Nginx, Django reads the address **only** from the `X-Real-IP`
header (`TRUST_X_REAL_IP` in `config/settings/server.py`), never from `X-Forwarded-For`.
`store-proxy.conf` sets `proxy_set_header X-Real-IP $remote_addr;` for the app, which replaces
any `X-Real-IP` a browser sends, so a visitor cannot choose their own address. Keep that line
in every `location` that passes requests to Gunicorn, and do not put another proxy or CDN in
front of Nginx without changing this rule first (with a CDN, `$remote_addr` would be the CDN's
address). Gunicorn listens only on its Unix socket, so no request reaches Django without
passing Nginx.

## 14. Check that it works

From your computer:

```bash
curl -i https://staging.example.com/healthz/
```

It must answer `200` with `{"status": "ok"}`, without asking for a password. Then:

```bash
curl -I https://staging.example.com/                   # 401: the password is required
curl -I -u reviewer https://staging.example.com/       # 200, and X-Robots-Tag: noindex, nofollow
curl -I http://staging.example.com/                    # 301 to https://
curl -I https://staging.example.com/payments/webhook/razorpay/   # 404, no password asked
```

Open `https://staging.example.com/ADMIN_URL` (your value) in a browser and log in with the
superuser from step 10.

## 15. Nightly backups

The timer runs `deploy/nightly-backup.sh` at 02:30 India time. It:

1. dumps the database to `/srv/store/backups` (compressed),
2. copies it to the backup bucket,
3. deletes copies older than **30 days** from the bucket,
4. deletes local copies older than 7 days.

Turn it on, then run it once by hand to check:

```bash
sudo systemctl enable --now store-backup.timer
sudo systemctl start store-backup.service
journalctl -u store-backup --no-pager -n 20      # ends with "Nightly backup finished."
sudo -u store bash -c 'set -a; . /etc/store/store.env; set +a; /srv/store/venv/bin/python /srv/store/app/deploy/offsite_backup.py list'
```

The `list` command shows today's file in the bucket.

**Check backups weekly** until monitoring is set up: `systemctl list-timers store-backup.timer`
shows the last run, and `journalctl -u store-backup` shows its result. A failed backup sends
no alert yet.

For stronger protection, you can later give the backup key no delete permission and use a
30-day lifecycle rule on the bucket instead. Then remove the `prune` line from
`deploy/nightly-backup.sh`. That way, someone who breaks into the server can't delete the
backups.

---

# Day-to-day work

## Deploying an update

Merge the change into `develop` on GitHub, then on the server:

```bash
sudo -u store bash /srv/store/app/deploy/deploy.sh
```

It prints the commit that was live before. **Note it down.** Then it:

1. pulls `develop` (and refuses if someone changed files on the server),
2. installs the requirements (and `requirements-planner.txt`, if present),
3. checks the settings,
4. backs up the database to `/srv/store/backups/...-pre-deploy.sql.gz`,
5. runs the migrations,
6. collects static files,
7. restarts Gunicorn, the Celery worker and Celery beat,
8. checks `/healthz/` through Nginx, up to 10 times.

It stops at the first failure, says which step failed, and prints the previous commit again.
Only one deploy can run at a time; a second one stops straight away.

If you changed a file in `deploy/nginx/` or `deploy/systemd/`, copy it into place by hand as
in steps 11 and 13. The deploy script doesn't, because those files need root.

## Rollback

To go back to the commit that was live before (the deploy script printed it as
`Commit before this deploy`):

1. **Did the failed deploy run migrations?** Compare `git diff --stat PREVIOUS HEAD -- '*/migrations/*'`
   (run in `/srv/store/app` with `sudo -u store`). If it lists any file, restore the database
   first, using the `pre-deploy` backup the script made (see "Restoring a backup"). Old code
   on a newer database can fail, or quietly lose data.
2. Put the old code back:

   ```bash
   cd /srv/store/app
   sudo -u store git checkout --detach PREVIOUS
   sudo -u store /srv/store/venv/bin/pip install -r requirements.txt
   sudo -u store bash deploy/manage.sh collectstatic --noinput
   sudo systemctl restart store-gunicorn store-celery-worker store-celery-beat
   curl -s https://staging.example.com/healthz/
   ```

3. Fix the problem on `develop`. The next normal deploy moves the server back to `develop`
   by itself.

## When a migration fails halfway

MySQL can't undo table changes. Each `CREATE`, `ALTER` or `DROP` is saved the moment it runs,
even inside a transaction. If a migration has three steps and the third fails, the first two
stay done, and Django doesn't record the migration as applied. The deploy script stops at that
point, so the old code is still running against a partly changed database.

What to do:

1. **Don't run the deploy again yet.** It would fail at the same step, or hit the half-made
   changes.
2. Read the error. Note which migration failed (`app_label` and number):

   ```bash
   sudo -u store bash /srv/store/app/deploy/manage.sh showmigrations APP_LABEL
   ```

   The failed one shows `[ ]` (not applied).
3. Choose one way out:
   - **Restore (simplest, and the right choice on staging).** Restore the `pre-deploy` backup
     the script just made ("Restoring a backup"), then roll back the code ("Rollback"). Fix the
     migration on `develop` and deploy again.
   - **Fix forward (only if you know exactly what ran).** Look at the tables with
     `SHOW CREATE TABLE table_name;` in `mysql`. Undo by hand what the failed migration had
     already done, so the database matches the last applied migration again. Then fix the
     migration on `develop` and deploy again.
4. **Never** use `migrate --fake` to mark a migration as applied unless the database already
   matches it exactly. Otherwise Django and the database disagree, and later migrations fail in
   confusing ways.

To avoid this: keep migrations small, keep risky changes (such as a new unique constraint on
existing data) in their own migration, and run each deploy on staging before production.

## Restoring a backup

Use a local file from `/srv/store/backups`, or download one from the bucket first:

```bash
sudo -u store bash -c 'set -a; . /etc/store/store.env; set +a; \
  /srv/store/venv/bin/python /srv/store/app/deploy/offsite_backup.py list'
sudo -u store bash -c 'set -a; . /etc/store/store.env; set +a; \
  /srv/store/venv/bin/python /srv/store/app/deploy/offsite_backup.py download FILE_NAME /srv/store/backups'
```

Then:

```bash
sudo -u store bash /srv/store/app/deploy/restore-db.sh /srv/store/backups/FILE_NAME
```

It asks you to type the database name to confirm. It then:

1. saves the current database as a `before-restore` backup,
2. stops the site and background jobs,
3. drops and recreates the database and loads the backup,
4. starts everything again.

If it fails in between, it says so and leaves the site stopped; start it with the command it
prints once the database is right. After a restore, make sure the code matches the backup's
migrations (see "Rollback").

Test a restore once before launch (PRD section 6), on staging.

## HSTS: when to raise it

HSTS tells browsers to use only HTTPS for this domain, for `SECURE_HSTS_SECONDS`. A long value
can't be taken back: if HTTPS breaks (an expired certificate, a domain moved to another
server), browsers refuse the site until the time runs out.

| When | `SECURE_HSTS_SECONDS` |
|---|---|
| Start | `3600` (1 hour) |
| After a week with no HTTPS problems, and `certbot renew --dry-run` passing | `86400` (1 day) |
| Production, once it has run smoothly for a month | `2592000` (30 days) |
| Production, when the domain is certain to stay on HTTPS for good | `31536000` (1 year) |

Change the value in `/etc/store/store.env`, then restart Gunicorn
(`sudo systemctl restart store-gunicorn store-celery-worker store-celery-beat`).

`includeSubDomains` and `preload` stay off, which is why `check --deploy` shows `W005` and
`W021`. They would affect the client's whole domain and every subdomain, including ones this
project doesn't run. Turn them on only in production, for the main domain, after checking that
every subdomain serves HTTPS. Preload is very hard to undo.

## Installing the planner

When Akhil makes a release (C9 in `docs/INTEGRATION.md`), pin it in a file called
`requirements-planner.txt` at the top of this repository, with one line:

```
qnc-planner @ git+ssh://git@github.com-planner/SoftversesITSolutions/QNC_3D_planner.git@COMMIT-HASH#subdirectory=backend
```

- `github.com-planner` makes pip use the planner deploy key from step 7.
- The planner repository is `SoftversesITSolutions/QNC_3D_planner`. The package is in its
  `backend/` folder. Its distribution name is `qnc-planner`; Python imports it as `planner`.
- Pin the full commit hash Akhil gives with each release, never the tag: a tag can be moved
  later, a commit can't.
- The planner's `pyproject.toml` gives version ranges (such as `Django>=5.2,<5.3`), so it
  installs alongside the exact pins in `requirements.txt`.

Commit the file to `develop`, set `PLANNER_ENABLED=True` in `/etc/store/store.env`, and deploy.
The deploy script installs the file when it exists. Planner migrations run with the store's.

**`planner_load_placeholders`: staging and local development only.** It creates active products
with made-up prices and tax details. From planner v0.4.0 it runs only where
`SHOW_SAMPLE_CONTENT` is True, and no flag changes that.

- **Production:** it refuses by itself and changes nothing, even with `--allow-sample`:
  `SHOW_SAMPLE_CONTENT` is False there, and production doesn't start with it True. A missing
  setting counts as False. Planner v0.3.0 and earlier don't have this check, so never run the
  command on production with one of those.
- **Staging:** safe to run with `--allow-sample`. Add `--remove` to delete the samples again. It
  stops if saved designs or other products use them. `--remove` needs `SHOW_SAMPLE_CONTENT` True
  too, so remove the samples before you turn that off.
- **Local development:** allowed, without a flag.

Codes that start with `PH-` or `SAMPLE-` are reserved for this sample data. Never give them to a
real product, finish or worktop material: `--remove` deletes everything in the planner's
catalogue that has one.

**Node.js 24 LTS and the planner worker.** Uploading 3D models in the admin needs both. See "3D
model processing (C14)" below. Not needed for planner v0.6.0 and earlier.

## 3D model processing (C14): draft

**Draft. Use it only when C14 is agreed** (`docs/INTEGRATION.md`), with the first planner release
that has 3D model uploads. Nothing here is in `deploy/` yet. The server needs at least 4 GB of
memory.

**1. Requirements.** Celery needs the package `packaging` to reach Redis, and `requirements.txt`
doesn't install it. Put `celery[redis]==5.7.0` in place of `celery==5.7.0` first, and add the exact
pins for `openpyxl` and `et-xmlfile` that Akhil's release asks for.

**2. Node.js 24 LTS**, from NodeSource. Ubuntu's own package is older:

```bash
curl -fsSL https://deb.nodesource.com/setup_24.x -o /tmp/nodesource_setup.sh
less /tmp/nodesource_setup.sh             # read it: it runs as root
sudo bash /tmp/nodesource_setup.sh
sudo apt install -y nodejs
node --version                            # must show v24.x
```

**3. The Node tool's packages, after every install or update of the planner.** pip replaces the
planner's folder, so they have to be installed again each time:

```bash
ASSET_TOOL="$(sudo -u store /srv/store/venv/bin/python -c "import importlib.util; \
  print(importlib.util.find_spec('planner').submodule_search_locations[0] + '/asset_tool')")"
sudo -u store npm ci --omit=dev --ignore-scripts --prefix "$ASSET_TOOL"
```

`deploy/deploy.sh` must do the same, straight after it installs `requirements-planner.txt`, and
stop if it fails. A rollback needs it too.

**4. The task route.** The planner's task already names its queue. This setting in
`config/settings/base.py` keeps every planner task off the store's usual worker, whatever the
planner's own code says:

```python
CELERY_TASK_ROUTES = {"planner.tasks.*": {"queue": "planner"}}
```

The usual worker has no `-Q`, so it takes only the default queue, `celery`.

**5. The planner worker.** One task at a time:

```bash
celery -A config worker -Q planner --concurrency=1 --max-memory-per-child=300000 --loglevel=INFO -n planner@%h
```

Its own unit, `deploy/systemd/store-celery-planner.service`. In a unit file, `%` is written `%%`:

```ini
# The planner's 3D model checks (INTEGRATION.md C14). Placeholders: store and /srv/store.
[Unit]
Description=Store: Celery worker for the planner's 3D models
After=network.target mysql.service redis-server.service

[Service]
Type=simple
User=store
Group=store
WorkingDirectory=/srv/store/app
EnvironmentFile=/etc/store/store.env
Environment=DJANGO_SETTINGS_MODULE=config.settings.staging
ExecStart=/srv/store/venv/bin/celery -A config worker -Q planner --concurrency=1 --max-memory-per-child=300000 --loglevel=INFO -n planner@%%h
# For Python and Node together. Over it, Linux stops the largest process, normally Node, so that
# file fails and the worker goes on.
MemoryMax=1500M
OOMPolicy=continue
# The website comes first.
Nice=10
KillMode=mixed
# Longer than the task's own limit of 180 seconds.
TimeoutStopSec=200
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true

[Install]
WantedBy=multi-user.target
```

- **Memory.** `--max-memory-per-child` is in KiB: 300000 is about 300 MB. Celery checks it only
  after a task ends, and only for its Python process, not for Node. `MemoryMax` is what protects
  the server. Both are starting values: check them on staging with the largest real model
  (`systemctl status store-celery-planner` shows the memory in use).
- Add `store-celery-planner.service` to `SERVICES` in `deploy/common.sh` and to
  `deploy/sudoers/store-deploy`, in the same order, or the deploy script can't restart it.
- With `PLANNER_ENABLED=True`, the site refuses to start without `CELERY_BROKER_URL`
  (`config/settings/server.py`).

**6. The Nginx upload limit.** Zips of models may have 100 MB. Raise the limit for the planner's
upload pages only, never for the whole admin. In `deploy/nginx/store-staging.conf`, above
`location /`:

```nginx
    # The planner's 3D model uploads (INTEGRATION.md C14), and nothing else in the admin.
    # ADMIN_URL is the value in store.env. PLANNER-UPLOAD-PATH: Akhil confirms the exact paths,
    # one location for each.
    location = /ADMIN_URL/PLANNER-UPLOAD-PATH/ {
        client_max_body_size 110m;
        include /etc/nginx/snippets/store-proxy.conf;
    }
```

Don't add `proxy_request_buffering off`. Nginx's default (`on`) receives the whole upload before
it passes it to Gunicorn, so a slow connection doesn't hold a worker. Until then the upload is on
the disk, in `/var/lib/nginx/body`, so keep a few GB free.

**To settle with Akhil first:** the zip is unpacked, and each original is saved to the private
bucket, inside one web request. Gunicorn (`--timeout 60`) and Nginx (`proxy_read_timeout 60s`)
both stop a request after 60 seconds, which a zip near 100 MB may need more than.

**7. CORS on the public bucket.** The editor fetches models and finish pictures from the bucket or
its CDN, so the bucket must allow `GET` and `HEAD` from the site's own addresses, staging and
production. That is the rule in section 8 above, "Public bucket CORS". Nothing more is needed.

**8. Check it.** Upload one correct `.glb` on a product's page in the admin. It must go from
"Waiting" to passed within about two minutes, and
`journalctl -u store-celery-planner -n 50` must show the task. Then upload a zip larger than 25 MB.

## Logs

| What | Command |
|---|---|
| Django | `journalctl -u store-gunicorn -f` |
| Celery worker and beat | `journalctl -u store-celery-worker -f`, `journalctl -u store-celery-beat -f` |
| Backups | `journalctl -u store-backup` |
| Nginx | `/var/log/nginx/store-staging.access.log` and `.error.log` |

The access log leaves out query strings, because links in emails can carry tokens. Nginx's
logs are rotated after 14 days. The logs never contain passwords or form data.

## Production later

Production (S5) uses the same files with `config.settings.prod`, without basic auth and
without the noindex header. That configuration will be added and reviewed before launch.
