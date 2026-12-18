# QNC-ECOM-WEB

A Django furniture store. Full local setup instructions are added in S0 step 4.

## Background worker (Celery)

Background jobs run in a Celery worker, with Redis as the broker. Start MySQL and Redis first
(`docker compose up -d --wait`).

On Windows, run the local worker with `--pool=solo`. Celery's default pool doesn't work on
Windows. In PowerShell, from the project folder:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.dev"
.venv\Scripts\celery -A config worker --pool=solo --loglevel=INFO
```

Stop it with Ctrl+C.

The scheduler (Celery beat) reads its schedule from the database, where it is edited in the
admin. Run it in a second window only when you need scheduled tasks:

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.dev"
.venv\Scripts\celery -A config beat --loglevel=INFO
```

Staging and production use the normal worker pool, not `--pool=solo`.

In tests, tasks run straight away in the test process (eager mode), so no worker is needed.
