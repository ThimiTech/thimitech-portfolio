# Thimi Tech — Portfolio + Organization Operating Platform

This repo is evolving from a public **portfolio website** into **Thimi Tech OS**:
a single product with three faces —

1. **Public portfolio** (marketing, project showcase) — *exists today*.
2. **Recruitment** — public job listings + apply; applicants become enrolled users — *partly exists*.
3. **Internal operations** — authenticated employee / manager / HR / admin platform:
   attendance, leave, calendar, notice board, org & staff profiles, project management,
   Jira-style workflow, finance/salary, inventory, auditing, org monitoring — *to be built*.

> The internal app lives in the **same Vue app** under authenticated `/app/*` routes
> (not a separate SPA). The public site stays at `/`.

---

## Current architecture (verified working locally)

| Layer | Stack |
|-------|-------|
| Backend | Django 6.1 + Django REST Framework, SimpleJWT auth, drf-spectacular (OpenAPI) |
| DB | PostgreSQL **17** (Django 6.1 requires PG ≥ 15) |
| Frontend | Vue 3 + Vite 8 + Tailwind CSS 4 + Pinia + vue-router |
| Auth | JWT, **email is the login field** (`USERNAME_FIELD = 'email'`) |

### Backend layout (`backend/`)
- `config/` — settings, urls, wsgi/asgi. Env-driven via `python-dotenv` (`.env`).
- `apps/users/` — custom `User` (email login), registration.
- `apps/services/`, `apps/projects/`, `apps/team/`, `apps/jobs/` — portfolio + recruitment content.
- `apps/permissions/permissions.py` — `IsAdminOrReadOnly`.
- **View style today:** function-based views with `@api_view` + `@extend_schema`. Serializers are `ModelSerializer`.
  *(New modules should move to DRF `ViewSet` + routers — see Conventions.)*

### Frontend layout (`frontend/src/`)
- `pages/` (routed) + `components/` (sections). `router/index.ts`, `stores/auth.ts` (localStorage JWT).
- API client: `src/api/api.ts` (axios, `/api/` base, token refresh interceptor). The legacy `src/api.js` was removed.
- API base is relative `/api/`; dev requests are proxied to Django by Vite (see `vite.config.ts`).

---

## Local development

### One-click start (recommended)
- **Windows:** double-click `start-dev.bat` in the repo root.
- **Linux/macOS:** `./start-dev.sh` (first time: `chmod +x start-dev.sh`). Ctrl+C stops what it started.

Both scripts: create `backend/.env` from `.env.example` if missing → create the venv (uv, Python 3.13)
and sync `requirements.txt` → `backend/dev_check.py db` (creates the DB if missing; rejects PostgreSQL < 15)
→ `migrate` → on a fresh DB, create the admin and run `seed_dev.py` → start Redis (docker) → start
Django :8000, Celery worker + beat (only if Redis answers; otherwise `CELERY_TASK_ALWAYS_EAGER=True`),
and Vite :5173 → open the browser. Servers already listening on :8000/:5173 are left alone.
Named `start-dev.*` on purpose: `start` is a cmd builtin, so `start.bat` misparses when typed.

### Manual start

Prereqs on this machine: **Python 3.13 via `uv`**, Node 20+, PostgreSQL 17 on **port 5433**.

> Gotchas already resolved: Django 6.1 needs Python ≥ 3.12 and PostgreSQL ≥ 15.
> The local PG14 (port 5432) is too old; use **PG17 on 5433**.

### Backend
```bash
cd backend
# venv (uv, Python 3.13) — already created at .venv
uv pip install --python .venv -r requirements.txt

# .env (already present locally, git-ignored):
#   SECRET_KEY=...   DEBUG=True
#   DB_NAME=thimitech  DB_USER=postgres  DB_PASSWORD=postgres
#   DB_HOST=localhost  DB_PORT=5433

.venv/Scripts/python.exe manage.py migrate
.venv/Scripts/python.exe seed_dev.py          # idempotent demo data
.venv/Scripts/python.exe manage.py runserver 127.0.0.1:8000
```
Admin: `admin@thimitech.com` / `admin12345` (dev only). Django admin at `/admin/`,
API docs at `/api/docs/`.

