# QNC-ECOM-WEB

The online store and website for a furniture and home-interiors business: a Django project with
MySQL, Redis and Celery. The 3D Room Planner is a separate app (`planner`) that plugs in
through `docs/INTEGRATION.md`.

- Product requirements: `docs/PRD.md`
- Data model: `docs/DATA_MODEL.md`
- Contract with the planner: `docs/INTEGRATION.md`
- Putting it on a server: `docs/DEPLOYMENT.md`
- Design rules and shared components: `docs/DESIGN.md` (preview at `/ui/` while `DEBUG` is on)

## Run it on your computer

Locally, Django runs directly on your computer. Docker runs only MySQL and Redis.

### What you need

- **Python 3.12.** On Windows, from python.org. Check with `py -3.12 --version`.
- **Docker Desktop**, for MySQL 8.4 and Redis.
- **Git.**
- On Linux or macOS only: the MySQL client library, for `mysqlclient`. On Ubuntu:
  `sudo apt install python3.12-venv python3-dev build-essential pkg-config default-libmysqlclient-dev`.
  On Windows, `mysqlclient` installs ready-made.

The commands below are for PowerShell on Windows, from the project folder. On Linux or macOS,
use `python3.12` instead of `py -3.12`, `.venv/bin/` instead of `.venv\Scripts\`, and `cp`
instead of `Copy-Item`.

### 1. Get the code and install it

```powershell
git clone <repository URL> QNC-ECOM-WEB
cd QNC-ECOM-WEB
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
```

### 2. Make your settings file

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace each `change-me`:

- `SECRET_KEY`: the output of
  `.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(50))"`
- `DB_PASSWORD` and `MYSQL_ROOT_PASSWORD`: two different passwords, letters and digits only.
  The output of `.venv\Scripts\python -c "import secrets; print(secrets.token_hex(16))"` works.

Leave the other lines as they are. Never commit `.env`; Git ignores it.

MySQL keeps the passwords from the first time it starts. If you change them in `.env` later,
MySQL won't follow. See "Start again with an empty database" below.

### 3. Start MySQL and Redis

Open Docker Desktop and wait until its engine is running (on Windows, `docker desktop start`
does this). Then:

```powershell
docker compose up -d --wait
```

