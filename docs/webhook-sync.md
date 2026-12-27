# Contact sync by webhook (phase 10 plan)

**Status: proposed. Nothing here is built.**

Another platform's server sends KReach a signed request whenever a customer is
created, changed, deleted or opts out.

```text
customer signs up -> their platform -> POST to KReach -> contact saved
```

## Limits

- **Existing customers are not sent.** Import them once first.
- **One way only.** Unsubscribing in KReach does not opt the person out on the
  platform.
- **A missed event may stay missed** (some platforms do not send again), so an
  occasional re-import is still useful.

## Connections

- One per brand and platform, managed by brand admins.
- Its own address, `POST /api/v1/webhooks/{key}/`, with a random `key`.
- Its own secret, shown once, stored encrypted (checking a signature needs the
  secret itself). It can be replaced, and the connection paused or removed.

## Checking a request

- Signature: base64 of HMAC-SHA256 over the raw body, compared in constant
  time. Header `X-KReach-Signature`.
- Unknown key or wrong signature: refused, nothing saved.
- Body limit 64 KB. Rate limit per connection, not per IP address, set high
  enough for a busy sale.
- Once the signature is right, answer `200` even if the event cannot be used,
  and record why. Platforms switch off webhooks that keep failing.

## Standard format

One customer per request.

```json
{
  "event_id": "evt-1042",
  "event": "customer.updated",
  "occurred_at": "2027-01-05T10:00:00Z",
  "customer": {
    "id": "981",
    "name": "Rina Akter",
    "phone": "01812345678",
    "email": "rina@example.com",
    "consent": {"sms": "agreed", "email": "opted_out"}
  }
}
```

Events: `customer.created`, `customer.updated`, `customer.deleted` (only `id`
is needed). `id`, and a phone or email, are required otherwise.

## Consent

Each channel is one of three things:

| Value | What KReach does |
|---|---|
| `agreed` | Records consent, with the connection as its source and the event's time |
| `opted_out` | Adds to Do not message, even if the person is not a contact yet |
| left out | Changes nothing. A new contact shows "No permission" |

A webhook **never removes** a do-not-message entry, so `agreed` after an
opt-out does not message the person.

## Matching and updates

1. By the platform's customer id for this connection (a new link table).
2. Otherwise by phone or email, which connects people already imported. The
   link is then saved.
3. Otherwise a new contact is created.

- **Phone and email belong to two different contacts:** nothing is changed and
  the delivery is recorded as a conflict for staff, as import does today.
- **Changed phone or email** (unlike import, which only fills blanks): the
  contact is updated if it was matched by customer id. Consent belongs to the
  address, so the new one needs its own. An address another contact already
  has is a conflict.
- A contact matched only by phone or email gets blank fields filled, nothing
  overwritten.
- **Customer deleted:** the contact is deleted. Do-not-message entries and
  message history stay.

## Repeated and late deliveries

- An `event_id` already processed for the connection is ignored.
- An event older than the last one applied to that customer does not change
  their details. An opt-out always applies.

## Delivery log

Per connection: time, event, result and reason, for brand admins. No request
bodies are kept, and entries are removed after 30 days.

## Build steps (one pull request each)

| Step | Work | Done when |
|---|---|---|
| 10.1 | Receiver, standard format, link table, log | Tests cover every rule above, including wrong signatures and another brand |
| 10.2 | Admin screens (web app) | An admin can connect, copy the secret once, pause, replace it and read the log |
| 10.3 | A store of ours sends the events (planned in that repository) | A sign-up there appears in KReach |
| 10.4 | WooCommerce | A real WooCommerce site syncs sign-ups and guest buyers |

Shopify and a browser script for forms are left for later.

## WooCommerce notes (step 10.4)

From its documentation and source code; to confirm on a real site.

- Signed with `X-WC-Webhook-Signature`, the same method as above, but it needs
  its own translator: the data is in WooCommerce's format.
- On saving a webhook it sends a setup request (`webhook_id=...`), which the
  source shows as unsigned. It must get `200` and change nothing.
- Failed deliveries are not sent again, and after several in a row the webhook
  is disabled until re-enabled by hand.
- `customer.created` needs a user account, so **guest buyers** would arrive
  only through `order.created`.
- No standard marketing consent field was found. Without an extra plugin or
  setting, synced people will show "No permission".

## To confirm before building

| Question | Proposed |
|---|---|
| Do sign-up and checkout forms ask to agree to marketing? | If not, add an unticked checkbox |
| Changed phone or email on the platform: update KReach? | Yes |
| Customer deleted on the platform: delete the contact? | Yes, keeping any opt-out |