### Frontend
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173  (proxies /api and /media to :8000)
```

---

## Conventions for new work

- **Roles live on the User**, not scattered booleans. Add `User.role` (choices below) + keep
  Django `is_staff`/`is_superuser` for admin-site access. Gate APIs with small DRF permission
  classes in `apps/permissions/` (e.g. `IsManager`, `IsHROrAdmin`), not inline checks.
- **New apps use `ViewSet` + `DefaultRouter`** under `apps/<name>/`, with `@extend_schema`
  tags per app so `/api/docs/` stays organized. Keep serializers thin; push logic to models/services.
- **One app = one domain** (`attendance`, `leave`, `calendar`, `notices`, `org`, `pm`, `finance`,
  `inventory`, `audit`). Register under `apps.<name>` and include urls in `config/urls.py`.
- **Timestamps + soft context:** use `auto_now_add`/`auto_now`; record `created_by` where it aids auditing.
- **Frontend:** authenticated area under `src/pages/app/` with a nested route + layout; a
  route guard reads the role from the auth store and hides/redirects. Reuse `api/api.ts`.
- **Money:** `DecimalField(max_digits=12, decimal_places=2)`, never float.
- **Migrations are committed.** Run `makemigrations` per app; don't edit applied migrations.
- **Sensitive content gets a classification.** Any new model holding documents or information that not
  everyone who can reach it should see adds `classification = classification_field()` (`apps.users.models`),
  puts `ClassifiedMixin` first in its serializer bases, and filters its querysets with
  `classification__lte=request.user.clearance`. `pm.ScopedViewSet` does the filter automatically for any model
  that has the field. See "Clearance" below.

---

## Role model (access control)

Five tiers, ascending. Stored as `User.role`; each tier implies the ones below for read access
unless a module says otherwise.

| Role | Who | Can |
|------|-----|-----|
| `guest` | Public / applicant | Portfolio, job listings, apply, own application status |
| `employee` | Staff | Own attendance, leave requests, calendar, notices, own profile, assigned project tasks |
| `manager` | Team lead | Team's attendance/leave **approval**, team project boards, team reports |
| `hr_admin` | HR / Finance | Hiring pipeline, all staff profiles, leave policy, salary/finance, inventory |
| `super_admin` | Owner | Everything incl. org config, auditing, monitoring, user/role management |

Applicants who are hired are promoted `guest → employee` (keeps one user table).

### Clearance (access levels on content)

Role decides **which modules** you reach; clearance decides **which items inside them** you see. Two people
on the same project with the same role can differ: a developer (Internal) never sees the contract letter
(Restricted) that the project lead (Restricted) can open.

| Level | Value | Typical use |
|-------|-------|-------------|
| Internal | 1 | Default. Everyone who already has module/project access |
| Confidential | 2 | Estimates, client correspondence, pricing meetings |
| Restricted | 3 | Contracts, agreements, HR and finance papers |
| Secret | 4 | Owner / directors only |

- `User.clearance` (`apps.users.models.Clearance`), separate from `role`. **Only a super admin changes it**
  (`PATCH /api/org/people/{id}/ {clearance}`; directory view hides it). Super admins are always Secret
  (forced in `User.save`). Migration `users.0006` seeded starting levels: manager 2, hr_admin 3, super_admin 4,
  everyone else 1.
- Classified models (`classification`, default Internal): `pm.Document`, `pm.Note`, `pm.Whiteboard`,
  `pm.Meeting`, `pm.ProjectLink`, `drive.Folder`, `drive.File`.
- **Rule:** an item is visible only when `user.clearance >= item.classification`, *in addition to* the
  module's existing checks (project membership, drive space, role). Anything hidden returns 404, not 403.
- **Nobody classifies above their own clearance** (`ClassifiedMixin.validate_classification`).
  **Public items stay Internal**: a classified doc or link can't be `public`, and the public case-study API
  only serves Internal items.
- **Meetings:** every attendee must hold the meeting's level (400 otherwise). Invites and the calendar feed
  skip meetings above your clearance.
- **Drive folders set a minimum level** for everything inside them: `Folder.save` raises subfolders and files to
  at least the folder's level, and `File.save` raises a file to its folder's level (both read the folder from
  the DB). Lowering a folder later leaves its contents as they are. Exception: an employee can still read
  files **linked to them** (`File.employee`, e.g. their own contract) at any level.
- Share links (`/s/{token}`) only expose files at or below the **creator's current** clearance. Lowering
  someone's clearance therefore narrows the links they made too. The folder zip and the finance audit pack
  apply the same filter.
- Clearance and classification changes appear in the audit log as plain values (they're in `PUBLIC_FIELDS`).
- Frontend: `Level`/`LEVEL_LABEL` in `stores/auth.ts` (`Me.clearance`). `ui/AccessLevel.vue` (a picker that
  only offers levels up to your own) and `ui/AccessBadge.vue` (shows nothing for Internal).
- Tests: `apps/users/tests_clearance.py`.

---

## Build roadmap

### Phase 1 — **now** (employee daily-use core)
Modules: **Attendance + Leave + Holidays/Calendar** and **Notice board + Org/Staff profiles**.

Proposed apps & models (sketch — refine in each app's planning):

- `apps/org/`
  - `Organization` (name, logo, about, links[github/web/youtube], founded, ...)
  - `Department` (name, parent → self for hierarchy, manager → User)
  - `EmployeeProfile` (OneToOne User; department, title, join_date, phone, address, emergency_contact, photo, skills)
- `apps/attendance/`
  - `AttendanceRecord` (user, date, check_in, check_out, status[present/late/absent/wfh], source)
  - `WorkSchedule` (user/dept, weekly expected hours) — feeds "late/absent" derivation
- `apps/leave/`
  - `LeaveType` (name, paid, annual_quota)
  - `LeaveBalance` (user, leave_type, remaining)
  - `LeaveRequest` (user, type, start, end, reason, status[pending/approved/rejected], approver, decided_at)
- `apps/calendar_app/`
  - `Holiday` (date, name, recurring) · `CalendarEvent` (title, start, end, audience[org/dept/user], created_by)
- `apps/notices/`
  - `Notice` (title, body, audience, pinned, publish_at, expires_at, author) · `NoticeRead` (notice, user, read_at)

Phase 1 API surface (illustrative): `POST /api/attendance/check-in|check-out`,
`GET /api/attendance/me`, `POST /api/leave/requests`, `POST /api/leave/requests/{id}/decision`
(manager+), `GET /api/calendar/`, `GET /api/notices/`, `GET/PATCH /api/org/profile/me`,
`GET /api/org/structure`.

Phase 1 frontend: `/app` shell (sidebar by role) → dashboard, attendance, leave, calendar,
notices, directory, my-profile.

Public landing: `/` is "The descent" (it used to live at `/new`, which now redirects to `/`, keeping the `#section`).
The previous landing page (`pages/LandingPage.vue`, `components/original/`, `assets/original.css`) no longer has a
route; its files stay for the unit tests and for components shared with `/apply` and `/work`.

