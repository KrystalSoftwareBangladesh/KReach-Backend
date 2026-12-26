# Architecture

Planned design; `KReachBackend/`, `account_api/`, `brand_api/` and
`contact_api/` exist, the other apps arrive with their phases. Update it in the same PR as any change.

## Layout

```text
KReachBackend/   # project: settings, urls, all_urls, celery, health
  core/          # base models, pagination, permissions, encryption
  tests/         # project-level tests
account_api/     # users, authentication
brand_api/       # brands, memberships, sender settings
contact_api/     # contacts, lists, imports, consent, suppression
template_api/    # templates, rendering, sanitising
campaign_api/    # campaigns, audiences, dispatcher
message_api/     # messages, send task, recovery, providers
```

SMS and email share one campaign and message pipeline, told apart by a
`channel` field. Channel differences live in provider and renderer classes, not
in duplicated apps.

Inside an app: `models/`, `serializers/`, `services/`, `views/v1/`, `urls/`,
`tests/`. Views stay thin; state changes live in services inside
`transaction.atomic`.

Phone numbers and email addresses are normalised only in
`KReachBackend/core/addresses.py`.

## API

- Base path `/api/v1/`. Each app's routes are added in
  `KReachBackend/all_urls.py`.
- Brand-owned resources: `/api/v1/brands/{brand_id}/...`, built on
  `KReachBackend/core/brand_scope.py`. Each action declares the lowest role;
  an undeclared action is refused.
- A non-member receives 404, not 403, so brand ids are not confirmed.
- Lists are paginated. Errors use one shape:
  `{"success": false, "message": "...", "errors": {"field": ["..."]}}`.

## Authentication

Short-lived access token kept in memory by the web app; refresh token in an
`HttpOnly`, `Secure`, `SameSite` cookie. The web app and API share a site.

| Endpoint (`/api/v1/auth/`) | Returns |
|---|---|
| `POST login/` `{email, password}` | `{access, user}`, sets the cookie |
| `POST refresh/` (cookie) | `{access}`, replaces the cookie |
| `POST logout/` (cookie) | 204, clears the cookie |
| `GET me/` (access token) | `{id, email, name, is_superuser}` |

A refresh token is replaced when used. For 10 seconds the old one is accepted
again, in case the browser never received the new one; that revokes the unused
successor. Signing out ends this allowance. The web app still shares a single
refresh call, across tabs too.
These endpoints refuse requests from origins outside `FRONTEND_ORIGINS`.
`SameSite` requires both apps to use the same site: in development use
`localhost` for both, not `127.0.0.1` for one.

## Sending pipeline

```text
Campaign starts → audience snapshot: one Message (WAITING) per address
Scheduler tick  → a batch becomes QUEUED → one task per message
Worker          → claim QUEUED→SENDING, recheck suppression, render, send
```

- Campaign tasks run on their own Celery queue, so test sends and future
  urgent mail are not stuck behind a large campaign.
- A message row holds everything needed to send it again, so recovery never
  depends on data that existed only in the task.
- Recovery: a stale `QUEUED` message is queued again. A stale `SENDING` message
  is marked `FAILED` as "may have been delivered" and never resent
  automatically.
- Claims, cancels and edits act on locked or conditionally updated rows, never
  on an instance read before the lock.
- Rate limits apply per provider account, across all running campaigns.

## Providers

One interface per channel: send, classify the failure (retry safe or not),
optionally fetch delivery status. A console provider is the default, so
development and tests never send anything real.

## Security

- Provider credentials encrypted with a key from the environment
  (`core/encryption.py`). Provider settings are described in
  `brand_api/providers.py`.
- The SMS gateway address is a server setting (phase 5), never a brand's.
- An SMTP server is chosen by a brand admin, so sending (phase 7) must refuse
  private and local network addresses.
- Email HTML sanitised on the server against an allow-list.
- Unsubscribe tokens are signed and name the brand, channel and address.
