# Delivery plan

Each phase is delivered as one or more issues and pull requests. A phase starts
only after the pull requests it depends on are merged. The frontend repository
uses the same phase numbers.

| Phase | Delivers | Depends on |
|---|---|---|
| 0 | Plan and agent files | |
| 1 | Project foundation and sign-in | 0 |
| 2 | Brands, members, sender settings | 1 |
| 3 | Contacts, lists, import, suppression | 2 |
| 4 | Templates and content safety | 2 |
| 5 | SMS sending pipeline and message log | 3, 4 |
| 6 | SMS campaigns | 5 |
| 7 | Email channel and unsubscribe | 6 |
| 8 | Summaries and health warnings | 7 |
| 9 | Deployment and initial data load | 8 |
| 10 | Store sync API | 9 |

## Phase 1: foundation and sign-in

- Django project, environment-based settings, `.env.example`, PostgreSQL,
  Celery and Redis wiring, health endpoint, OpenAPI docs.
- Custom user model (email sign-in) before the first migration.
- Sign in, refresh, sign out, current user; login rate limit.
- CI running `flake8` and tests.

**Done when:** a new checkout runs from the README, CI is green, and the
refresh token is never readable by browser scripts.

## Phase 2: brands, members, sender settings

- `Brand`, `BrandMembership` with roles, brand-scoped base classes.
- Encrypted SMS and email provider settings per brand, write-only.
- Member management for brand admins.

**Done when:** isolation tests pass and no endpoint returns a credential.

## Phase 3: contacts and suppression

- Contacts, lists, manual entry.
- CSV, XLSX and pasted-text import: preview, row-level errors, phone
  normalisation, consent per channel.
- Suppression list per brand and channel.

**Done when:** importing the same file twice creates no duplicates, and a
suppressed address stays suppressed after its contact is deleted and imported
again.

## Phase 4: templates and content safety

- SMS and email templates, `{{placeholder}}` rendering, preview.
- Server-side HTML sanitising for email.
- SMS encoding and part count.

**Done when:** script content cannot be stored, and email HTML with a
`<style>` block and media queries is preserved.

## Phase 5: SMS sending pipeline

- Provider interface, console provider, Songbird provider.
- Message records, Celery send task on its own queue, recovery job, rate limit
  per provider account.
- Test send, message log with filters, delivery status check.

**Done when:** tests show no double send under duplicate tasks and crashes, and
a queued message survives a broker outage and is sent afterwards.

## Phase 6: SMS campaigns

- Draft, schedule, send now, audience preview, batching, cancel, progress.

**Done when:** every case in the campaign section of
[business-rules.md](business-rules.md) has a test.

## Phase 7: email channel

- SMTP provider (STARTTLS, SSL), HTML and plain-text parts.
- Signed unsubscribe links, public unsubscribe endpoint, one-click headers.
- Email campaigns on the same pipeline as SMS.

**Done when:** unsubscribing blocks email for that brand only, including
messages already queued.

## Phase 8: summaries and health

- Counts by period for messages, campaigns, lists and suppression.
- Stalled-campaign warning.

## Phase 9: deployment and initial data

- Deployment guide, web, worker and scheduler services, database backups.
- One-off load of existing contacts and opt-outs through the import tools.

**Done when:** existing opt-outs are in the suppression list before the first
real campaign.

## Phase 10: store sync API

- Per-brand API keys, idempotent contact upsert, consent and opt-out sync.
- Designed in its own issue; changes in the sending stores are planned there.

## Later, not scheduled

Email bounce handling, automatic SMS delivery reports, SMS STOP replies,
link and open tracking, more providers.

## To confirm before the phase that needs it

| Question | Working assumption | Needed by |
|---|---|---|
| Who creates brands and users? | Superuser only | 2 |
| Member roles | Admin, Sender, Editor, Viewer | 2 |
| Does unsubscribing from one brand affect others? | No | 3 |
| Public SMS opt-out in the first version? | No; staff add numbers | 5 |
| Which domain hosts the unsubscribe page? | The KReach web app | 7 |
| Hosting | One Linux server | 9 |
