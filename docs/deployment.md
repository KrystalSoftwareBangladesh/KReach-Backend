# Deployment

One Linux server (written for Ubuntu 24.04) running the API, the worker, the
scheduler and nginx, which also serves the web app. Replace
`app.example.com` (web app) and `api.example.com` (API) with your names.

The two names must be on the same domain, or sign-in will not survive a
reload. Point both at the server before you start.

Files referred to as `deploy/...` are in this repository. Update this guide in
the same pull request as any change that affects a server.

## 1. Server packages

```bash
sudo apt update
sudo apt install git python3-venv postgresql redis-server nginx certbot \
    python3-certbot-nginx
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

PostgreSQL and Redis must listen on this server only, which is the default.

## 2. User and database

```bash
sudo useradd --system --create-home --home-dir /srv/kreach \
    --shell /bin/bash kreach
sudo chmod 755 /srv/kreach   # nginx must reach the static files

sudo -u postgres createuser --pwprompt kreach
sudo -u postgres createdb --owner kreach kreach
```

The database user has no `CREATEDB` or superuser rights. Tests run in CI,
never on the live server.

## 3. The API

```bash
sudo -u kreach -H bash
cd /srv/kreach
git clone https://github.com/KrystalSoftwareBangladesh/KReach-Backend.git backend
cd backend
python3 -m venv env
env/bin/pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Fill in `.env`:

| Setting | On a live server |
|---|---|
| `SECRET_KEY` | A new long random value, not copied from a developer machine |
| `FIELD_ENCRYPTION_KEY` | A new key (command in `.env.example`) |
| `DEBUG` | `false` (also hides the API docs) |
| `ALLOWED_HOSTS` | `api.example.com` |
| `FRONTEND_ORIGINS` | `https://app.example.com` |
| `PUBLIC_WEB_URL` | `https://app.example.com` (unsubscribe links) |
| `PUBLIC_API_URL` | `https://api.example.com` (one-click unsubscribe) |
| `DB_PASSWORD` | The password chosen above; other `DB_*` as they are |
| `TRUSTED_PROXY_COUNT` | `1` (nginx) |
| `REDIS_CACHE_URL`, `CELERY_BROKER_URL` | Redis numbers nothing else uses |
| `SONGBIRD_SMS_BASE_URL` | The SMS gateway's API address, for Songbird |

Email is not sent until both `PUBLIC_*` addresses are set.

**Keep a copy of `FIELD_ENCRYPTION_KEY` away from the server and its
backups.** Without it saved SMS and email passwords cannot be read. To replace
it, put the new key first and keep the old one after a comma until every
password is saved again.

```bash
env/bin/python manage.py migrate
env/bin/python manage.py collectstatic --noinput
env/bin/python manage.py createsuperuser
env/bin/python manage.py check --deploy
exit
```

`check --deploy` warns about HSTS and the HTTPS redirect. nginx handles both
(sections 5 and 6).

## 4. Services

```bash
cd /srv/kreach/backend
sudo cp deploy/kreach-{api,worker,beat}.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now kreach-api kreach-worker kreach-beat
systemctl status kreach-api kreach-worker kreach-beat
curl -H 'Host: api.example.com' http://127.0.0.1:8000/health/
```

**Nothing is sent unless the worker and the scheduler are running.** Run
exactly one scheduler. Logs: `journalctl -u kreach-worker -f`.

## 5. The web app

Build and publish it as described in `docs/deployment.md` of the
[KReach](https://github.com/KrystalSoftwareBangladesh/KReach) repository. It
is a folder of static files in `/var/www/kreach`.

## 6. nginx and HTTPS

```bash
sudo cp /srv/kreach/backend/deploy/nginx-api.conf \
    /etc/nginx/sites-available/kreach-api
sudo cp /srv/kreach/web/deploy/nginx-web.conf \
    /etc/nginx/sites-available/kreach-web
# Put your names in both files, then:
sudo ln -s /etc/nginx/sites-available/kreach-{api,web} \
    /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx --redirect -d app.example.com -d api.example.com
```

With `DEBUG=false` cookies are sent over HTTPS only, so sign-in does not work
until the certificates are in place. Certbot renews them by itself.

## 7. Backups

```bash
sudo install -m 755 /srv/kreach/backend/deploy/backup.sh \
    /usr/local/bin/kreach-backup
sudo install -d -o postgres -g postgres -m 700 /var/backups/kreach
sudo cp /srv/kreach/backend/deploy/kreach-backup.{service,timer} \
    /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now kreach-backup.timer
sudo systemctl start kreach-backup    # one now, to prove it works
sudo ls -l /var/backups/kreach
```

A dump is made daily and kept for 14 days. **Copy the dumps to another
machine**: a backup on the same disk is lost with it. They contain contact
details, so protect the copies too. Redis needs no backup.

## 8. Restore

**An old dump remembers what was not yet sent, and forgets opt-outs made
since it.** Follow every step, or people may be messaged again, including
people who have since unsubscribed.

```bash
sudo systemctl stop kreach-beat kreach-worker kreach-api
redis-cli -n 10 flushdb      # the CELERY_BROKER_URL number, nothing else
sudo -u postgres dropdb kreach
sudo -u postgres createdb --owner kreach kreach
sudo cat /var/backups/kreach/<file>.dump | sudo -u postgres \
    pg_restore --no-owner --role=kreach --exit-on-error -d kreach
sudo -u kreach -H bash -c 'cd /srv/kreach/backend &&
  env/bin/python manage.py migrate &&
  env/bin/python manage.py shell < deploy/cancel_unsent.py'
sudo systemctl start kreach-api
```

Now, before starting the worker: add to **Do not message** everyone who opted
out after the dump was made. Your mail server's logs and newer dumps help.
Then:

```bash
sudo systemctl start kreach-worker kreach-beat
```

## Each release

```bash
sudo systemctl stop kreach-beat kreach-worker
sudo -u kreach -H bash -c 'cd /srv/kreach/backend && git pull &&
  env/bin/pip install -r requirements.txt &&
  env/bin/python manage.py migrate &&
  env/bin/python manage.py collectstatic --noinput'
sudo systemctl restart kreach-api
sudo systemctl start kreach-worker kreach-beat
```

Stopping the worker waits up to two minutes for sends in progress. If files in
`deploy/` changed, copy them again as above. Then release the web app.

## First launch

1. Sign in at `https://app.example.com`. Create each brand, its members and
   its sender accounts.
2. **SMS gateway:** ask the provider to allow the server's IP address first,
   or it refuses every message.
3. **Email:** set up SPF, DKIM and DMARC for the sending domain, and check
   that your host allows outgoing mail on ports 465 or 587.
4. **Opt-outs first, for each brand:** on **Do not message**, add everyone who
   already opted out, by file or paste. Numbers and addresses block only their
   own channel. **Every row must be accepted**: fix any listed row and add it
   again, because a skipped row is a person who can still be messaged.
5. **Then contacts:** import only people who agreed to marketing, one file per
   source. A file holds at most 20,000 rows and 5 MB, with `name`, `phone` and
   `email` columns. Read the preview before importing. If a spreadsheet
   dropped the leading zero of numbers, tick the option to add it.
6. Send one test SMS and one test email to yourself. Open the email's
   unsubscribe link and check that the page loads (confirming it blocks your
   address).
7. Send a small first campaign and check the message log.

## Uploads

Contact imports accept files up to 5 MB, and the nginx file allows 6 MB.
20,000 rows take well under the two-minute server timeout.
