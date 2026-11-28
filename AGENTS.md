# AGENTS.md

Guidance for AI coding agents (Claude Code, Cursor, Codex, etc.) working
in this repo. Read this before making changes. If something here
contradicts what you're about to do, flag it and ask.

## Project overview

A Django web app for managing employee work schedules. Managers add
employees, define recurring shift patterns (including multi-week
rotations), and set per-day overrides. Employees view their schedule
and sign up with a manager-provided email address.

Multi-tenancy landed in Branch 2: Company and Team models exist, every
scheduling root has a company FK, tenant context flows from session to
request via TenantMiddleware, and authz is enforced via an explicit
decorator ladder (platform → company → team). Branch A then made Team
the primary scheduling scope (the `Role` model is gone, replaced by
`TeamRole` + `EmployeeTeam`). Team and membership **UI** does not exist
yet; Branch C (settings refactor) builds it. The eventual SaaS name is
"docket"; the current instance becomes the multi-tenant SaaS and renames
to `docket.*` eventually. See `docs/MULTI-TENANCY.md` for the branch
record, including deferred work.

## Surface status (Vue vs Django)

The app is mid-migration from server-rendered Django to a Vue SPA. Know
which side a page lives on before editing it.

| Surface                                                        | Today                                                                                   |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Login (`/accounts/login/`)                                     | Vue                                                                                     |
| Schedule (`/schedule/`)                                        | Vue, served by `schedule_spa` at exactly `/schedule/`; week lives in `?week=YYYY-MM-DD` |
| Employee reading page (`/schedule/employees/<uuid>/defaults/`) | Django template, stays for now                                                          |
| Employee details (`.../details/`), pattern forms               | Django template (HTMX/Alpine)                                                           |
| Old home (`/schedule/home/`)                                   | Django template, deprecated and being removed; do not extend                            |
| Settings (`/schedule/settings/`)                               | Django template, being replaced in Branch C                                             |
| Signup, OTP, picker, waiting, profile, pw change               | Django templates                                                                        |

Branch C moves the Vue router base to `/` and mounts `/schedule/` and
`/settings/*` as sibling route trees. Django serves the shell at exactly
`/schedule/` (`schedule_spa`) and, from C1, at `/settings/` and
`/settings/<anything>` (renamed `app_spa`). Until it lands, treat the
router base as `/schedule/`.

The HTMX/Alpine sections below apply only to the remaining Django pages.
Do not add new HTMX/Alpine surface. New UI is Vue.

## Stack

- **Django 6.1.1**, Python 3.14
- **PostgreSQL 18** for persistence, **Redis 7** for cache
- **Django Ninja** for the `/api/v1/` API surface
- **mozilla-django-oidc** for OIDC login (Zitadel, PKCE public client)
- **Tailwind CSS** via `django-tailwind` (the `theme` app)
- **HTMX 2.x** and **Alpine.js 3.x**, vendored under `static/js/`
  (never CDN) — being phased out as pages move to Vue
- **Vue 3** + **shadcn-vue** + **Phosphor Icons** + **Pinia** + **Vue
  Router**, built with **Vite**, served via **django-vite**
- **`pnpm`** for frontend package management
- **WhiteNoise** + **`ViteAwareStorage`** for static assets
  (`ViteAwareStorage` resolves django-vite's manifest; everything else
  goes through `CompressedManifestStaticFilesStorage`)
- **django-axes** for login rate limiting
- **Resend** via `anymail` for transactional email
- **`uv`** for Python dependency management (not pip, not poetry)

## Commands

All manage.py commands must be prefixed with `uv run`. An exception is
`uv lock --check` as it is not using manage.py. All pnpm commands run
from `frontend/`.

**Before every commit**, run the full pre-commit sequence:

    cd frontend && \
    pnpm build && \
    pnpm test:unit --run && \
    cd .. && \
    uv run python manage.py collectstatic --noinput && \
    uv run python manage.py check && \
    uv run python manage.py test && \
    uv lock --check

The frontend build runs first so `collectstatic` picks up the latest
`static/vue/` output. `test:unit --run` is required — without `--run`,
vitest enters watch mode and hangs the script. `collectstatic` matters
more than it looks: static storage is manifest-based; a template
referencing a `{% static %}` file that isn't in `staticfiles.json`
raises `Missing staticfiles manifest entry` at render time. Whenever
you add or rename a static file, or rebuild the frontend, run
`collectstatic` before running tests.

## Architecture

    work_schedule/       # project settings, urls, wsgi, context processors,
                         #   TenantMiddleware, HTMX login-redirect middleware,
                         #   /api/v1/ mount
      api/               # NinjaAPI instance, per-project schemas, shared auth,
                         #   permissions.py (HasPerm, CompanyAdmin, TeamAdmin, ...)
    accounts/            # auth, signup, OTP, profile, admin gate, OIDC
                         #   backend, company picker, pending queue,
                         #   /api/v1/accounts/ + /api/v1/companies/ endpoints
      api.py             # plain-Django login + CSRF views; Ninja companies
      schemas.py         # Pydantic schemas for accounts API
      backends.py        # DocketOIDCBackend
    schedule/            # employees, patterns, shifts, schedule view
    theme/               # Tailwind config and compiled CSS
    templates/           # project-level templates (base.html, emails, partials)
    static/              # source static files
      vue/               # Vite build output (gitignored; served via ViteAwareStorage)
    staticfiles/         # collectstatic output, do not edit
    frontend/            # Vue SPA source
      src/
        components/      # Vue components (shadcn-vue, login, layout, schedule)
        composables/     # composition API helpers (useApi, login flows)
        views/           # route-level views
        router/          # index.ts (login), app.ts (schedule app; Branch C
                         #   restructures to base "/" with /schedule + /settings)
        stores/          # Pinia stores
        test/            # setup.ts, test-router.ts
        __tests__/       # component tests colocated per folder
    docs/                # living docs (see "Docs" section below)
    scripts/             # one-off dev scripts (db reset/restore)

Deployment (Docker Compose + Cloudflare Tunnel, staging + prod) is
documented separately — `docs/DEPLOYMENT.md` for prod,
`docs/STAGING.md` for staging. This file covers how to work on the
code, not how to run it. If you need to touch Docker, backups, or the
proxy config, ask first.

### Docs (living documents)

See `docs/README.md` for the full model. Short version:

- `docs/worklog/BUGREPORT.md` — active bugs on the current branch.
  Cleared at merge; survivors go to `ISSUES.md`.
- `docs/worklog/FIXED.md` — bugs fixed on the current branch.
  Cleared at merge; follow-ups extracted to `ISSUES.md`.