Both are reachable from your computer only: MySQL on port 3306 and Redis on port **6380**
(not 6379, so it doesn't clash with another Redis such as Memurai).

**If another MySQL already uses port 3306** (for example Homebrew MySQL on a Mac, or MySQL
installed on Windows), Docker can't publish MySQL's port, Django reaches the other MySQL
instead, and you see `1045 Access denied`. Set `DB_PORT=3307` in `.env`. Django and the
Docker port mapping in `docker-compose.yml` (`127.0.0.1:${DB_PORT}:3306`) both read it, so
nothing else changes. Then run `docker compose up -d --wait` again to apply the new port.

### 4. Create the tables and an admin login

```powershell
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py createsuperuser
```

`createsuperuser` asks for an email address and a password.

### 5. Start the site

```powershell
.venv\Scripts\python manage.py runserver
```

- Home page: http://127.0.0.1:8000/
- Admin: http://127.0.0.1:8000/admin/ (or the `ADMIN_URL` in your `.env`)
- Health check: http://127.0.0.1:8000/healthz/

To see the signed-in pages, such as the order history, make a sample customer. It prints a new
password each time. It works only in development, and `launch_check` fails while any
`@example.com` account exists:

```powershell
.venv\Scripts\python manage.py create_sample_login
```

Stop it with Ctrl+C. Stop MySQL and Redis with `docker compose stop`; your data is kept.

## Run the tests

MySQL and Redis must be running (`docker compose up -d --wait`). The tests always use MySQL
8.4, never SQLite. Each run creates its own temporary database, so your data isn't touched.
Tests also have their own cache, in memory (`config/settings/test.py`), never the local Redis
cache. That covers `manage.py test planner` too.

```powershell
.venv\Scripts\python -m pytest
```

Other checks, all expected to pass:

```powershell
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
.venv\Scripts\python manage.py check
.venv\Scripts\python manage.py makemigrations --check --dry-run
```

To run two test runs at once, give each its own database name, such as
`$env:DB_NAME = "qnc_ecom_b"` in the second window. The test database becomes `test_qnc_ecom_b`.

### Layout check (by hand)

**Run `tools/layout_check.py` before merging any UI change.** It must report 0 findings. After a change to the home page's slider, also run `tools/slider_check.py` (0 failed). Run the two one after the other.

`tools/layout_check.py` opens every page in a browser from phone to wide desktop widths and measures it
(docs/DESIGN.md, section 12). It takes no pictures, uses its own test database and takes about a
minute. It is not part of the tests. Playwright is in `requirements-dev.txt` only, never on a
server; its browser is downloaded once:

```powershell
.venv\Scripts\python -m playwright install --only-shell chromium
.venv\Scripts\python tools\layout_check.py
```

## Background worker (Celery)

Background jobs run in a Celery worker, with Redis as the broker. In local development and in
tests, tasks run straight away in the same process, so no worker is needed: saving a product
photo takes a few seconds longer, because its sizes are made at once.

To use the real worker locally, set `CELERY_EAGER=False` in `.env`, restart the site and start
the worker. The switch works only with the development settings. Staging and production always
use the worker.

On Windows, run the local worker with `--pool=solo`. Celery's default pool doesn't work on
Windows:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.dev"
.venv\Scripts\celery -A config worker --pool=solo --loglevel=INFO
```

Stop it with Ctrl+C.

With `CELERY_EAGER=False` and no worker running, a new product photo waits for its sizes. Start the
worker, or run `.venv\Scripts\python manage.py make_picture_sizes`.

The scheduler (Celery beat) reads its schedule from the database, where it is edited in the
admin. Run it in a second window only when you need scheduled tasks:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.dev"
.venv\Scripts\celery -A config beat --loglevel=INFO
```

Staging and production use the normal worker pool, not `--pool=solo`.

## The product spreadsheet

Products come from an Excel file (`docs/S2_PLAN.md`, section 4). The blank one for QNC is
`docs/QNC_product_template.xlsx`.

```powershell
# Every problem with its row and column, and every change. Saves nothing
.venv\Scripts\python manage.py check_products products.xlsx --pictures photos

# The same check, then saves all of it, or nothing if there is an error
.venv\Scripts\python manage.py import_products products.xlsx --pictures photos

# The products now in the shop, in the same format
.venv\Scripts\python manage.py export_products products.xlsx

# After changing the columns or lists in catalog/spreadsheet/columns.py
.venv\Scripts\python manage.py product_template docs/QNC_product_template.xlsx --overwrite
```

A blank cell changes nothing, and `CLEAR` empties. The stock of variants that are already in the
shop changes only with `--with-stock`. New products stay hidden.

## The product admin

Open http://127.0.0.1:8000/admin/ (or your `ADMIN_URL`), log in with the account from
`createsuperuser`, and choose Store, then Products. A new product is saved hidden. The page lists
what it still needs, and "Save and put on the website" publishes it. The shop shows
the sample products until you switch it (below).

### See the real products in the shop

1. In `.env`, set `CATALOGUE_SOURCE=database`.
2. Apply the migrations. If you have no products yet, make 30 test ones (development only; their
   SKUs are permanent, so they can be archived but not removed):

   ```powershell
   .venv\Scripts\python manage.py migrate
   .venv\Scripts\python manage.py create_test_products
   ```

3. Stop `runserver` with Ctrl+C and start it again. A change in `.env` needs a restart.
4. Open http://127.0.0.1:8000/shop/.

To go back, set `CATALOGUE_SOURCE=sample` and restart. Nothing is deleted. So far the
listings, the menu, the product pages and search read the database. The cart, checkout and home
page come in milestone 7 of `docs/S2_PLAN.md`; until then "Add to cart" refuses a real product.

## The planner

The store runs without the planner. With `PLANNER_ENABLED=False` (the default), `/planner/`
and `/api/planner/` return 404 and nothing imports the planner. To try it, install the
`planner` package and set `PLANNER_ENABLED=True` in `.env`.

## Design preview on GitHub Pages

A static copy of the pages, for showing the design to the client, is published at
https://amal-davis.github.io/QNC-ECOM-WEB/ from the `gh-pages` branch. It has no server:
search, sign-in, the cart, forms and the admin do not work there, and every page says so.
It is public and carries a noindex tag. The enquiry form on the Home interior pages is checked in
the browser and then says that nothing was sent. Checkout, payment, order and tracking are a
walk-through for one sample customer (`scripts\pages_orders.py`). Account pages are left out.

It is built from `develop`. With MySQL running, and `develop` checked out, committed and pushed,
one command builds, checks and publishes it, then waits until it is live:

```powershell
.venv\Scripts\python scripts\publish_pages.py
```

Every page carries a build stamp, `<meta name="build" content="COMMIT TIME">`. The command waits
until the live site serves that exact stamp, and ends with an error after 5 minutes. Run it again
from the same commit and it only checks the live site.

Add `--dry-run` to build and check without publishing. The command stops if a page, the phone
number or the showroom section is missing, or if a private file got in. The `gh-pages` branch
holds only the built site, never the project's code.

- `scripts\build_pages.py ..\pages_site` only builds, into a folder outside the project. The
  sample shop's name, address and phone are in that script, not in your database.
- `scripts\home_pictures.py` puts new pictures on the home page and in the 3D scenes, with no code changes: save them
  in `home-pictures\` under their slot names, then run it (`--list` shows the names and sizes).
- `scripts\export_static.py ..\pages_home` is an older, separate export of the home page only,
  with relative paths, so it works under any folder.

## Internal notes

Internal notes live in `docs/INTERNAL_TODO.md`, untracked: Git ignores the file, so a fresh clone
does not have it.

## Start again with an empty database

This deletes all local data in MySQL and Redis:

```powershell
docker compose down
docker volume rm qnc-ecom_mysql_data qnc-ecom_redis_data
docker compose up -d --wait
.venv\Scripts\python manage.py migrate
```

MySQL then takes the passwords that are in `.env` at that moment.