"The descent" (`pages/NewLandingPage.vue` + `components/descent/`): one scroll-driven zoom from orbit
to street level in Thimi, night to daylight, and night again in the footer. Anchors: `#home #about #services #projects
#mission #hiring #contact` (no `#team`; `#mission` is the founder's note). All scroll animation is GSAP ScrollTrigger
behind `descent/motion.ts canAnimate` (false with reduced motion or in tests, where every section renders its static
layout). One CSS number, `--day`, drives every colour; the altimeter reads altitude from `BANDS` in the page.
`DescentHero` is the whole orbit-to-Thimi scene inside a sticky stage: a canvas globe with orbiting satellites
(`descent/orbit.ts`, land from `public/countries-110m.json`) that spins at the top of the page, turns to Nepal on scroll and
hands over to the country map (`nepal-districts.geojson`) scaled about the Thimi pin. The spin has a Pause button and stops
off screen. Its timeline positions and the `.mark` spans the altimeter measures must be changed together. **Content comes from the backend** through
`descent/site.ts`: `GET /api/org/public/` (no auth: profile, socials, founder's note, live counts; HR edits the
`founder_*` fields in the org profile modal) and `GET /api/pm/public/` (the work deck and footer list). Services read
`/api/services/`, roles `/api/jobs/`; each keeps fallback copy for an empty or failed response. The contact form posts to
`/api/inquiries/`. Public pages share `components/site/` (`SiteBar`, `PublicPage`) and `assets/site.css`; the
workspace uses `assets/Tailwind.css`. **Colours, type and component rules: `DESIGN.md` (short map; full text in `.impeccable/design-full.md`); product facts: `PRODUCT.md`.** The older studio components
(`components/HeroSection.vue`, `Services.vue`, …) are only kept for the unit tests.

### Phase 2 — Project management + Jira-style workflow
`apps/pm/`: `Project`, `Board`, `Column`, `Task` (status/assignee/estimate/labels), `Comment`,
`Milestone`, repo/link hub (github, web URLs, youtube, docs). Visualizations: timeline (Gantt),
org/project progress dashboards.

### Phase 3 — Finance / Salary + Inventory
`apps/finance/`: `SalaryStructure`, `Payslip`, `Expense`, `Invoice`. `apps/inventory/`:
`Asset`, `Assignment`, `Category`. Role-gated to `hr_admin`+.

Phase 2 and Phase 3 implementation notes and acceptance contract: `PHASE_2_3.md`.
Routes: `/app/projects`, `/app/finance`, `/app/inventory`; APIs: `/api/pm/`, `/api/finance/`, `/api/inventory/`.
Payroll policy confirmed: monthly NPR with manual deductions. Payslips snapshot salary structures; issue/payment states preserve finalized amounts. Payments are recorded references, not bank transfers. Assets preserve assignment and return history.

### Phase 4 — Auditing + org monitoring
`apps/audit/`: append-only `AuditLog` (actor, action, target, diff, ts) written via DRF
signals/middleware. Admin dashboards: headcount, attendance trends, leave liability,
project health, finance summaries.

Implemented Phase 4 contract and verification: `PHASE_4.md`.
Super-admin routes: `/app/monitoring`, `/app/audit`. APIs: `/api/monitoring/overview/`,
`/api/audit/events/`, `/api/audit/options/`. Audit captures begin with installation;
existing history is not reconstructed. Sensitive diff values are redacted. PostgreSQL
triggers reject ordinary UPDATE/DELETE of audit rows. Leave exposure is reported in
days; no cash-out policy has been defined.

---

## Infra additions (decided: add now)

- **Celery + Redis** for async + scheduled work (`config/celery.py`; broker via `CELERY_BROKER_URL`,
  default `redis://localhost:6379/0`; local Redis = docker container `thimi-redis`).
  Schedules are static in `CELERY_BEAT_SCHEDULE` (settings) using Celery's default file scheduler.
  **Do not add `django-celery-beat`**: no release supports Django 6.1 (it pins `django<6.1` and
  silently downgrades Django). Current jobs: daily `mark_absentees`, 5-minute `email_due_urgent_notices`,
  leave-decision / notice emails via `apps.users.tasks.send_email`.
- **Email:** console backend in dev (already set); real SMTP via env in prod.
- Keep secrets in `.env` (git-ignored). Never commit real credentials.

---

## Operational notes (Phase 1)

- **Attendance capture** = manual check-in/out button. Client IP: `X-Forwarded-For` is trusted only when
  `REMOTE_ADDR` is a private/loopback proxy, and the right-most public hop wins (left hops are client-controlled).
  Production nginx must set `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` and reach Django over
  loopback/private network, or IPs fall back to the proxy address.
- **Notice attachments** are served only via `GET /api/notices/{id}/attachment/`. In production block direct access:
  `location /media/notices/ { internal; }`.
- **Celery**: `.delay()` only queues to Redis. Run a worker (`celery -A config worker --pool=solo -l info` on Windows)
  and beat, or set `CELERY_TASK_ALWAYS_EAGER=True` in `.env` for dev.
- **Windows**: set `PYTHONUTF8=1` for runserver and the worker; the console email backend otherwise raises
  `UnicodeEncodeError` on non-cp1252 text (names, leave reasons) and the email is dropped.
- Dashboard: `GET /api/dashboard/` (`apps/org/dashboard.py`) aggregates each module's own helpers
  (`attendance.views.today_payload`, `attendance.services.day_statuses`, `calendar_app.views.feed_items`, leave services,
  `NoticeViewSet` queryset). Change module logic there, not in the dashboard.
- **Urgent notices** are emailed exactly once, claimed via `Notice.emailed_at` (`notices.views.email_urgent`): at create
  when live, otherwise by beat task `apps.notices.tasks.email_due_urgent_notices` (every 5 min, looks back 1 day).
- **Passwords**: HR resets someone else's via `PATCH /api/org/people/{id}/ {password}` (same edit rights as other HR
  fields); everyone changes their own via `POST /api/org/people/me/password/ {current_password, new_password}`.