- `docs/design/SESSIONS.md` — chronological design rationale.
  Persistent across branches.
- `docs/design/CSP_PLAN.md` — deferred Content Security Policy branch
  plan. Phase 1 policy draft, Phase 2 nonce requirements, deployment
  caveats. Persistent. Read this before touching CSP.
- `docs/UX_BACKLOG.md` — forward-looking UX/feature requests. Persistent.
- `docs/ISSUES.md` — persistent queue of follow-ups awaiting a branch.
  Items move out of here and into a branch's worklog when picked up.
- `docs/STAGING.md` — staging environment setup (parallel stack, isolated
  data/tunnel/access). Reference, not lifecycle.
- `docs/DEPLOYMENT.md` — prod deployment, services, backups,
  branch flow. Reference.
- `docs/MULTI-TENANCY.md` — multi-tenancy branch record and durable
  plan. Covers model shape, tenant resolution, authz ladder, API
  foundation, deferred work (teams UI, home dual-serve, self-serve
  onboarding, RLS, Go rewrite). Read this before touching
  tenant-aware code.
- `docs/design/BRANCH_C_SETTINGS.md` — settings refactor plan (route
  tree, authz matrix, API surface, commit sequence C1–C10). Read this
  before touching settings, teams, memberships, or the Vue router.

Don't put design rationale into `FIXED.md` — it goes in `SESSIONS.md`.
Don't put active bugs into `ISSUES.md` — they go in `BUGREPORT.md`.

### Key models (`schedule/models.py`)

- `Company` — the tenant. Every scheduling root hangs off this.
- `Team` — scheduling sub-scope inside a company (Kitchen, Front
  House). Has `allow_member_view_all`. UI arrives in Branch C.
- `TeamRole` — team-scoped role label (Head Chef, Line Cook). Replaces
  the retired company-scoped `Role` model.
- `CompanyMembership` — user → company access. `role ∈ {admin,
member}`, `status ∈ {pending, active}`. The access gate — not
  `User.is_active`.
- `TeamMembership` — user → team (authz-scoped, history-carrying).
- `EmployeeTeam` — employee → team (scheduling-scoped,
  history-carrying, `is_default`). Carries the employee's `TeamRole`
  for that team.
- `Employee` — title, name, email, optional User link, `company` FK,
  `start_date`, `last_day`, `is_active`. **No role FK** — team and role
  come from `EmployeeTeam`; the "default team's role" is what list
  views display. **Split from CompanyMembership**: Employee holds
  scheduling data; membership holds access. One user can be an
  Employee at multiple companies.
- `EmploymentPeriod` — one continuous employment stretch.
  `end_date` is **exclusive** (first day NOT employed). Redundant
  `company` FK synced via `save()`.
- `ShiftPattern` — snapshot of an employee's default schedule for
  `[effective_from, effective_to)`, both Monday-aligned.
  `effective_to` exclusive; `None` open-ended. `cycle_weeks` (1–4),
  `Shift` rows keyed by `(week_offset, day)`. Redundant `company` FK
  synced via `save()`.
- `Shift` — one cell of a pattern. Missing means OFF. Derives company
  via pattern.
- `ShiftOverride` — per-employee per-date override. Derives company
  via employee.
- `DayOverride` — whole-date status (Closed, Holiday). Company-wide
  when `team` is null, team-scoped otherwise. **Only company-wide
  overrides are rendered or editable in UI today**; team-scoped UI is
  deferred.
- `Title` — company-scoped (Dr., Ms., Mr.). Stays company-wide;
  per-team forking is deferred.
- `OIDCIdentity` — `(issuer, subject)` → User. One user can have
  multiple identities (Zitadel, Keycloak later).

**Employee creation does not auto-create a ShiftPattern.** New hires
have no schedule until a manager sets one up. See "Pattern form domain"
below.

**Employee creation does not auto-create a CompanyMembership or an
EmployeeTeam.** Password signup creates a pending membership; OIDC
first-login creates a pending membership; manager addition of an
existing User goes through the approval flow. Access, scheduling, and
team assignment are separate decisions.

### Django template layout

    templates/                          # project-level
      base.html                         # global shell, htmx+alpine wiring
      partials/
        _messages.html
      emails/                           # transactional emails (HTML + txt)

    accounts/templates/registration/
      login_spa.html                    # Vue shell (/accounts/login/ — the only login path)
      signup.html, signup_verify_otp.html, signup_pending.html
      company_picker.html, waiting.html # Django pages (Vue deferred)
      password_change_form.html, password_change_done.html
      verify_otp.html, profile.html

    schedule/templates/schedule/        # remaining Django pages and pieces
      home.html                         # DEPRECATED, being removed; don't extend
      employee_defaults.html            # reading page (stays; per-employee edit entry)
      employee_details.html             # identity + deactivation edit page
      pattern_form.html                 # change / add / edit pattern
      settings.html                     # retired in Branch C (C10)
      print_schedule.html               # standalone, no base.html
      partials/                         # composed into pages
        _page_header.html               # home week nav + actions
        _page_state.html                # schedulePage Alpine component (home)
        _schedule_table.html
        _schedule_row.html
        _employee_header.html
        _identity_form.html             # included on details page
        _saved_patterns.html            # pattern history on reading page
        _pattern_form_body.html         # banner + grid + footer + submit JS
      modals/                           # <dialog> elements
        _override.html, _day.html,
        _add_employee.html, _add_employee_form.html,
        _print.html, _deactivate.html,
        _delete_pattern_confirm.html,
        _retroactive_confirm.html,
        _confirm_discard.html,
        _confirm_save_pattern.html,
        _confirm_save_details.html,
        _cancel_deactivation_confirm.html,
        _week_picker.html
      icons/
        _printer.html

    frontend/src/                       # Vue SPA
      components/Login/                 # LoginLayout, LoginOptions,
                                        #   PasswordLoginScreen,
                                        #   SsoRedirectScreen, PasswordField,
                                        #   FormErrorAlert, SubmitButton,
                                        #   BackToOptionsButton, LoginOptionCard
      views/Login.vue
      composables/useApi.ts
      composables/Login/                # useLoginMode, usePasswordLogin,
                                        #   useSsoLogin, useFormErrors
      router/index.ts                   # login; base switches on DEV vs prod
      router/app.ts                     # schedule app router (base /schedule/)
      stores/user.ts                    # Pinia (USE_STUB=false)
      test/setup.ts, test/test-router.ts
      __tests__/App.spec.ts

Pages orchestrate includes. Partials are composed into pages. Modals
are self-contained and either included from a page or conditionally
included (e.g. `_retroactive_confirm.html` only appears when the target
week is in the past).

