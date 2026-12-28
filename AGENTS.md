# AGENTS.md

Guidance for AI coding agents working in this repo. Read it before changing
anything. If this file contradicts the code, trust the code, say so, and
propose a fix to this file.

## Working rules

- **Check before you claim.** Read the code path before reporting a bug or
  calling one fixed. Say what you ran and what you only read.
- **Do what was asked.** A request to triage or review is not a request to edit.
- **Keep diffs surgical.** No drive-by reformatting or refactors in a fix.
- **Review bots can be wrong, incomplete or both.** Verify each finding, check
  whether real data can reach it, and look for the same bug next door.
- **Ask first** before touching Docker, deployment, backups, proxy config or
  production data, or before writing anything that deletes data.
- **Never commit secrets** or read them back into chat.

## Project overview

A multi-tenant Django app (product name **Docket**) for employee work
schedules. Admins add employees, define recurring shift patterns (1–4 week
rotations) and set per-day overrides. Employees sign up with a
manager-provided email and view schedules.

The app is mid-migration from Django templates to a Vue SPA. A Go backend may
replace Django once the SPA is complete, so keep `/api/v1/` stable.

| Surface                                                         | Served by                                             |
| --------------------------------------------------------------- | ----------------------------------------------------- |
| Login `/accounts/login/`                                        | Vue (`login_spa.html`)                                |
| Schedule `/schedule/`                                           | Vue (`schedule_spa.html`), week in `?week=YYYY-MM-DD` |
| Settings `/settings/…`                                          | Vue (same shell, `app_spa`)                           |
| Employee reading, details and pattern pages                     | Django (HTMX/Alpine)                                  |
| Signup, OTP, picker, waiting, pending, profile, password change | Django                                                |
| Print view and QR                                               | Django                                                |

`schedule/urls.py` still has POST-only `settings/employees/<uuid>/…` routes
(deactivate, cancel deactivation, send welcome) used by the Django pages.

**Do not add HTMX/Alpine surface. New UI is Vue.**

## Stack

- Python 3.14, Django 6.1, Django Ninja (`/api/v1/`), `uv` for dependencies
- PostgreSQL 18 (needed for `uuidv7` defaults), Redis 7
- mozilla-django-oidc (Zitadel, PKCE). Off unless both `OIDC_OP_BASE_URL` and
  `OIDC_RP_CLIENT_ID` are set; currently unset in deployments
- django-axes, anymail + Resend, WhiteNoise + `ViteAwareStorage`, django-vite
- Vue 3, vue-router, Pinia, TanStack Vue Query, shadcn-vue (reka-ui),
  Tailwind 4, Phosphor icons, vue-sonner, Vite, Vitest, `pnpm`
- `django-tailwind` (`theme` app) for the remaining Django pages
- HTMX 2 and Alpine 3, vendored in `static/js/` (never CDN)

`vue` tracks the `rc` tag in `package.json`. The lockfile pins it, so don't
update dependencies as a side effect of other work.

## Commands

Prefix every `manage.py` command with `uv run`. Run `pnpm` from `frontend/`.

Run before every commit (CI in `.github/workflows/tests.yml` runs much the
same):

```sh
cd frontend && pnpm build && pnpm test:unit --run && cd .. \
  && uv run python manage.py collectstatic --noinput \
  && uv run python manage.py check \
  && uv run python manage.py test \
  && uv lock --check
```

- `--run` stops Vitest entering watch mode.
- Static storage is manifest-based. Run `collectstatic` after building the
  frontend or changing static files, or templates fail at render time.

## Layout

```
work_schedule/   settings, urls, middleware, auth ladder, context processors
  api/           NinjaAPI, auth, permissions, errors, router registration
accounts/        auth, signup, OTP, profile, picker, OIDC backend, /me/
schedule/        models, selectors, services, scheduling, views, api/
theme/           Tailwind for Django pages
templates/       base, errors, emails, registration
frontend/src/    views, components, queries, composables, router, lib, types
docs/            see below
```

- Reads go in `schedule/selectors.py`, writes in `schedule/services.py`. They
  take `company` first. HTML views and API endpoints share them.
- Server state on the frontend lives in `queries/`, not in components.

### Docs

`docs/README.md` explains the lifecycle. Also: `DEPLOYMENT.md`,
`infrastructure/STAGING.md`, `MULTI-TENANCY.md` (read before tenant-aware
work), `design/SESSIONS.md` (rationale), `design/CSP_PLAN.md` (read before any
CSP work), `UX_BACKLOG.md`, `worklog/BUGREPORT.md`, `worklog/FIXED.md`.

## Data model

- `Company` is the tenant. Every scheduling root hangs off it.
- `CompanyMembership` is **access**: `role` admin/member, `status`
  pending/active.
- `Employee` is **scheduling**: names, email, optional `user`, `start_date`,
  `last_day`, `title`, `show_team_schedules`. It has no role field.