- **Projects** (`apps/pm`) have two faces that share one set of issues:
  - **Project profile** `/app/projects/:id?tab=` (`pages/app/ProjectPage.vue`): Overview · Notes · Docs · Meetings · Whiteboard ·
    Links & milestones · Finance · Public profile · Settings. The overview mirrors delivery (progress, sprint, modules, issue
    activity). Old `?tab=Plan|Board|Sprints|Timeline` links redirect into the workspace. Members create/edit notes, docs,
    meetings and whiteboards; only the owner or a project manager deletes.
  - **Delivery workspace** `/app/projects/:id/work/…` (`pages/app/WorkspacePage.vue` + `components/app/pm/work/`), Jira-style:
    Summary · Backlog (sprints + backlog, drag to plan/rank, epics panel) · Board (active sprint or all issues, swimlanes by
    epic/module/assignee, drag to move/rank) · List (the hierarchy tree, sheet import/export) · Modules & epics
    (`modules/:id`, `epics/:id`: a module lists its epics with their issues; an epic its stories with their tasks; create
    each level in place, drag to reorder or move between epics) · Timeline · Reports (burndown, sprint report, velocity).
    `?issue=KEY-12` opens the issue panel (`work/IssuePanel.vue`, every field saves on change) on any workspace or profile
    route; notifications and search link there. Press **C** to create. Route meta `wide` widens the shell and keeps the
    page mounted across child views (AppLayout `pageKey`).
  - State lives in `work/workspace.ts` (`createWorkspace` provides it; views `useWorkspace()`), with optimistic `patch`.
    Pure helpers: `work/meta.ts` (hierarchy, roll-ups, ranking) and `work/reports.ts`, tested in `Workspace.spec.ts`.
  **Hierarchy:** `Task.type` Module › Epic › Story › Task/Bug with `parent` (must rank strictly higher, so no cycles),
  `blocked_by` (M2M, same project) and free-text `blocker`. Modules/epics are planning containers: off the board and
  sprints, excluded from project progress.
  **Ranking:** `Task.position` is one project-wide rank. `POST /api/pm/tasks/reorder/ {project, ids}` (manager) swaps the
  listed items' rank slots among themselves, so any view (column, sprint, epic) can reorder its subset without disturbing
  others (`pm/activity.py rerank`, bulk update, not audited). New issues go to the bottom.
  **History:** `TaskActivity` rows (display text, not audited) are written on create/update (`pm/activity.py`);
  `GET /api/pm/tasks/{id}/activity/` and `GET /api/pm/activity/?project=` (latest 50). Comments notify the assignee and
  reporter (`task_comment`).
  **Project roles** (`pm.ProjectMember.role`, the through table of `Project.members`, same table as the old plain M2M):
  `head` > `lead_dev` > `developer` > `viewer`, set per project by its head in Settings → Team & roles
  (`PATCH /api/pm/projects/{id}/ {members, roles: {user_id: role}}`; audited). The project's `lead` and HR/admin are always
  head, whatever their company role, and the lead's role can't be changed. Checks live in `pm/access.py`: `can_manage`
  (head: settings, team/roles, boards & columns, publishing, Claude set-up, deleting others' notes/docs), `can_plan`
  (lead developer+: create/edit/assign/delete any issue, sprints, ranking, import, milestones & links, start Claude on
  issues), `can_contribute` (developer+: move own issues, notes/docs/meetings/whiteboards). Viewers read and comment,
  and can't be assigned. The project payload carries `my_role`, `can_manage`, `can_plan` and `people[].role`; the workspace
  uses `ws.canPlan` for board actions and `ws.canManage` only for settings. New members start as developers.
  `POST /api/pm/tasks/import/ {project, text}` (manager) reads a pasted TSV outline (Module | Epic | Story | Task |
  Description | Status | Blocker | Assignee | Deadline; blank level = inherit from above), matched by (parent, type,
  title) so re-imports update rather than duplicate (`pm/importer.py`). List → Export writes the same layout.
  Timeline → Group "Epic" (default once epics exist) draws each epic as a summary bar over its subtree's dates with
  done-fill. Pure tree logic lives in `pm/plan.ts` (re-exported by `pm.ts`) so `PlanTree.spec.ts` runs in the node env. Only one sprint per project can be active (DB constraint).
  `Task.completed_at` is set in `Task.save()` and feeds the burndown. `[[wikilinks]]` resolve on the client
  (note → doc → task key → meeting). Markdown is rendered with marked + DOMPurify (`pm.ts renderMarkdown`).
  Whiteboard saves send `version`; a stale version gets 409. Whiteboards are excluded from the audit log.
- **Project documents** are served only via `GET /api/pm/documents/{id}/file/` (text is served as text/plain, with
  `CSP: sandbox`). In production block direct access: `location /media/pm/docs/ { internal; }`.
- **Public case studies**: `/work` and `/work/:slug` call `GET /api/pm/public/[slug/]` (no auth). A project shows up only
  when `visibility=public` and it is not archived. Only `public_sections` are exposed, and only links/docs marked `public`.
  Project meetings appear in the calendar feed (`kind: meeting`) for their attendees and creator.
- **Confirmations** in `/app` use `confirmDialog()` (`components/app/ui/confirm.ts`, host mounted in `AppLayout`), never
  `window.confirm`.
- Tests: `DB_TEST_NAME=test_thimi_<x> CELERY_TASK_ALWAYS_EAGER=True .venv/Scripts/python.exe manage.py test --noinput`.
- **Password reset**: `POST /api/password-reset/` (always 200) emails `{FRONTEND_URL}/reset-password?uid=&token=`;
  `POST /api/password-reset/confirm/` sets the password and blacklists every outstanding refresh token. Both are
  throttled (`THROTTLE_PASSWORD_RESET`, default 10/hour per IP). `POST /api/register/` returns `{access, refresh}`.
- **Notifications** (`apps/notifications`, not audited): modules call `notifications.services.push(users, kind, title,
  body, link)`; it runs in the caller's transaction. `GET /api/nav-counts/` feeds every shell badge (the layout polls
  it every 60 s); add new badge counts there, not as separate requests.