## Code conventions

### Python

- **Python 3.14 syntax.** `except (A, B):` is the canonical form; keep
  it for consistency with the pre-3.14 codebase. PEP 758 (3.14) also
  permits the un-parenthesized `except A, B:` form, but the parens
  work in every version and match the rest of the code. Point out any
  occurrences that do not have parens.
- No custom user model. `Employee` links to Django's `User` via
  `OneToOneField(null=True)`. Employee is the source of truth for name
  and email; a `post_save` signal mirrors to User.
- Timezone: `America/Toronto`, `USE_TZ = True`. Use
  `timezone.localdate()` and `timezone.now()`, not `date.today()` or
  `datetime.now()`. Tests use `timezone.localdate()` for the same reason
  — a `date.today()` in a test can flake at midnight when the server's
  system timezone differs from `TIME_ZONE`.
- Test suite is `unittest`-style `TestCase`, not pytest. Factories live
  in `schedule/tests/factories.py` (schedule side) and
  `accounts/tests/factories.py` (accounts side).
- `schedule/views.py` is large and sectioned by comment banners. Add new
  helpers to the right section rather than appending at the bottom.

### Settings you'll reach for

- `settings.SITE_URL` — absolute base URL for building links in emails
  and the QR code. Derived from env.
- `settings.APP_NAME` — branded app name. Context processor exposes it
  as `{{ app_name }}` in every template. Set via `APP_NAME` env var.
- `settings.CYCLE_EPOCH` — anchor Monday for computing which week of a
  multi-week cycle a given date falls on. The cycle-offset arithmetic
  (`_cycle_offset`, `_week_offset_for`) is anchored to this date.
- `settings.OIDC_ENABLED` — True when `OIDC_OP_BASE_URL` and
  `OIDC_RP_CLIENT_ID` are set in the environment. Controls whether
  the login UI renders the "Sign in with Zitadel" button. The OIDC
  backend (`accounts.backends.DocketOIDCBackend`) is always in
  `AUTHENTICATION_BACKENDS`; it just can't complete a login without
  credentials. PKCE public client — no client secret.
  `OIDC_RP_CLIENT_SECRET` is deliberately empty.
- `settings.LOGIN_REDIRECT_URL` — `/schedule/home/`. After login,
  Django's middleware chain routes based on the user's memberships
  (0 → waiting, 1 → auto-select, 2+ → picker). The Vue login API
  endpoint returns this as `redirect_url`; the client does a full
  page navigation so the middleware runs.

### Django templates

- `{# ... #}` is **single-line only**. It does not span newlines; a
  multi-line comment with `{# ... #}` renders literally. Use
  `{% comment %} ... {% endcomment %}` for anything multi-line.
- Server-rendered values in form fields matter. See HTMX/Alpine section
  below before touching any form.

### Factories (`schedule/tests/factories.py`)

- **`make_employee()` defaults to `with_pattern=False`.** Post-Session 8,
  Employee creation does not auto-create a ShiftPattern — matching the
  app. Tests that need a pattern opt in explicitly:
  - `make_employee(with_pattern=True)` — one open-ended pattern anchored
    to the Monday of `start_date`.
  - `make_employee(cycle_weeks=N)` — implies `with_pattern=True`. Passing
    `cycle_weeks=1` explicitly _does_ create a pattern; only omitting the
    arg entirely gives you no pattern.
  - This is the #1 surprise for new agents writing tests. If your test
    touches `employee.patterns` or expects a schedule to render, it needs
    `with_pattern=True` or `cycle_weeks=N`.
- **`make_manager_user()` grants every `schedule.*` permission** (via
  queryset, so newly-added perms are auto-granted) but is **not** a
  superuser and is **not** in the "Platform Admin" group. Post-Branch-2,
  `make_manager_user` also grants a `role="member"` CompanyMembership at
  the test's first company (or a fresh one) so tenant enforcement has a
  context. Sufficient for permission-only views (home, QR,
  `/api/v1/smoke/me/`); insufficient for views gated on
  `company_admin_required`.
- **`make_management_user()` = `make_manager_user()` + Platform Admin
  group membership + `role="admin"` CompanyMembership at the test's
  first company.** This is the shape you want for most write views and
  all `settings_*` views after SEC-006 — those require an active
  company-admin membership AND the underlying permission. Reach for
  this first when a test needs to hit a gated view.
- **The `_manager()` / `make_manager()` helpers in test files are thin
  wrappers around `make_management_user()`.** If you see `_manager(client)`
  in `test_details.py` or `make_manager()` in `test_settings.py` /
  `test_overrides.py` / `test_print.py` / `test_pattern_forms.py`, they're
  just convenience constructors. New tests can call
  `make_management_user()` directly — prefer that over adding another
  wrapper.
- The factory uses `date.today()` for `start_date` default (minor
  deviation from the timezone rule; fine in practice because most tests
  override `start_date` explicitly).

## Pattern form domain

`pattern_form.html` + `_pattern_form_body.html` + `_week_picker.html`
form the change/add/edit surface. It's the most complex area of the
codebase — read this before touching it.

### Semantics

- A pattern covers `[effective_from, effective_to)`. Both are Monday
  dates. `effective_to = None` means open-ended.
- The form's "panel" index (`week_0`, `week_1`, ...) is a **calendar-week
  index relative to `effective_from`**, not the target pattern's cycle
  offset. Panel `i` = calendar week `effective_from + 7*i`.
- Save translates `(cal_offset, day)` → `(target_offset, day)` via
  `(base_target_offset + cal_offset) % cycle_weeks`. This is what makes
  edits land on the week the manager was looking at even when
  `effective_from` isn't congruent with `CYCLE_EPOCH`.

### Save behavior

- Split vs edit-in-place vs new is decided entirely by the submitted
  `effective_from` and which pattern covers that week. There is no mode
  flag.
- A target-span check rejects `cycle_weeks > span_weeks` before any
  writes — span is `effective_to - effective_from` for split/edit-in-
  place, or `next_pattern.effective_from - effective_from` for new.
  This prevents writing offsets the pattern will never display.
  **Exception:** the edit-in-place handler allows unchanged or reduced
  cycles on a truncated pattern (`cycle_weeks > span_weeks AND
cycle_weeks > pattern.cycle_weeks`). Change/add has no such exception.
- Cycles-shrinking deletes orphan offsets (`week_offset >= cycle_weeks`)
  on save. Growth leaves them alone.

### Validation and value preservation

