---
name: brand-scoped-endpoint
description: Add or change an API endpoint for brand-owned data in KReach. Use for any resource under /api/v1/brands/{brand_id}/.
---

# Brand-scoped endpoint

1. Read `docs/domain-model.md` and `docs/business-rules.md` for the resource,
   and `docs/design-patterns.md` sections 1, 2 and 6.
2. Model: brand foreign key; uniqueness constraints include the brand.
3. Service: takes the brand explicitly; state changes are atomic.
4. Serializer: related ids (lists, templates, senders) are limited to the same
   brand. Credential fields are write-only.
5. View: use the shared brand-scoped base class from
   `KReachBackend/core/`; never query the
   model without the brand. State the role needed for each action.
6. Route under `/api/v1/brands/{brand_id}/` and tag the OpenAPI schema.
7. Tests, all required:
   - allowed role succeeds
   - lower role gets 403
   - user of another brand gets 404
   - another brand's related id is rejected