- `Team`, `TeamRole`, `EmployeeTeam` (scheduling, carries the role and
  `is_default`), `TeamMembership` (authz).
- `EmploymentPeriod`: `end_date` is **exclusive**. One open period per
  employee, enforced by a constraint.
- `ShiftPattern` covers `[effective_from, effective_to)`, Monday-aligned.
  `Shift` is one cell; a missing cell means OFF.
- `ShiftOverride` (employee + date) and `DayOverride` (whole date).
- `Title.show_in_name` controls `str(employee)`. Use `str(employee)` for
  display names.

Rules that are easy to get wrong:

- Creating an employee creates an `EmploymentPeriod` (signal) but **no
  pattern and no team**.
- Creating an employee who matches an existing `User` links the account **and
  creates a pending `CompanyMembership`**. With no matching user, no
  membership exists until signup or OIDC first login creates a pending one.
- `EmployeeTeam` and `TeamMembership` keep history. Close rows with
  `valid_to`; don't delete or rewrite them.
- Only company-wide `DayOverride` rows (`team__isnull=True`) are shown or
  edited. Every read must filter on that until team overrides get a UI.
- Unassigned employees appear in the company and "me" scopes, not in team
  scopes.
- Only `seed_staging` creates team-scoped overrides or ordinary
  (`role="member"`) team memberships today.

## Tenancy and authorization

Cross-tenant access is a security bug.

- The tenant is `request.company`, from the session. Never trust a company,
  team or child-object ID from the client: look it up scoped to the company
  and return 404 otherwise.
- Ladder (`work_schedule/auth.py`): platform → company → team, checked in
  addition to `schedule.*` permissions. API classes in
  `work_schedule/api/permissions.py` mirror the view decorators.
- `viable_memberships(user)` is the access list: active membership, and no
  passed `last_day` at that company.
- **Never silently switch companies.** If the session's company stops being
  viable, `TenantMiddleware` clears it and sets `company_repick`. While set,
  nothing auto-selects, including the picker with a single company. Only an
  explicit successful pick clears it (`company_picker`, `select_company`).
  Any new path that sets `company_id` must handle the marker.
- Platform admins fall back to the first company by design.
- `/accounts/` and `/api/v1/` are exempt from the picker redirect.
- Middleware order matters: `HTMXLoginRedirectMiddleware` above
  `TenantMiddleware` above `EmployeeDeactivationMiddleware`.
- `get_client_ip` trusts `CF-Connecting-IP`. This is safe only because the app
  is reachable solely through Cloudflare Tunnel. Revisit if that changes.

### Accounts

- Access is gated by membership, not `User.is_active`. Approval (both the API
  and the Django page) activates a legacy inactive user. Deactivation turns a
  user off only if the last day entered has already passed and no viable
  company remains.
- Employment status and account status are separate. Don't flip
  `User.is_active` anywhere new.
- No custom user model. `User` is the source of truth for identity;
  `Employee` is per company. Profile edits write both, for the current
  company only.
- OIDC resolves by `(issuer, sub)`, then email.
- Password changes need an OTP stamp (`otp_verified_at`, 5 minutes), including
  both admin routes (see `work_schedule/urls.py`). One OTP, one change. Apply
  the same wrapper to any new credential-resetting admin action.
- The admin lives at a non-default path. Axes records are superuser-only.

## API (Django Ninja)

- Session auth plus CSRF (`X-CSRFToken`).
- Every endpoint declares a `response=` schema and a permission class.
- New Vue-only features are API-only; don't build a parallel template.
- Register routers in `work_schedule/api/urls.py`. Order matters:
  `/teams/select/` must register before `/teams/{team_id}/`.
- `PATCH` saves only the fields sent. Clients should send only what changed.
- Every new endpoint needs a cross-tenant test and a test for each authz rung
  it touches.

### Concurrency

- Reorderable lists lock their parent with `lock_scope()` (`Company` for
  teams, `Team` for roles). Take that lock **before** writing any child row,
  or you can deadlock.
- Check-then-write paths need a transaction plus a row lock or a database
  constraint.

## Frontend

- Django writes the app name into `<meta name="app-name">`; read it with
  `appName()` from `lib/appName.ts`. `VITE_APP_NAME` is only the dev fallback.
- Use theme tokens (`bg-background`, `text-foreground`). Colours live in
  `assets/theme.css` as `light-dark()` pairs; check both themes.
- Links from Vue to Django pages are plain `<a href>`, never `<router-link>`.
- The router base is `/`. Don't add a Django catch-all under `/schedule/`,
  which would swallow the Django employee pages.
- Route guards and hidden buttons are UX only. The API enforces access. Still,
  don't show a link or fire a request the server will refuse (see
  `useSettingsAccess`).
- **Invalidate everything a write affects**: `["week"]`, `["employee"]`,
  `["employees"]`, `["employee-options"]`, `["team"]`, `["teams"]`,
  `["members"]`, `["user-options"]`, `["me"]`.