- Grid validation collects ALL errors before re-rendering, and stashes
  every successfully-parsed cell in `submitted_shifts`
  (`SimpleNamespace(start_time, end_time)` keyed by `(cal_offset, day)`).
  The error re-render uses those values instead of covering-pattern
  prefill. Parse-failed or half-parsed cells are dropped — no clean way
  to render them for the `|time` filter.
- The client-side `valueCache` in `_pattern_form_body.html`'s script
  snapshots visible time input values on `htmx:beforeRequest` (cycle
  picker), restores them from `htmx:afterSwap`. Persists across
  shrink-then-grow. Cleared on submit and on week change.
- Hidden-week POST cells (`cal_offset >= cycle_weeks`) are skipped in
  both parse and save loops. Without this, a stale `week_2` cell from a
  cycle-shrink swap would modulo-map back onto a visible offset and
  overwrite it.

### Confirmations

- Every save routes through a confirmation modal.
- Non-retroactive: `_confirm_save_pattern.html`.
- Retroactive: `_retroactive_confirm.html` (dual-duty — it _is_ the
  warning AND the save confirmation, one click).
- Cancel routes through `_confirm_discard.html` (unsaved-changes
  warning).
- Wiring: `_pattern_form_body.html`'s submit interceptor routes to the
  correct modal based on `is_retroactive` and the current
  `retroactive_confirmed` state. `data-save-confirmed` on
  `#pattern-form-body` bypasses the interceptor on the final resubmit.

## HTMX and Alpine conventions

Applies to the remaining Django pages only. These are the sharp edges.
Read carefully.

### HTMX

- Views branch on `request.headers.get("HX-Request") == "true"`. The
  same URL serves both HTMX clients (return a fragment) and plain POSTs
  (redirect). Never require HTMX.
- HTMX reads `hx-post` / `hx-target` when it **processes** an element,
  not at request time. When Alpine binds those attributes dynamically,
  call `htmx.process(form)` in `$nextTick` after Alpine updates the
  attributes, or the request goes to the wrong URL.
- For fragment responses that need context processors (`perms`,
  `is_platform_admin`, `is_company_admin`, `is_team_admin`, `app_name`),
  use `render_to_string(template, context,
request=request)`. Without `request=`, `RequestContext` isn't
  populated and template conditionals silently evaluate to false.
- For out-of-band swaps, return multiple fragments concatenated in one
  `HttpResponse`. HTMX takes the first non-oob element as the primary
  swap and processes the rest as `hx-swap-oob`.
- `HX-Retarget` + `HX-Reswap` headers redirect the swap target. Used for
  validation failures that need to render inside a modal instead of
  replacing the main content.
- **Content inserted by an HTMX swap needs Alpine re-init.** `base.html`
  has a global listener that calls `Alpine.initTree(root)` on every
  `htmx:afterSwap`. `initTree` is idempotent.

### HTMX session expiry

`work_schedule/middleware.py::HTMXLoginRedirectMiddleware` catches HTMX
requests that redirect to `settings.LOGIN_URL` (302 from
`@login_required`) and rewrites them to `204 + HX-Redirect`. Without it,
HTMX follows the redirect, receives the login page HTML (200), and
swaps it into the fragment target — the user sees the login form
embedded in a schedule slot. Same middleware catches the deactivation
middleware's kick-out redirect.

**Middleware ordering is load-bearing.** `HTMXLoginRedirectMiddleware`
must appear _before_ `EmployeeDeactivationMiddleware` in `MIDDLEWARE`.
The deactivation middleware's 302 short-circuits the stack; if the
HTMX redirect middleware is below it, its response phase never sees
the 302 and the fragment swap happens anyway.

### Alpine

- **Register every component in a `<script>` block that includes once
  per page**, typically inside a partial (`_page_state.html` for the
  home page; the pattern form registers its own components inside
  `_pattern_form_body.html`). Do not scatter `Alpine.data(...)` calls.
- **Never use `x-model` on a form field whose initial value is
  server-rendered.** Alpine writes state to the DOM on init, which
  clobbers Django's rendered value. Symptoms: the field is empty on
  first interaction despite being filled in HTML, or a server-error
  re-render loses the submitted value. This has cost us hours.
- **For server-rendered forms, mirror one-way:**
  - State is declared as `addEmployeeFirstName: "",` etc.
  - `init()` reads the DOM into state: `this.addEmployeeFirstName =
read("first_name");`
  - Each input gets `@input="addEmployeeFirstName = $event.target.value"`.
  - State is never written back to the DOM except when explicitly
    clearing the form after a successful save.
- **For modals whose state comes from data attributes** (e.g. override
  modal opened by a cell button), `x-model` is fine — no server-rendered
  value to clobber.
- **Never use `@htmx:afterRequest` or `@htmx:beforeSwap` as Alpine
  directives.** The `:` is parsed as a modifier separator; the listener
  never attaches. Instead, register native listeners in the component's
  `init()`:

      this.$el.addEventListener("htmx:afterRequest", (e) => {
          if (e.detail.elt?.id === "override-form") { /* ... */ }
      });

  Route by `e.detail.elt.id` so one handler can serve multiple forms.

- **Alpine scope can be lost across HTMX swaps.** When a modal's submit
  button calls an Alpine method (`@click="handleSave"`), and the modal
  lives inside a form whose parent gets swapped mid-dispatch, the
  method can throw `this.close is not a function` or similar. The throw
  is often swallowed by Alpine's error handler (silent failure with no
  console output). This is why Pattern B modals exist — see below.
  Diagnose by wrapping the method with logging and checking
  `data.close !== undefined` before trusting it.

### Modal patterns

Two patterns coexist. Both use `.modal-animate` (defined in `base.html`)
for enter/exit transitions via `@starting-style`. Don't reimplement.

**Don't put Tailwind's `top-1/2 left-1/2 -translate-x-1/2
-translate-y-1/2` on the dialog.** The `.modal-animate` CSS handles
positioning, and the utility transforms conflict with the scale
animation.

#### Pattern A — Alpine-driven (older)

Used by `_add_employee.html`, `_day.html`, `_print.html`,
`_override.html`, `_deactivate.html`, `_delete_pattern_confirm.html`.

    <dialog
        id="..."
        x-data="{ closing: false }"
        x-effect="
            if (isOpen && !$el.open) $el.showModal();
            if (!isOpen && $el.open && !closing) {
                closing = true;
                setTimeout(() => { $el.close(); closing = false; }, 200);
            }
        "
        :class="{ 'is-closing': closing }"
        @cancel.prevent="isOpen = false"
        @close="isOpen = false"
        class="modal-animate fixed rounded-xl p-0 backdrop:bg-black/40 w-full max-w-sm m-0"
    >

- Each dialog owns its own `closing` flag. Don't put the delay logic
  in a parent component method.
