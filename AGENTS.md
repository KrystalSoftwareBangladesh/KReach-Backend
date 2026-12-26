# AGENTS.md

Primary entry point for coding agents. Read this before any task.

## Project identity

KReach is a marketing tool that sends **SMS and email campaigns** for several
brands owned by one business. This repository is the backend API. The web app
lives in a separate frontend repository.

In scope: contacts, contact lists, consent, suppression (do not message),
templates, campaigns, message logs, sending, unsubscribe.

Out of scope unless the plan changes: transactional messages (verification
codes, order or welcome messages), billing, public sign-up.

**Brands differ by data and settings, never by code.** No brand name, logo,
address or domain appears in the source.

## Stack (planned)

Python 3.12 · Django 5.2 LTS · Django REST Framework · SimpleJWT ·
drf-spectacular · django-filter · PostgreSQL · Celery + Redis · flake8.

Exact versions are pinned in `requirements.txt`.

## Read before implementing

- [docs/plan.md](docs/plan.md): phases and acceptance criteria
- [docs/architecture.md](docs/architecture.md): layout, API, sending pipeline
- [docs/design-patterns.md](docs/design-patterns.md): which pattern to use
- [docs/deployment.md](docs/deployment.md): what a live server needs
- [docs/domain-model.md](docs/domain-model.md): entities and relationships
- [docs/business-rules.md](docs/business-rules.md): rules the code must keep

## Non-negotiable rules

1. **Brand isolation.** Every brand-owned query is filtered by the brand in
   the URL, after checking the user's membership. Every new endpoint has a
   test proving another brand's user cannot read or change it.
2. **Never send twice.** A message is claimed atomically before it is sent.
   Retry only when the provider certainly did not accept it.
3. **Suppression is checked at the moment of sending**, not only when the
   audience is built.
4. **Provider credentials are encrypted at rest and write-only.** They never
   appear in responses, logs or error messages.
5. **This repository is public.** Never commit secrets, real contact data,
   server addresses or internal hostnames.
6. **Never edit an applied migration.**

## Workflow (issue → branch → commits → pull request)

Mandatory for every task.

1. Create a GitHub issue: goal or problem, cause if known, scope. Use an
   existing label.
2. Branch from an up-to-date `dev`: `<issue-number>-<kebab-slug>`.
3. Commit one logical step at a time:
   `done:` / `fixed:` / `updt:` + `issue#N - description`.
4. Run the checks, push, and open a PR into `dev` with `Closes #N`, a summary
   and a test plan.
5. **Never merge.** Wait for the owner to merge before building on the work.

Issues, commits and PRs describe only this repository. No `@mentions`, no
links to other repositories' issues or PRs. A task needing no change here gets
no issue here.

## Agent behaviour

- Ask when a business rule is ambiguous. Do not infer it from one example.
- Read the neighbouring app before writing code, and match its pattern.
- Report unrelated breakage; do not fix it unasked.
- Update the docs in the same PR as the behaviour they describe.

## Commands

```bash
source env/bin/activate
python manage.py migrate
python manage.py runserver
python manage.py test
python manage.py makemigrations --check --dry-run
flake8
```

## Completion checklist

- [ ] Acceptance criteria in `docs/plan.md` met
- [ ] Brand isolation and permission tests added
- [ ] `flake8` and tests pass
- [ ] Migrations reviewed
- [ ] Docs updated
- [ ] `docs/deployment.md` updated if a server needs anything new
- [ ] Issue, step-by-step commits and PR into `dev`

## Decisions log

| Date | Decision |
|---|---|
| 2026-12-25 | Django backend and Nuxt frontend. |
| 2026-12-25 | One installation serves several brands of one business; each brand has its own contacts, templates, campaigns and sender settings. |
| 2026-12-25 | Contacts are imported in the first version; a sync API for stores comes in a later phase. |
| 2026-12-25 | Opt-out is per channel: unsubscribing from email does not block SMS. Staff can block both. |
| 2026-12-25 | Code follows the patterns in docs/design-patterns.md. |
| 2026-12-25 | A just-used refresh token is accepted again for 10 seconds, so a lost response does not sign the user out; signing out ends this allowance. |
| 2026-12-26 | The project folder is named after the product: `KReachBackend/`, with `core/` inside it and routes in `all_urls.py`. |
| 2026-12-26 | Only a superuser creates brands and accounts. Member roles are Admin, Sender, Editor and Viewer, each including the ones below. |
| 2026-12-26 | Unsubscribing from one brand does not affect the owner's other brands. |
