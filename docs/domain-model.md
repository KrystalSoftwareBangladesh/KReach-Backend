# Domain model

Planned entities. All except `User` and `Brand` belong to exactly one brand.

| Entity | Purpose | Key fields |
|---|---|---|
| `User` | Staff sign-in | email, name, is_superuser |
| `Brand` | A business brand | name, slug, timezone, country, accent_color |
| `BrandMembership` | User access to a brand | user, brand, role |
| `SenderAccount` | Provider settings | channel, provider, encrypted credentials, sender identity, rate limit |
| `Contact` | A person to message | name, phone, email |
| `ContactList` | Named group | name |
| `ContactListMember` | Contact in a list | contact, list |
| `Consent` | Proof of permission | contact, channel, address, source, confirmed_by, confirmed_at |
| `Suppression` | Do not message | channel, address, reason, note, removed_at, removed_by, removal_reason |
| `Template` | Reusable content | channel, name, subject, body |
| `Campaign` | One send | channel, sender, content, audience, status, scheduled_at |
| `Message` | One recipient's message | campaign (empty for tests), contact, address, status, skip_reason, provider_message_id |

## Constraints

- `Contact`: phone unique per brand when set; email unique per brand when set
  (case-insensitive).
- `Suppression`: unique per brand, channel and address among entries not
  removed.
- `Contact` uniqueness ignores deleted contacts. A deleted contact is not
  revived by an import; a new one is made.
- `Message`: unique per campaign and address.
- `Suppression` references an address, not a contact, so it outlives contact
  deletion.
- Deleting a contact or template never erases message history.