- `@cancel.prevent` routes ESC through the animated close.
- **When to use:** modal state is Alpine-driven, trigger is an Alpine
  `@click` inside a non-swapped region, form fields come from `x-model`
  or data attributes. Fine for admin-style modals that live outside the
  pattern form.
- **Fragile when:** the modal is included from inside an HTMX-swappable
  region and its submit button calls an Alpine method on the parent
  component.

#### Pattern B — native-button (newer, preferred for new Django work)

Used by `_retroactive_confirm.html`, `_confirm_discard.html`,
`_confirm_save_details.html`, `_cancel_deactivation_confirm.html`,
`_confirm_save_pattern.html`, `_week_picker.html`.

    <dialog
        id="my-modal"
        aria-labelledby="my-modal-title"
        class="modal-animate fixed rounded-xl p-0 backdrop:bg-black/40 w-full max-w-sm m-0"
    >
        <h2 id="my-modal-title" class="...">Title</h2>
        <button
            type="button"
            onclick="window.__closeMyModal?.()"
            class="..."
        >Cancel</button>
        <button
            type="button"
            onclick="window.__confirmMyModal?.()"
            class="..."
        >Confirm</button>
    </dialog>
    <script>
        (() => {
            if (window.__myModalWired) return;
            window.__myModalWired = true;
            const dialogEl = () => document.getElementById("my-modal");
            const dismiss = () => {
                const d = dialogEl();
                if (!d || !d.open || d.classList.contains("is-closing")) return;
                d.classList.add("is-closing");
                setTimeout(() => { d.close(); d.classList.remove("is-closing"); }, 200);
            };
            window.__openMyModal = () => { const d = dialogEl(); if (d && !d.open) d.showModal(); };
            window.__closeMyModal = dismiss;
            window.__confirmMyModal = () => { /* ... */ dismiss(); };
            document.addEventListener("keydown", (e) => {
                if (e.key !== "Escape") return;
                const d = dialogEl();
                if (d && d.open) { e.preventDefault(); dismiss(); }
            }, true);
        })();
    </script>

- State lives entirely on the DOM element (`classList.contains("is-closing")`)
  and in `data-*` attributes or form fields. No Alpine state on the
  dialog itself.
- Buttons use native `onclick`, not Alpine `@click`. This sidesteps the
  Alpine-scope-lost-during-HTMX-swap failure mode entirely.