- **Server lists**: `config.pagination.ServerListMixin` adds `?page=&page_size=&search=&ordering=&status=` to a
  ViewSet. Paging is opt-in (only with `?page=`), so callers that expect a bare list keep working. Frontend:
  `useServerTable()` + `<DataTable :total>` (server mode).
- **Finance hub** (`/app/finance`, tabs Overview · Bank & cash · Payroll · Staff claims · Invoices · Reports & export · Setup):
  finance access = `User.can_finance()` (HR/admin+ or role `accountant`, rank 1 = staff elsewhere; only super admin grants it);
  DRF `IsFinance`, frontend `hasRole('finance')`. Books = `Account` + `Transaction` (debit=out, credit=in, one side only;
  running balance via subquery, unaffected by filters) + `Category.kind` (income/expense/payroll/tax/transfer; transfers
  are loans/capital, never P&L) + `Statement` (reconciles when ledger balance at `end` = closing). Dates in Bikram Sambat
  and fiscal years (Shrawan–Ashadh) come from `finance/fiscal.py` (`nepali-datetime`), never stored. `FiscalYearClose`
  makes a year's lines/statements read-only (`services.assert_open`). Payroll: SSF members 11% + 20% of basic, no SST;
  others 1% SST on gross (`services.apply_statutory`; flat SST only valid in the first slab). `match-payments` links bank
  lines to payslips (paid date ±3 days, else month end −7..+45). Statement CSV/XLSX import auto-detects headers and
  skips duplicates (date + amounts + description). Exports `GET /api/finance/export/?what=&type=csv|xlsx&fy=` (not
  `format=`: DRF reserves it) and `/export/audit-pack/?fy=` (zip: workbook + README + that FY's documents).
  **Loading real data on a server:** the repo is public, so real books travel only as a private bundle zip
  (`manifest.json` + ledger JSON + spreadsheets + statement scans + document folders), never committed.
  `scp` it over, then `manage.py migrate`, `createsuperuser` (once), `manage.py load_books_bundle /path/bundle.zip`,
  delete the zip. It replays `import_books` + `import_drive` and is idempotent (re-running adds nothing). Files go to
  `MEDIA_ROOT` (env var; default `backend/media`). Never put real names, salaries, balances or account numbers in tests.
- **Shell**: the sidebar groups (Dashboard · Work · Company · Admin · Me) live in `components/app/nav.ts`. Personal
  pages (profile, pay, assets, settings) are `ME` in the same file: they share `layouts/MeLayout.vue` and appear both
  as the sidebar "Me" group and in the account menu. The top bar shows Nepal / Dubai / Bhutan clocks (`ui/WorldClocks.vue`,
  lg+ screens, off via Settings). The dashboard leads with "Needs your attention", built from `/api/nav-counts/`;
  add a count there and to `ATTENTION` in `DashboardPage.vue` rather than adding a panel.
- **Finding things**: Ctrl/Cmd+K or `/` opens search (`ui/CommandPalette.vue`): pages and actions, plus
  `GET /api/search/?q=` (`apps/org/search.py`) for people, projects, tasks (`KEY-12` works), notes, documents and
  notices. Each source reuses its module's visibility rule; add a new source the same way. A detail page sets
  `pageTitle` (`ui/crumb.ts`) once loaded: the shell shows it in the breadcrumb and browser tab and keeps the last
  five under "Recent". Page tabs live in `?tab=` (`useTabQuery` in the same file). Phones get a bottom tab bar
  (Home · Attendance · Leave · Projects · More); "More" opens the full sidebar.
- **Hiring** (`apps/jobs`, `/app/hiring`, hr_admin+): `JobViewSet` keeps the public URLs (`jobs/`, `jobs/{id}/`,
  `jobs/apply/`, `jobs/applications/`); HR reads with `?manage=1` to get closed postings and counts.
  `hiring/applications/` is the pipeline (PATCH `status`/`hr_notes` only; a stage change emails the applicant).
  CVs are read only through `hiring/applications/{id}/cv/`; in production block `location /media/applications/ { internal; }`.
  `POST …/{id}/hire/` promotes guest → employee (never demotes), fills the profile and starts onboarding.
- **Onboarding** (`apps/org/onboarding.py`): HR edits one template (`org/onboarding/steps/`); `start_onboarding(user)`
  copies the active steps once. Tasks are snapshots. The owner or HR ticks them; a manager can read their team's.
- **Inquiries** (`apps/inquiries`, `/app/inquiries`, manager+): `POST /api/inquiries/` is the public contact form
  (no auth, throttle `THROTTLE_INQUIRY`, honeypot field `website`); everything else is the inbox.
- **Drive** (`apps/drive`, `/app/drive`): spaces `company` (all staff read/write; uploader or HR deletes), `finance`
  (finance roles), `people` (HR). Anyone reads files linked to them (`File.employee`); employees may add receipts to their
  own draft claims (lands in Finance/Receipts & claims). Files served only via `/api/drive/files/{id}/content/`
  (block `location /media/drive/ { internal; }` in prod). Expiring public share links: `/s/{token}` →
  `/api/drive/shared/{token}/` (throttle `THROTTLE_DRIVE_SHARE`). Links to employee/project/transaction/claim/invoice/
  statement drive the "Money & documents" panel on profiles and the project Finance tab (`LinkedFinance.vue`).
- **Mail** (`apps/mail`, `/app/mail`, employee+): each person connects their own Zoho Mail mailbox over OAuth (Zoho Mail
  REST API, `mail/zoho.py`). Nothing from the mailbox is stored; only `MailAccount` (account id, send-as addresses,
  Fernet-encrypted tokens keyed by `MAIL_TOKEN_KEY` or SECRET_KEY, not audited). Flow: `GET /api/mail/connect/` → Zoho
  consent → `{FRONTEND_URL}/app/mail/callback` (`MailCallbackPage`) → `POST /api/mail/callback/` (signed `state` bound to
  the user; `accounts-server` only followed if it's a known Zoho DC). Env: `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`,
  `ZOHO_ACCOUNTS_URL` (default accounts.zoho.com), optional `ZOHO_REDIRECT_URI`. A rejected refresh token sets
  `needs_reconnect`; every mail endpoint then answers 409 and the page shows "Reconnect". Message HTML is DOMPurify'd and
  shown in a script-less sandboxed iframe whose CSP blocks remote images until "Show images". Tests mock `zoho._http`.
- **Salary from attendance** (`finance.services.attendance_days`): `generate`/`generate-month` take `from_attendance`;
  `GET /api/finance/payslips/attendance/?period=` previews, `POST …/{id}/recalculate-attendance/` redoes a draft. Paid days =
  working days − absent (past working day, no check-in, no approved leave) − unpaid leave − days before `join_date`; paid
  leave, weekends and holidays are paid; half-day leave counts ½ (its other half still needs a check-in); days after today
  count as worked; **late is shown, never deducted** (confirmed policy). `Payslip.days_worked` is decimal (½ days) and
  `Payslip.attendance` snapshots the figures.
- **Person month** (`/app/people/:id/attendance?month=YYYY-MM`, `PersonMonthPage.vue`; linked from register names, payroll
  names and profiles): manager (own team), HR and finance (accountant too). Left: day-by-day sheet from
  `GET /api/attendance/person/?user=&month=`; HR sets Present/Late/Absent in one click (`attendance/records/` POST/PATCH),
  the pencil edits times, reset = `DELETE attendance/records/{id}/` (day goes back to the automatic rules). Right (finance):
  `GET /api/finance/payslips/month/?employee=&period=` = salary, live attendance preview (`services.preview_slip`) and the
  payslip; it flags a slip whose days no longer match attendance. **Salary payments** (`finance.SalaryPayment`,
  `/api/finance/salary-payments/`): several per slip (advance, rest), amount ≤ what is owed, method bank/cash/wallet/cheque,
  optional bank line. Paying a draft issues it; reaching net marks it paid; deleting one takes a paid slip back to issued.
  One-step mark-paid and match-payments log the remainder (`settle_balance`), so a paid slip's payments always sum to net
  (migration `finance.0006` logged one payment per slip already paid). Slips with payments can't be reopened or voided.
- **VAT bills** (`finance.Bill`, tab `/app/finance?tab=bills`): purchase and sales bills with a photo/PDF, 13% VAT default.
  Staff submit purchase bills made out to the company at `/api/finance/my-bills/` (My pay → VAT bills); finance accepts or
  rejects (reason required, never their own) at `/api/finance/bills/`. `bills/register/?fy=` = VAT by Nepali month; accepted
  bills feed the `purchase_register`/`sales_register` exports and the audit pack (`bills/…`). Pictures only via
  `…/{id}/file/`: in production block `location /media/finance/bills/ { internal; }`.
  **Claude reads the picture**: a new bill starts with the photo/PDF only; `POST …/bills/read/` and `…/my-bills/read/`
  (`apps/ai/bills.py`, throttle `THROTTLE_BILL_READ`) run one tool-less `claude -p` call (subscription login,
  `--json-schema`, `AI_BILL_MODEL` default claude-opus-5-5, `AI_BILL_EFFORT` default low, ~5 s, 25 s cap) and return the form
  fields (BS dates converted to AD; finance mode spots sales bills). Nothing is saved; `BillForm.vue` shows a short summary
  to check, and opens the full fields on "Edit details", when something is missing, or when reading fails.
- **Inventory extras**: `Asset.photo` (served from `/media/inventory/assets/` like profile photos; `remove_photo` clears it).
  `ResourceRequest` (monitor, desk, water…): staff `inventory/my-requests/` (create, cancel); HR `inventory/requests/`
  (`?open=1`, approve / reject with reason / fulfil, optionally handing over an available asset = a normal assignment).
- **Dashboard extras**: `pm.ProjectPin` (`POST|DELETE /api/pm/projects/{id}/pin/`, `Project.pinned`, not audited) feeds
  `pinned_projects`; personal to-dos are `apps/todos` (`/api/todos/`, owner-only, `reorder`, `clear-done`, not audited).
- **Visibility tab** on project docs, notes and drive files: `GET …/{id}/visibility/` (`apps.users.visibility`) gives the
  ladder with counts per level, who can open it, and how many can't (never anyone's exact clearance). `summary` on
  `pm.Document`, `pm.Note`, `drive.File` is shown **instead of the content** to people below the level:
  `GET /api/pm/locked/?project=` and `locked` in drive browse. No summary = hidden as before (404).
- **Assignment email**: `notify_assignee` (and the sheet importer, one digest per person) also emails via
  `notifications.services.email_people`, which writes to the person's connected Zoho mailbox address, else their
  account email, on commit. Self-assignments send nothing.
- **Preferences** (`User.preferences` JSON, `PATCH /api/me/ {preferences}` merges keys, not audited): `template` (theme
  template id), `clocks` (bool), `dashboard` `{order, hidden, size: {id: 1|2|3}}`. Frontend `ui/preferences.ts savePreferences`.
  Themes: `ui/theme.ts TEMPLATES` + `html[data-app-theme]` palettes in `Tailwind.css` (set by AppLayout, workspace only, like
  `app-dark`; `midnight`/`contrast` force a mode). Settings page `/app/settings`.
- **Countdown** (`attendance.services.countdown`, dashboard panel `CountdownPanel.vue`, also on the person month page for interns):
  people whose `employment_type` is `intern` see attended days left (3 months from `join_date` without weekends, less days present
  or late, so an absence moves the end back); everyone else sees days to the 1st of next month, about when salary arrives.
- **Seasonal themes** (`components/winter/season.ts`: `SEASONS`, `season`, `setSeason`, `effects`): New Year (default), Christmas or
  none, per browser (`localStorage thimi.season`), switched from the header button (`winter/SeasonMenu.vue`) or Settings. A season
  sets a class on `<html>` and recolours site + workspace (`assets/newyear.css`, `assets/christmas.css`). Its hero sits **above**
  the descent, takes `#home` and the page's `h1` (the descent's first mark becomes `#orbit`), and nothing below depends on it.
  New Year: `components/newyear/` (canvas fireworks that spell the year, countdown on Nepal's clock in `when.ts`, no yearly edits).
  To change the default, edit `initial()`.
- **Dashboard** is a widget grid (`WIDGETS` in `DashboardPage.vue`): Customise (or `/app?customise=1`) drags, moves (arrow
  buttons), resizes (S/M/L = 1–3 columns) and hides panels; saved per person. Add a panel there, with a default size.
- **Admin hub** `/app/manage` (hr_admin+, `ManagePage.vue`) links every management task with live counts; keep it in step
  when adding an admin screen. Deep links: `/app/calendar?view=holidays`, `/app/people?new=1`, `/app/notices?new=1`,
  `/app/leave?tab=balances`. Website content `/app/website`: services (`/api/services/` + `services/{id}/`, HR writes,
  `display_order`).
- **Leave adjustments** (`leave.LeaveAdjustment`, `/api/leave/adjustments/`, hr_admin+, never your own unless super admin):
  signed days per person/type/year, added to the quota in balances and in the request limit (a quota-0 type becomes
  limited once adjusted).
- **Payslip reopen**: `POST /api/finance/payslips/{id}/reopen/` takes an issued (unpaid) slip back to draft so any amount
  can be edited, then it is issued again. Paid slips stay locked (void + regenerate).
- **Claude AI** (`apps/ai`, `/app/ai`, `/api/ai/`): runs the `claude` CLI on the **server's Claude subscription
  login, never an API key** (`ANTHROPIC_*` is stripped from its env; the status page checks `authMethod`). Sign the
  server in once as the services' user (`claude auth login`, or `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`).
  Env: `AI_CLAUDE_BIN`, `AI_RUNTIME_DIR` (default `~/.thimitech-ai`, keep it outside the repo), `AI_PROJECT_ROOTS`
  (where project checkouts may live), `AI_EXTRA_PATH`, `AI_AGENT_EMAIL`. `runner.launch` detaches
  `manage.py ai_run chat|agent <id>` (no Celery); the UI polls. Tools reach Claude over MCP: `manage.py ai_mcp <signed token>`
  (`ai/mcp.py`, hand-rolled JSON-RPC on stdio).
  - **Chat** (floating bubble in `AppLayout`, `ai/ChatWidget.vue`): Haiku (`AISettings.chat_model`), no built-in tools, only
    `search_workspace` + `api_get`, which call the platform API **in-process as that person** (`APIClient.force_authenticate`),
    so roles, project membership and clearance apply unchanged; access is re-checked on every tool call. Who gets it:
    `AIAccess.chat` (super admin sets it in `/app/ai?tab=access`; super admins always have it). `Me.ai` carries the flags.
  - **Agent**: the bot account (role `agent`: rank 1, never signs in, left out of every staff list; `org.views.STAFF_ROLES`
    excludes it; HR cannot give or take the role). `ProjectAgent` per project: leads edit enabled/model/instructions/
    finish column/auto-start; only a super admin sets `repo_path`, `permission_mode` (`acceptEdits` or `auto`;
    `bypassPermissions` is refused as root) and extra tool rules. Enabling adds Claude to the project members. Assigning an
    issue to Claude (pm hooks `ai.hooks.on_task_saved`) or *Assign to Claude* in the issue panel starts an `AgentRun`: it moves
    the issue to In progress, works in the checkout on branch `claude/<key>` with commits as Claude (git push/remote/
    destructive git are denied unless an extra rule allows push), reports via board tools (`ai/board.py`: comment, ask,
    move, update, subtask, complete). `ask_question` parks the run as `waiting`; a comment on the ticket (`ai.hooks.on_comment`)
    or a message in `/app/ai/sessions/:id` resumes it (`--resume <session_id>`). Messages sent while it runs are fed in live
    (stream-json stdin). `AISettings.max_parallel_runs` caps concurrency; the rest queue. Who sees/starts sessions:
    super admin, the project's managers, or `AIAccess.agent` on projects they can open.
  - **Parallel sessions & shared context** (`ai/workspace.py`): on a git repo each session works in its own worktree
    `AI_WORKTREE_DIR/<repo>/<key>-<id>` on branch `claude/<key>-<id>` (`AgentRun.cwd`; resumes reuse it, the live checkout
    never moves). Start/finish/waiting/failed go to `<repo>/.git/agents/journal.jsonl` with a claim in `claims/`, the same
    files the server-projects skill's `proj` CLI uses (`~/.claude/skills/server-projects`, `proj status <slug>`). Agent MCP
    tools `project_context` (other sessions, recent results, journal) and `log_note`. `AI_PLUGIN_DIRS` loads that skill
    into sessions (`--plugin-dir`); `allowed_tools` lines starting with `!` are deny rules. Production env sets
    `AI_EXTRA_PATH` (nvm Node), `AI_PLUGIN_DIRS`, `AI_WORKTREE_DIR=/root/worktrees`, `AI_PROJECT_ROOTS=/root/webapps`.
    Onboarding a project (board + agent config + sprint + issues): the skill's `references/portfolio-onboarding.md`.
  - **Production from the workspace** (`ai/deploys.py`, `DeployRun`, super admin only): `/app/ai/server/:id` shows `proj status`,
    branches ahead of the live branch (Ship), Deploy and Restart, with logs polled from `GET /api/ai/deploys/{id}/`;
    **Ship to production** also sits in the issue panel (`AIBox`) and the session page (`ship` in their payloads).
    `POST /api/ai/projects/{id}/ship|deploy|restart/` launch `manage.py ai_deploy <id>` detached, which runs
    `proj ship . <branch>` / `proj deploy .` / `proj restart .` in the checkout (`AI_PROJ_BIN`, default `proj` on PATH) and
    keeps its lock, backup, health check and journal. One active operation per project (DB constraint). A successful ship
    moves the ticket to Done with a comment. The checkout must be registered with the skill (`proj info` resolves it).
  - Tests use `ai/testing/fake_claude.py`. `AI_LIVE_TEST=1 … manage.py test apps.ai.tests_live` runs real Haiku sessions
    (TransactionTestCase, so the MCP process sees the test DB).
- **Server health** (`apps/server`, `/app/server`, `/api/server/`): only people on the **server access list**
  (`ServerAccess`; `Me.server.access`, frontend `hasRole('server')`) see it; super admins add/remove people (themselves
  included; migration `server.0002` seeded the super admins of the day). Tabs: Overview (CPU, memory, disk, PSI "waiting on
  memory", trends, heaviest processes) · Services (systemd units from `/etc/systemd/system` + `SERVER_EXTRA_UNITS`, minus
  `SERVER_HIDDEN_UNITS`; start/stop/restart/reload via `systemctl --no-block`, journal log) · Sites (every `server_name` in
  nginx sites-enabled, HEAD every 5 min, cert days, uptime) · Traffic · Errors · Claude · Storage (`du` per project dir at nice 19 / idle IO,
  4x a day or on request) · Access. Stopping this site's own unit, nginx, postgres or redis is refused (restart allowed).
  Operations are `ServerAction` rows (audited); a systemd refusal still answers 200 with `succeeded=false`, because the
  audit middleware rolls back every write on a 4xx/5xx. Readers live in `server/probe.py` (plain `/proc` + cgroup v2, no
  psutil); `GET live/` takes one 0.4 s CPU window per call and the page polls only while visible. Beat `server-sample`
  (5 min) stores a `HealthSample` (kept `SERVER_HISTORY_DAYS`, default 7) and notifies the list on transitions (site down
  after 2 failed checks, back up, unit failed, disk ≥ 90%, memory stalls ≥ 20%, cert < 10 days). Badge: `server_alerts`.
  **Traffic** (`server/traffic.py`, `GET /api/server/traffic/?hours=&host=`): beat `server-traffic` (every minute, and on
  demand when the page asks and the last read is > 20 s old) reads new nginx log lines (files from each server block's
  `access_log`/`error_log`, else the http-level ones; `LogCursor` = inode + offset under a row lock, finishes `*.1` after
  rotation) into `TrafficBucket` (host × hour, per-minute counts in `minutes`, capped counters in `top`; kept
  `SERVER_TRAFFIC_DAYS`, default 30). Domain = `host=` on the line, else the only site writing that file, else '' (shared
  log). Query strings are never stored; ids/tokens in paths collapse to `{id}`/`{token}`. The `thimi` log format (combined
  + `host= rt= urt= cip=`, in the module docstring and on the page) adds domain, timing and the visitor's IP behind
  Cloudflare; nginx itself is not changed by the app. 20+ 5xx in 5 min (≥ 10%) on a domain notifies the access list (once
  an hour). **Errors** (`server/errors.py`, `GET /api/server/errors/?hours=&unit=`): read live from the listed units'
  journals (newest 30k lines), grouped by unit + normalised message with the preceding lines as context; secrets masked;
  plus nginx error-log groups from the buckets.
- **Claude isolation** (`ai/isolation.py`): sessions, chats and deploys are launched with `systemd-run --scope`, so they no
  longer live inside `thimitech-portfolio.service` (before, a site restart killed every session and a deploy that
  restarted the site killed itself). Sessions/chats go to `AI_SLICE` (`thimiai.slice`: total `MemoryMax`, CPU/IO weight
  20 vs the sites' 100), each scope has its own `MemoryMax` + `TasksMax`; deploys go to `AI_OPS_SLICE` uncapped.
  **Never use `MemoryHigh`** there: with no swap a process over it is throttled for minutes (a "hang") instead of being
  stopped. Limits live on `AISettings` (`memory_max_mb`, `run_memory_max_mb`, `cpu_weight`, `min_free_mb`,
  `max_parallel_chats`), edited in Server health → Claude, re-applied (`systemctl set-property --runtime`) at every launch.
  Admission: queued sessions wait while `MemAvailable < min_free_mb` (beat `ai-tick` every minute reaps and starts them);
  chat turns answer 503 when too many are running or memory is short. A session killed at its cap reports it in plain
  words (`runner.memory_cap_message`). `AI_ISOLATION=auto|on|off` (auto = root + systemd; tests and dev machines: off).
- Tables that scroll sideways need `relative` on the `overflow-x-auto` wrapper, or `sr-only` headers escape it and widen the page.
- Frontend tests need Node 22 (`C:\Users\Admin\AppData\Local\nvm\v22.14.0`); Node 20 crashes vitest. On Node 25 run them with
  `NODE_OPTIONS=--no-experimental-webstorage` (its built-in `localStorage` breaks jsdom). npm 10 hits an
  arborist bug on this lockfile; use `npx -y npm@11 …` for installs/audit fixes.

## Repo housekeeping
- Two root `*.zip` snapshots and `backend/thimitech_backup.sql` are **legacy** (older
  single-`services`-app schema). Not restored into the current schema; kept for reference only.
  Content was re-seeded via `seed_dev.py`. Consider moving them out of the repo.

## Open questions (resolve as phases start)
- Payroll uses monthly NPR with manual deductions; automatic tax calculations are outside the current scope.
- Do managers map to `Department.manager`, or a separate team-membership table?
