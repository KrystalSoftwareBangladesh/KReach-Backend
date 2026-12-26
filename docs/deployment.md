# Deployment

What a live server needs. This is not yet a full guide; that is phase 9 of
[plan.md](plan.md). Update this file in the same PR as any change that affects
a server.

## Database

Create a user **without** `CREATEDB` and without superuser rights, and a
database it owns:

```bash
sudo -u postgres createuser --pwprompt <app_user>
sudo -u postgres createdb --owner <app_user> <database_name>
```

That is enough to run the app and its migrations. Tests run in CI, never on
the live server.

## Environment (`.env`)

| Setting | On a live server |
|---|---|
| `SECRET_KEY` | A new long random value, not copied from a developer machine |
| `DEBUG` | `false` (also hides the API docs) |
| `FIELD_ENCRYPTION_KEY` | A new key (command in `.env.example`) |
| `ALLOWED_HOSTS` | The API's host name |
| `FRONTEND_ORIGINS` | The web app's address, with `https://` |
| `DB_*` | The database and user above |
| `TRUSTED_PROXY_COUNT` | Number of reverse proxies in front of the app |
| `REDIS_CACHE_URL`, `CELERY_BROKER_URL` | Redis numbers nothing else uses |

Restrict the file to the user running the app: `chmod 600 .env`.

**Back up `FIELD_ENCRYPTION_KEY` separately from the database.** Without it
saved SMS and email passwords cannot be read. To replace it, put the new key
first and keep the old one after a comma until every password is saved again.

## HTTPS and addresses

With `DEBUG=false` cookies are sent over HTTPS only. The web app and API must
be on the same site (for example two subdomains of one domain), or sign-in
will not survive a reload.

## Uploads

Contact imports accept files up to 5 MB. A reverse proxy must allow a request
body of at least 6 MB (nginx: `client_max_body_size 6m;`).

## Each release

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

Then restart the web server and the Celery worker.

## Processes

- Web: the WSGI application is `KReachBackend.wsgi` (served by gunicorn).
- Worker:
  `celery -A KReachBackend worker -Q kreach-default,kreach-send -l info`
- Scheduler (exactly one): `celery -A KReachBackend beat -l info`

Nothing is sent without both. Songbird senders also need
`SONGBIRD_SMS_BASE_URL` in `.env`. Email needs `PUBLIC_WEB_URL` and
`PUBLIC_API_URL`, both reachable by recipients.