- Dismiss helpers exposed on `window.__closeXxx` / `window.__confirmXxx`
  for other scripts to call (e.g. the submit interceptor chains through
  two modals by calling the next one's `window.__openXxx`).
- Guard with a `window.__myModalWired` flag so the script block is a
  no-op if HTMX ever re-inserts the modal (idempotent).
- **When to use:** new Django modals, especially any triggered from
  inside `_pattern_form_body.html` or other HTMX-swappable regions.
  New modals on Vue pages use shadcn-vue `Dialog`, not either pattern.
- **Note:** some Pattern B modals (e.g. `_week_picker.html`) use Alpine
  for their internal state (calendar view, selected week) but keep the
  dialog's open/close on `window.__openXxx`/`window.__closeXxx` and
  don't trust `this.$el` inside close helpers — always query the dialog
  via `document.getElementById`. See `_week_picker.html` for the
  reference implementation.

#### Confirmation modals

A common sub-class. All use Pattern B and follow the same shape:

| Modal                               | Trigger                                            | Confirm behavior                                          |
| ----------------------------------- | -------------------------------------------------- | --------------------------------------------------------- |
| `_confirm_discard.html`             | Any Cancel button that would abandon unsaved edits | Navigates to `href`                                       |
| `_confirm_save_pattern.html`        | Non-retroactive pattern Save                       | Sets `saveConfirmed`, resubmits                           |
| `_retroactive_confirm.html`         | Retroactive pattern Save                           | Sets `retroactive_confirmed` + `saveConfirmed`, resubmits |
| `_confirm_save_details.html`        | Details-page Save                                  | Sets `confirmed`, resubmits                               |
| `_cancel_deactivation_confirm.html` | Details-page "Cancel deactivation"                 | Submits hidden sibling form                               |
| `_delete_pattern_confirm.html`      | Any Delete-pattern button                          | Submits hidden form                                       |
| `_deactivate.html`                  | Any "Set Last Day" button                          | Whole modal is the form; submit posts last_day            |

Wired via `openConfirmDiscardModal(href)`, `window.__openConfirmSavePattern(name)`,
`openDeactivateModal(button)` (data-attribute driven), etc. New
confirmations should follow the same shape — verify the modal file
matches the pattern above before adding one.

### Tooltips vs errors

Two distinct visual languages:

- **Tooltips** — gray italic, small, right-aligned in the field's label
  row. Neutral guidance ("Please enter a first name", "That doesn't
  look like an email"). Appear only after the user has interacted with
  the form (`dirty` flag). Suppress while the field is valid.
- **Errors** — red, under the field. Come from the server (Django form
  validation). Never produced client-side.

Client-side validation never blocks submission from the user's point of
view; it disables the Save button as a hint. The server is always the
final authority.

## Vue and router conventions

- **Django owns most URLs under `/schedule/`.** The employee reading,
  details, and pattern pages are Django templates. The shell is served
  only at the exact path `/schedule/`; never add a catch-all under
  `/schedule/`. `/settings/` has no Django pages of its own, so a
  scoped catch-all there is fine.
- **Schedule week state lives in the query string** (`?week=`). Router
  redirects and menu links must preserve it or set it deliberately.
- **Links from Vue to a Django page are plain `<a href>`** (full page
  navigation), never `<router-link>`. The router has no route for them
  and would 404 client-side.
- **Links from Django to Vue pages are full navigations too.** Don't
  assume shared state across the boundary; Pinia state resets.
- Server state (lists, detail) goes through the API; invalidate query
  keys after mutations (e.g. `["employees"]`, `["team", id]`,
  `["week"]`).
- Settings route guards read the user's highest scope (platform →
  company → team → member) from the user store. Guards are UX only; the
  API enforces authz.

## API conventions (Django Ninja)

The app is migrating from server-rendered HTML to a Vue SPA backed
by a Django Ninja API, eventually replaced by a Go backend. Every
feature ships **both** an HTML surface (while one exists) and an
`/api/v1/` endpoint. For new Vue-only surfaces (Branch C settings),
API-only is correct; don't build a parallel Django template.

- **Namespace:** `/api/v1/`. Version locked at v1 until API-only
  ships. Bump only when a breaking change is unavoidable and the
  SPA/Go consumers need a staged migration.
- **Auth:** session-based, via `work_schedule.api.auth.session_auth`.
  CSRF comes from Django's `CsrfViewMiddleware` + the `X-CSRFToken`
  header (same header HTMX already sends). Token auth is a later
  branch, timed with Go.
- **Permissions:** Ninja permission classes in
  `work_schedule/api/permissions.py`. Class names mirror the view
  decorators (`company_admin_required` → `CompanyAdmin`). Every
  endpoint that gates on a decorator on the HTML side uses the
  matching permission class on the API side.
- **Tenant scoping is mandatory.** Tenant comes from `request.company`
  (session), never from the client. If a path contains a company ID
  (`/companies/<id>/...`), the handler must verify it equals
  `request.company.id` (platform admins excepted) or return 404.
  Child resources (`/teams/<id>/`, `/employees/<eid>/`, titles,
  memberships) must be fetched through a company-scoped selector, never
  `Model.objects.get(pk=...)`. Cross-tenant access is a security bug;
  add a test for it on every new endpoint.
- **Response schemas:** Pydantic v2 `Schema` per app in
  `schemas.py`. Every endpoint declares `response=Schema` —
  untyped responses are not permitted.
- **Docs:** `/api/v1/docs` and `/api/v1/openapi.json` are gated to
  `is_staff`. They enumerate the full API surface and are not
  tenant-facing.
- **Shared logic:** business logic lives in `schedule/services.py`
  (writes) and `schedule/selectors.py` (reads), called by both the
  HTML view and the API endpoint. Selectors take `company` (and
  `team` where relevant) as their first argument. Rejected pattern:
  HTML views calling the API over HTTP — overhead with no benefit
  before the Go split.
- **Tests:** `self.client` + `force_login` for API tests — exercises
  the full stack (middleware, CSRF, session auth). Same factories
  as HTML tests; no separate API-only factories.
- **Router registration:** `work_schedule/api/urls.py::register_routers`.
  Called once from `work_schedule/urls.py` before `urlpatterns` is
  built. Feature branches add their router registration there.

## Auth and admin gating

Multi-tenancy added a session-company layer, an admin ladder, and an
OIDC backend on top of the existing password + OTP flows. Read this
before touching `work_schedule/middleware.py`,
`work_schedule/auth.py`, `accounts/views.py`, `accounts/backends.py`,
`work_schedule/urls.py`, or `accounts/admin.py`.

### The admin ladder

Four decorators in `work_schedule.auth`:

- `platform_admin_required` — `is_staff`, superuser, or `Platform
Admin` group member.
- `company_admin_required` — platform admin OR active
  `CompanyMembership(role="admin", status="active")` at
  `request.company`.
- `team_admin_required` — company admin OR active
  `TeamMembership(role="admin")` at `request.team`.
- `any_admin_required` — alias for `team_admin_required`. The
  workhorse.

Ladder semantics: platform implies company implies team. Each decorator
reads `request.company` (and `request.team` where relevant), which
`TenantMiddleware` sets. Every view also has a
`@permission_required("schedule.X")` — the ladder is the second layer,
the permission is the first.

### Tenant context and middleware

`TenantMiddleware` (in `work_schedule/middleware.py`) sets
`request.company` from `session["company_id"]`, validated against
`viable_memberships(user)` on every request. Resolution order:

1. session company, if still viable
2. platform admin → first company
3. single viable membership AND no session choice → auto-select
4. otherwise → None

When `TENANT_ENFORCEMENT=True` (default), an authed user with
`request.company = None` on a non-exempt path redirects to the picker.

**Stale session is rejected, not silently substituted.** An open form
for Company A must not target Company B if A becomes invalid mid-edit.
`_resolve_company` returns None and clears the session; the user
re-picks via the picker.

**Middleware ordering.** `HTMXLoginRedirectMiddleware` must sit above
`TenantMiddleware`, which must sit above
`EmployeeDeactivationMiddleware`. Both of the latter can short-circuit
with 302s that HTMX would otherwise follow and swap into fragments.

### OIDC backend

`accounts.backends.DocketOIDCBackend` resolves by `(issuer, sub)`
identity first, then email. On first login, creates a User and pending
`CompanyMembership` only when an active unlinked Employee exists for
the claimed email. `get_or_create_user` override merges `iss`/`sub`
from the id_token payload into userinfo — Zitadel's userinfo endpoint
omits `iss`.

### OTP-gated password change

Two entry points, both gated by the same `otp_verified_at` session stamp
(set by `verify_otp` on success, valid 5 min):

1. **Accounts flow** — `OTPGatedPasswordChangeView` (subclass of
   `PasswordChangeView`). `dispatch()` redirects to `verify_otp?next=…`
   if the stamp is missing. `form_valid` clears the stamp on successful
   save. Uses `PasswordChangeForm` (old_password + new).

2. **Admin flow** — two overrides in `work_schedule/urls.py`:
   - `admin.site.password_change = _admin_password_change_redirect` —
     redirects the self-service entry point (`/admin/password_change/`)
     to `accounts:password_change`.
   - `_OTPGatedUserAdmin._otp_gated_password_change` — swaps the
     per-user form route (`/admin/auth/user/<id>/password/`) for a
     wrapper that checks the stamp then delegates to
     `user_change_password`. Covers both self-change and other-user
     reset. Clears the stamp after successful POST (redirect status);
     preserves it for GET and validation-error POSTs. Uses
     `AdminPasswordChangeForm` (new only, no old_password).

**Success signal:** `user_change_password` returns a redirect (3xx) on
save success and a `TemplateResponse` (200) on GET or invalid POST.
That's the reliable check for "did the save happen" — no need to
re-inspect the form.

**If you add another admin action requiring OTP**, follow the same
pattern: subclass the relevant `ModelAdmin`, override `get_urls()` to
wrap the target route in an `admin_view`-wrapped view that checks
`_recently_verified(request)` then delegates.

### Axes admin

`accounts/admin.py` re-registers `AccessAttempt` and `AccessLog` with
subclasses that restrict all permission methods (`has_view`, `has_add`,
`has_change`, `has_delete`, `has_module`) to superusers. Axes creates
these records automatically; nobody should forge them through admin. If
you add another method (e.g. a bulk action), override its permission
check too — the superuser gate is the whole point.

## Testing

- `unittest` TestCase. Factories in `schedule/tests/factories.py` and
  `accounts/tests/factories.py`.
- Every test class that hits a template needs
  `@override_settings(CACHES=_LOCMEM_CACHES)` because the cache is Redis
  in prod.
- Every new API endpoint needs a cross-tenant test (user in Company A
  cannot read or write Company B's resource) and a test per rung of the
  authz matrix it touches.
- Test files by concern:

  **schedule/tests/**
  - `test_home.py` — schedule view
  - `test_employee.py` — employee reading page
  - `test_details.py` — employee details page (`/details/`)
  - `test_overrides.py` — shift and day overrides
  - `test_print.py` — print view + QR code
  - `test_notifications.py` — transactional emails
  - `test_models.py`, `test_helpers.py`, `test_cycle.py`
  - `test_middleware.py` — TenantMiddleware, deactivation (per-company),
    HTMX login-redirect
  - `test_signals.py` — EmploymentPeriod creation, User↔Employee sync
  - `test_views_edges.py` — auth/permission edge cases across views,
    access matrix, plus `Sec006AccessMatrixTests` and
    `WriteWithoutReadPermissionTests`
  - `test_settings.py` — settings page + lifecycle permissions
    (retired with the Django settings page in Branch C)
  - `test_picker.py` — company picker + companies API
  - `test_management.py` — clear_lockouts command
  - `test_login_api.py` — /api/v1/accounts/login/ + /api/v1/csrf/
  - `test_pattern_forms.py` — change/add form and preview
  - `test_pattern_edit.py` — pattern edit page
  - `test_pattern_alignment.py` — cycle/calendar alignment
  - `test_pattern_resolution.py` — `_pattern_for_week`
  - `test_delete_pattern.py` — delete_pattern view
  - `test_week_picker.py` — calendar week picker
  - `test_employees_for_week.py` — employment-period overlap query

  **accounts/tests/**
  - `test_forms.py` — signup, profile, password change forms
  - `test_oidc.py` — DocketOIDCBackend unit tests
  - `test_oidc_flow.py` — OIDC callback flow integration
  - `test_emails.py` — send_email wrapper, HTML→text conversion,
    EMAIL_HTML_ENABLED behavior
  - `test_login_api.py` — login view, CSRF view, companies API
  - `test_login.py` — login view
  - `test_approval.py` — membership-based pending queue + approval flow
  - `test_context_processors.py` — pending_accounts, auth_flags
  - `test_signup.py` — signup flow, rate limit, stale session
  - `test_password_change.py` — accounts + admin OTP-gated password
    change
  - `test_otp.py` — OTP service (generate, verify, cooldown)
  - `test_profile.py` — profile view
  - `test_management.py` — management commands
  - `test_views_edges.py` — auth edges for signup/verify/profile
  - `test_axes_admin.py` — Axes admin permission overrides

- Notifications are tested with
  `@patch("schedule.notifications.send_email")`.
- The HTMX branches of `set_override`, `set_day_override`, and
  `add_employee` currently have **no test coverage**. If you touch them,
  consider adding tests using `self.client.post(url, data,
HTTP_HX_REQUEST="true")`.
- The pattern form's client-side JS (value cache, submit interceptor,
  week picker) has no Django-side coverage. Verify manual browser
  behavior when touching it.

## Gotchas and things we've learned the hard way

- **`collectstatic` before `test`.** Missing manifest entries take down
  every page. Pre-commit script handles it; if you run tests manually,
  run collectstatic first.
- **The `.env` file is load-bearing.** `settings.py` reads `APP_NAME`,
  `SITE_URL`, `POSTGRES_*`, `REDIS_URL`, `RESEND_API_KEY`,
  `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`. Missing
  keys fail at startup, not at first use.
- **Favicon cache is aggressive.** After changing `favicon.ico` or
  `favicon.svg`, hard refresh or open a private window. Logging out and
  back in also refreshes the tab in most browsers. Don't chase this as
  a bug.
- **Safari's native `<input type="date">` has no calendar picker.** It
  shows three inline segments. This is Safari's UI, not a bug in our
  code. Chrome/Edge/Firefox show a picker. If someone wants uniform
  picker UI, the answer is a library (Flatpickr), not CSS hacks.
- **`home.html` renders messages via an out-of-band swap on HTMX
  saves.** If you add a new HTMX success path that sets a
  `messages.success()`, include the `_messages.html` fragment in the
  response (see `add_employee` in `views.py` for the pattern).
- **`make_employee()` defaults to `with_pattern=False`.** See Factories
  section. This is the #1 test-writing gotcha. It also defaults to
  `company=None` (auto-created unless passed) — most tests want
  `company=self.company` explicitly.
- **`User.is_active` is not the access gate.** Password signup and
  OIDC first-login both create `is_active=True`. Access is gated by
  `CompanyMembership.status` + `viable_memberships`. Tests that assert
  `is_active` on signup or approval are testing the wrong field.
- **Don't use `{% static 'vue/index.js' %}` in Vue-serving templates.**
  Use `{% vite_asset 'src/main.ts' %}` (django-vite). `{% static %}`
  bypasses the manifest and reintroduces the double-mount crash —
  split chunks reference the unhashed `./index.js` while the template
  loads the hashed file, so Vue executes twice.
- **Prod/dev SSO visibility reads different sources.** Prod reads
  `window.__LOGIN_CONFIG__.oidcEnabled` (server-injected).
  Dev reads `VITE_OIDC_ENABLED` (Vite serves the shell, no Django
  render). `LoginOptions.vue` gates on `import.meta.env.DEV`.
- **Alpine `@click` on submit buttons inside HTMX-swappable forms can
  lose scope.** Symptom: the method runs but throws `this.X is not a
function`; Alpine swallows the error and the action silently no-ops.
  Use Pattern B modals (native `onclick` + `window.__xxx` helpers) for
  anything inside the pattern form. Diagnose by wrapping the method
  with `console.log(this)` and checking whether the expected properties
  are on `this`.
- **`_grid_weeks_for_form` has two modes.** Calendar mode (change/add)
  looks up which pattern covers each panel's calendar week. Direct
  mode (edit) pulls from the pattern's own cycle offsets. They produce
  identical results for non-truncated patterns. If you touch it, make
  sure both modes still hold.
- **Cycle-offset arithmetic must be calendar-anchored, not offset-
  anchored.** `_cycle_offset(week_start, cycle_weeks)` uses
  `CYCLE_EPOCH` as the anchor. Prefill, save, and notification-diff all
  depend on this being consistent. Don't touch the anchor without
  understanding the blast radius.
- **`MIDDLEWARE` order is significant for `HTMXLoginRedirectMiddleware`
  vs `EmployeeDeactivationMiddleware`.** If you reorder, keep the HTMX
  one above the deactivation one or HTMX requests against an expired
  account will get a raw 302 → login page swapped into the fragment
  instead of an `HX-Redirect`. See the "HTMX session expiry" section.
- **Admin password change clears `otp_verified_at` on successful save.**
  Both the accounts flow (`form_valid`) and the admin per-user route
  (after `user_change_password` returns a redirect) clear the stamp.
  One OTP unlocks one password change. Don't preserve the stamp across
  a successful save "for convenience" — that would let an admin reset N
  passwords per OTP while the accounts flow enforces one-per-change.

## What NOT to do

- Don't add a CDN link for HTMX or Alpine. Vendor under `static/js/`.
- Don't add new HTMX/Alpine surface. New UI is Vue.
- Don't add `x-model` to a form field whose value comes from a Django
  template variable.
- Don't use `@htmx:` as an Alpine directive.
- Don't put animated modal logic in a parent component method. Use the
  local `x-data="{ closing: false }"` (Pattern A) or the DOM-managed
  Pattern B with `window.__closeXxx`.
- Don't add a new Django modal using Pattern A if it will be triggered
  from inside `_pattern_form_body.html` or another HTMX-swappable
  region. Use Pattern B.
- Don't add new tests without the `@override_settings(CACHES=...)`
  decorator when the test loads any template.
- Don't add `make_employee()` calls without thinking about whether the
  test needs a pattern (`with_pattern=True` or `cycle_weeks=N`).
- Don't reorder `HTMXLoginRedirectMiddleware` below
  `EmployeeDeactivationMiddleware` in `MIDDLEWARE`. See Gotchas.
- Don't bypass the OTP gate on admin password change — both entry
  points (`/admin/password_change/` and
  `/admin/auth/user/<id>/password/`) are covered by the same session
  check. If you add a new admin action that resets credentials or
  similar, follow the same wrapper pattern.
- Don't build licensing or self-serve onboarding until those branches
  are explicitly started. Don't design in ways that block them, either.
- Don't reference the retired `Role` model or `Employee.role`. Roles
  are `TeamRole`, assigned via `EmployeeTeam`.
- Don't trust a company or team ID from the client without checking it
  against `request.company`. See "API conventions".
- Don't add a catch-all SPA route under `/schedule/`, and don't use
  `<router-link>` for Django-served pages. See "Vue and router
  conventions".
- Don't reformat large unrelated chunks of a file in a bug-fix commit.
  Keep diffs surgical.
- Don't use `{% static %}` for Vue assets. Use `{% vite_asset %}`.
  See Gotchas.
- Don't flip `User.is_active` when handling employment lifecycle.
  Deactivate/reactivate is a `CompanyMembership.status` change, not
  an account change.
- Don't rely on `is_management` — it's retired. Templates read
  `is_platform_admin` / `is_company_admin` / `is_team_admin`
  from `auth_flags` context processor.

## Direction and habits to preserve

Multi-tenancy has landed (Company + Team models, FK on scheduling
roots, session-based tenant resolution, decorator ladder for authz).
See `docs/MULTI-TENANCY.md`. What's still ahead:

- **Self-serve onboarding** (company creation, employee TOTP signup)
  is its own branch. Schema is shaped for it (`Company.site_url`,
  `Company.app_name`, `Company.slug` are per-tenant).
- **Postgres RLS** is a hardening layer planned for later. Every
  selector already takes `company` — enabling RLS is additive.
- **OIDC-only** is a future state. `SessionRefresh` middleware was
  deliberately removed because it can't coexist with password auth;
  re-add when the app retires passwords.
- **Go backend** replaces Django views once the SPA is fully Vue.
  The `/api/v1/` contract is stable; helper signatures can churn.

Habits that keep those options open:

- **New domain models get a `company` FK** (and a `team` FK if they're
  team-scoped) from the start. Ask "does this belong to a company or a
  team?" before designing the schema.
- **New queryset helpers take `company` as their first parameter.**
- **`app_name` resolution is centralized** in
  `work_schedule/context_processors.py`. When per-request tenant
  branding lands, this is the one chokepoint to change — resolve from
  `request.company`.
- **Emails won't have a request.** When `send_email` needs a company,
  it takes one as a parameter rather than reading from a context.
- **The week picker renders 7-day bands (Mon–Sun) even though the
  schedule only uses Mon–Sat.** This is deliberate: a future
  `tenant.work_days` array can drive the width without a rewrite.

## Quick reference: where things live

| I want to...                                | Look at...                                                                                                                           |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Add a helper to the schedule logic          | `schedule/views.py`, appropriate section                                                                                             |
| Add a field to Employee                     | `schedule/models.py`, `schedule/forms.py`, `schedule/views.py::_handle_identity_post`                                                |
| Add a new Vue page                          | `frontend/src/views/`, register in the router (`router/app.ts`), see "Vue and router conventions"                                    |
| Add an API endpoint                         | `work_schedule/api/`, schemas in the app's `schemas.py`, register in `register_routers`; see "API conventions"                       |
| Work on settings / teams / memberships      | `docs/design/BRANCH_C_SETTINGS.md`                                                                                                   |
| Add a new page under schedule (Django)      | `schedule/templates/schedule/`, add route in `schedule/urls.py`                                                                      |
| Add a new Django modal                      | `schedule/templates/schedule/modals/`, follow Pattern B (see Modal patterns)                                                         |
| Add a new confirmation modal (Django)       | `schedule/templates/schedule/modals/_confirm_*.html`, follow the confirmation matrix above                                           |
| Add a new reusable partial                  | `schedule/templates/schedule/partials/`, use `{% include %}`                                                                         |
| Add a new test                              | `schedule/tests/test_*.py` or `accounts/tests/test_*.py`, use factories                                                              |
| Change the pattern form (change/add/edit)   | `_pattern_form_body.html`, `pattern_form.html`, `_week_picker.html` — see "Pattern form domain"                                      |
| Change auth gating (password change, admin) | `work_schedule/urls.py`, `accounts/views.py`, `accounts/admin.py` — see "Auth and admin gating"                                      |
| Change HTMX session behavior                | `work_schedule/middleware.py` — see "HTMX session expiry"                                                                            |
| Deploy / redeploy / rollback                | `docs/DEPLOYMENT.md`                                                                                                                 |
| Set up staging                              | `docs/STAGING.md`                                                                                                                    |
| Add a new transactional email               | `templates/emails/` (HTML + txt), `schedule/notifications.py` sender, register in `accounts/management/commands/send_test_emails.py` |
| Debug a template                            | `uv run python manage.py shell` then `render_to_string` the template manually                                                        |
| Understand past design decisions            | `docs/design/SESSIONS.md`                                                                                                            |
| Understand deferred CSP work                | `docs/design/CSP_PLAN.md`                                                                                                            |
| Find stale template paths                   | `grep -rn '"schedule/_' schedule/views.py`                                                                                           |
