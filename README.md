# KReach Backend

API for KReach, SMS and email marketing for several brands.
Start with [AGENTS.md](AGENTS.md) and [docs/plan.md](docs/plan.md).

## Requirements

Python 3.12, PostgreSQL 16 or newer, Redis 7.

## Setup

1. Create a database role and database.

   `--createdb` is for a **developer machine only**: the tests create and drop
   a temporary database. Never give it to the user on a live server (see
   [docs/deployment.md](docs/deployment.md)). For a user that already exists:
   `sudo -u postgres psql -c "ALTER ROLE <user> CREATEDB;"`

   ```bash
   sudo -u postgres createuser --pwprompt --createdb kreach
   sudo -u postgres createdb --owner kreach kreach
   ```

   Or run PostgreSQL in Docker (then set `DB_PORT=55432` and
   `DB_PASSWORD=kreach`):

   ```bash
   docker run -d --name kreach-dev-pg -e POSTGRES_USER=kreach \
     -e POSTGRES_PASSWORD=kreach -e POSTGRES_DB=kreach \
     -p 127.0.0.1:55432:5432 postgres:18-alpine
   ```

2. Install and configure:

   ```bash
   python3 -m venv env
   source env/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # set SECRET_KEY, FIELD_ENCRYPTION_KEY, DB_PASSWORD
   ```

3. Create the tables and your account, then start the API:

   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```

- API: `http://localhost:8000/api/v1/`
- API docs (only with `DEBUG=true`): `http://localhost:8000/api/docs/`
- Health: `http://localhost:8000/health/`
- Django admin: `http://localhost:8000/admin/`

If port 8000 is taken, pass another one: `python manage.py runserver 8100`.

## Celery

Nothing is sent without a worker and the scheduler, each in its own
terminal:

```bash
celery -A KReachBackend worker -l info -Q kreach-default,kreach-send
celery -A KReachBackend beat -l info
```

## Checks

```bash
flake8
python manage.py makemigrations --check --dry-run
python manage.py test
```