- Override saves use mutation key `["override"]` and refetch the week when the
  last one settles, because responses can arrive out of order.
- A failed query is not an empty list. Show an error and hide actions that
  depend on the missing data.
- Use `{% vite_asset %}`, never `{% static %}`, for Vue assets.
- Tests sit in `__tests__/` folders.

## Remaining Django pages (HTMX and Alpine)

- Views branch on the `HX-Request` header. The same URL must also work as a
  plain POST.
- Pass `request=request` to `render_to_string`, or context flags are silently
  false.
- After Alpine changes `hx-*` attributes, call `htmx.process()` in
  `$nextTick`.
- Never use `x-model` on a field with a server-rendered value; it overwrites
  it. Read the DOM into state in `init()` and mirror one way with `@input`.
  `x-model` is fine for data-attribute-driven modals.
- `@htmx:…` does not work as an Alpine directive. Add native listeners in
  `init()`.
- `{# … #}` comments are single-line only. Use `{% comment %}` otherwise.
- `HTMXLoginRedirectMiddleware` turns auth redirects into `HX-Redirect` so a
  login page is never swapped into a fragment.

### Modals

Use **Pattern B** for anything new or inside a swappable region: native
`onclick` calling `window.__openX` / `__closeX` / `__confirmX`, state on the
DOM element, a `window.__xWired` guard, query the dialog by ID. Reference:
`_week_picker.html`. The older Alpine-driven pattern can silently lose scope
during HTMX swaps. Use `.modal-animate`, and no translate utilities on the
`<dialog>`.

## Pattern form

The most intricate area: `pattern_form.html`, `_pattern_form_body.html`,
`_week_picker.html`.

- Panel `i` is calendar week `effective_from + 7*i`, **not** a cycle offset.
  Save maps it with `(base_target_offset + cal_offset) % cycle_weeks`.
- Split, edit-in-place or new is decided only by `effective_from` and which
  pattern covers that week.
- Reject `cycle_weeks > span_weeks` before writing. Edit-in-place alone may
  keep or reduce an oversized cycle on a truncated pattern.
- Shrinking a cycle deletes orphaned offsets; growing leaves them.
- Skip posted cells with `cal_offset >= cycle_weeks` in parse **and** save.
- Validation collects all errors and preserves entered values. A client cache
  preserves them across cycle-length swaps.
- Every save confirms through a modal; retroactive saves use
  `_retroactive_confirm.html`.
- Cycle arithmetic is anchored to a calendar epoch. Don't change the anchor.
- The client-side script has no automated coverage; test it in a browser.

## Migrations

- Check what production has applied before editing a migration. Edit in place
  only if production has never run it. Otherwise add a new one.
- `entrypoint.sh` migrates automatically on container start, so there is no
  manual step between deploy and migrate.
- Backfills must cover scheduled leavers: deactivation sets
  `Employee.is_active=False` immediately, while access lasts through
  `last_day`.
- Data must be moved before the column or table holding it is dropped.

### First multi-tenant production deploy (delete after it ships)

As of 2026-12-27, production is at `schedule` `0003` with no `accounts`
migrations.

- Back up the database first.
- Set `SEED_COMPANY_NAME` and `SEED_COMPANY_SLUG`, or `0005` fails on
  populated data. Set `APP_NAME` too.
- Employee roles are dropped on purpose. Record them first, then recreate
  teams and roles by hand.
- Check that your own account is a company admin afterwards (`0005` promotes
  the old "Management" group).
- `0014` fails if any employee has two open employment periods.

## Testing

- Django `unittest` `TestCase`, not pytest. **Module-level test functions are
  silently skipped**; put them in a class.
- Template-rendering tests need
  `@override_settings(CACHES=_LOCMEM_CACHES)`.
- Use `timezone.localdate()`, never `date.today()`. Timezone is
  `America/Toronto`.

Factories (`schedule/tests/factories.py`):

- `make_employee()` creates no pattern unless you pass `with_pattern=True` or
  `cycle_weeks=N`. Default email is fixed, so pass distinct ones for two
  employees in one company.
- It reuses the first company unless you pass `company=`.
- `make_management_user()` is a platform admin and company admin: the usual
  choice for gated views, but **not** for proving a company admin is refused
  cross-tenant.
- `make_manager_user()` has every `schedule.*` permission but only member
  role.

## Python conventions

- `except A, B:` and `except (A, B):` are both valid on 3.14. Use whatever the
  formatter produces; don't flag or churn either. `except (A, B) as e:` still
  needs parentheses.
- Add helpers to the matching section of `schedule/views.py`, which is large.
- New domain models get a `company` FK (and `team` if team-scoped).
- Emails have no request: pass the company explicitly.

## Branches and deployment

Feature branch → `staging` → `main`. Staging sits behind Cloudflare Access,
uses Mailpit and disposable data. Production is public. `seed_staging` runs
only with `DJANGO_STAGING` true.

Don't start self-serve onboarding or licensing unasked, and don't design in a
way that blocks them.
