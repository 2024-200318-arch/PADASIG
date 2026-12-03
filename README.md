# PADASIG - Django foundation and first live dashboard

This is the Django application, separate from `padasig-prototype`. It has PostgreSQL models, Django admin, fake data, working senior authentication screens, a live dashboard, Profile/Settings, Announcements, and Documents pages. Login, a short loading screen after successful authentication, forced password change, privacy acceptance, logout, rate limiting, and idle expiry are implemented. PDF extraction, SMS, chat, and staff announcement authoring workflows are not connected yet.

See [STEP_2_GUIDE.md](STEP_2_GUIDE.md) for the screen walkthrough, editing guide, security checks, and remaining work.

PADASIG displays staff-verified inclusion records. It does not calculate eligibility.

## What has already been done on this Mac

- Created `.venv` using Python 3.13.
- Installed Django 5.2 LTS, psycopg, and python-decouple.
- Created PostgreSQL database `padasig_dev` and applied migrations.
- Generated a private local `.env` with a random development secret.
- Loaded the fake demo records. No personal staff administrator password was chosen for you.

## Run it

Open Terminal and enter:

```bash
cd "/Users/macbookpro/Documents/Codex/2026-10-11/referenced-chatgpt-conversation-this-is-an/outputs/padasig-backend"
source .venv/bin/activate
python manage.py createsuperuser
```

Choose your own staff username and password. Email is optional. Password characters do not appear as you type. This staff account does not need a Senior ID.

Then start the server:

```bash
python manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000/login/ for senior login or http://127.0.0.1:8000/admin/ for staff administration. If that port is in use, use `127.0.0.1:8001` instead. Keep Terminal open while using the server. Stop with Control+C. Create a superuser only if you do not already have one. The homepage redirects to senior login.

## File map

```text
padasig-backend/
  manage.py                Runs Django commands
  requirements.txt         Allowed dependency versions
  requirements-lock.txt    Exact versions verified on this Mac
  setup_local.py           Generates .env once; never overwrites it
  .env.example             Configuration template without a real secret
  .env                     Local settings; private and ignored by Git
  config/
    settings.py            PostgreSQL, authentication, language, time zone
    urls.py                Staff admin and senior account routes
    wsgi.py                Django application entry point
  accounts/
    models.py              Credentials, senior profiles, proxies, requests, audit log
    validators.py          Senior ID normalization and validation
    backends.py            Staff username and senior-ID password checking
    views.py               Login, setup, dashboard, profile, announcements, documents
    middleware.py          First-time gates and senior idle expiry
    security.py            Database-backed failed-login counters
    urls.py                Senior screen addresses
    templates/accounts/    Shared layout and screen HTML
    static/accounts/       Shared and screen-specific CSS/JS plus supplied images
    forms.py               Admin form for creating a senior and hashed password
    admin.py               Basic account administration
    migrations/            Database schema history; created before first migrate
    tests.py               Account, authentication, and admin checks
    test_dashboard.py      Dashboard privacy and display-state checks
    test_announcements.py  Announcement, document, read-state, and file-access checks
    templates/accounts/loading.html  Success-only loading screen
  benefits/
    models.py              Benefit program catalog
    admin.py               Basic benefit administration
    migrations/            Benefit schema history
  announcements/
    models.py              Posts, verified inclusion records, read receipts
    admin.py               Basic post/inclusion administration
    migrations/            Announcement schema history
    management/commands/
      seed_demo.py         Repeatable fake data and demonstration modes
    fixtures/              Fictional post artwork and privacy-safe sample PDF
    tests.py               State, record validation, and seeding checks
```

## Account design decision

The approved staff/senior separation changes the original proposed `Senior(AbstractBaseUser)` design:

- `accounts.User(AbstractUser)` holds hashed passwords, usernames, activity flags, permissions, creation date, and last login. This is `AUTH_USER_MODEL`, created in the first migration.
- `Senior` is a one-to-one profile holding the five-digit ID and the senior-specific fields. Staff accounts have no senior profile.
- Senior IDs are text, unique, and indexed. Database validation requires five ASCII digits. The configurable regex adds validation; changing the ID length later requires a schema migration too.
- Senior public authentication uses `authenticate(senior_id=..., password=...)`. Their internal username is not accepted by the staff username backend.
- Only staff usernames can authenticate through the username backend. Normal seniors cannot access Django admin.
- First-login password and consent flags are enforced server-side in senior routes. Staff password resets require another senior password change.
- The static prototype's `largest` setting maps to the database's `xlarge` value. Setup screens respect the stored preference; the profile editor comes later.

## Admin tasks

Use **Seniors -> Add** to create a senior profile and its login account together. Enter a five-digit ID, fake name, and initial password. Passwords are hashed, `must_change_password` is true, and consent acceptance is empty.

For an optional default initial password during local development, set `INITIAL_SENIOR_PASSWORD` in `.env`. It is blank by default so staff must enter a password. Do not use the demo shared password for real accounts.

**Users** provides Django's standard staff permissions and password administration. Prefer creating senior accounts through **Seniors**, not **Users**.

Inclusion is imported from a private UTF-8 CSV uploaded with a main benefit post. The CSV must contain a `senior_id` column, and every value must match an existing five-digit PADASIG Senior ID. Uploading a replacement CSV synchronizes the inclusion rows exactly; staff cannot add or edit individual inclusion rows in admin. The upload account and update date are retained for audit context. The private CSV is never exposed through a senior-facing route.

Staff may separately upload a redacted PDF for senior viewing. This PDF is optional, is protected by an authenticated route, and is shown only when **Show list to seniors** is enabled. It must not contain private Senior IDs or other sensitive data.

Contact-change requests, correction requests, read receipts, and audit logs are visible but read-only in admin. Their workflow will come later. Pending contact requests do not modify the existing mobile/proxy details.

## Display-state rules

`Announcement.objects.active_main()` selects published main posts whose publication date has arrived and whose payout date is today or later, using Asia/Manila local time. A null payout date means unscheduled, so it is not active under this rule.

`Announcement.objects.not_in_list(senior)` returns active posts without an inclusion row for that senior. Row existence is the complete rule: a row means **Kasama / Included** and no row means **Hindi kasama / Not included**. There are no pending or claimed inclusion statuses.

`Announcement.objects.no_active_benefit()` is true when no such main post exists. Reminders never count as active benefits and never carry inclusion records. `Benefit.is_active` is a catalog flag; it is not an eligibility rule or an extra date filter.

The dashboard at `/portal/` reads the database on every request. It selects the newest published main benefit post with a private list, limited by `DASHBOARD_LATEST_COUNT` (default `1`). The announcement poster and its matching benefit summary render as one paired row. Included seniors see payout details and up to three senior requirements; not-included seniors see only the title, status tag, and concise Help Desk guidance. General advisories and older posts remain on the Announcements page.

`/portal/announcements/` lists all published posts newest first and provides client-side search. Cards and the dashboard reuse one template; their shared dialog supports a compact view, expanded details, direct `?post=ID` links, protected artwork, protected optional redacted PDFs, and database-backed read receipts. `/portal/documents/` derives its checklist blocks from the same post fields. Senior requirements appear first; proxy requirements expand inside the same card. Its checkboxes are personal browser reminders and are not saved as official records.

The included label's **Updated by OSCA on [date]** uses `InclusionRecord.updated_at`. A missing row has no inclusion date to invent. `Announcement.updated_at` is for changes to the post itself. `InclusionRecord.updated_by` records the staff account that imported the private list. The dashboard language and text-size controls work; text size is saved to the senior profile.

Amounts, valid payout time pairs, valid Senior IDs, unique inclusion/read rows, and one pending contact request per field have database constraints. Main-post-only and staff-only relations are checked by model saves and database triggers. Do not write directly to the database in future workflows; use validated model saves and explicit staff confirmation so audit events are recorded as well.

## Fake data and checks

All sample people, IDs, contacts, and venues are fictional. The seed command manages one demo senior (`10001`, Lourdes M. Santos) and one proxy with a different name. It preserves any other existing senior accounts. Fake phone numbers deliberately contain X characters and cannot receive messages.

Run again safely:

```bash
python manage.py seed_demo
python manage.py check
python manage.py test accounts announcements --noinput
```

Repeated seeding does not duplicate rows or reset existing passwords. It refreshes only the seed-owned posts and relationships, then derives inclusion from the private demo CSV. It refuses to overwrite a conflicting non-demo `10001` account and refuses to run when `DEBUG=False`. `demo_seed_staff` is a non-login authoring account with an unusable password, not your administrator login.

Demo senior passwords initially use `DEMO_PASSWORD` from `.env`, default `ChangeMe123!`. These are local fake accounts only. After changing a demo password through setup, use the new password: seeding never resets it.

| Senior ID | Demonstration |
| --- | --- |
| 10001 | Included in the newest list-backed Social Pension post; two older posts viewed |
| 10002 | Included |
| 10003 | Pending |
| 10004 | Claimed |
| 10005 | No inclusion record; contact OSCA display state |
| 10006 | Included in Birthday Incentive |
| 10007 | Claimed Birthday Incentive |
| 10008 | Multiple included benefits |

There are 5 benefits, 6 November 2026 announcements, 8 seniors, 3 proxies, and 9 inclusion records. The two oldest posts are marked viewed for senior 10001; a missing receipt means unread. The sample PDF contains fictional names and clusters only—no Senior ID, address, birthdate, or contact details.

The reference seed uses November-December 2026 dates from the announcement brief. To demonstrate no active benefit, change only the seeded main-post payout dates:

```bash
python manage.py seed_demo --demo-no-active
```

Restore the original dates with `python manage.py seed_demo`. After the reference dates expire, use `python manage.py seed_demo --relative-dates` to shift publication and payout dates together relative to today. Neither option touches non-demo posts.

## New-machine setup

Install supported Python and PostgreSQL first, then from this folder run:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python setup_local.py
createdb -h 127.0.0.1 -U YOUR_LOCAL_POSTGRES_ROLE padasig_dev
```

Edit `.env` with your local PostgreSQL username, host, and password. The included Mac defaults use the Homebrew local role `macbookpro`, localhost, port 5432, and no database password. These are development settings only. Then run `python manage.py migrate`, `python manage.py seed_demo`, and `python manage.py createsuperuser`.

For future model edits, run `python manage.py makemigrations` and then `python manage.py migrate`. Do not delete or edit applied migrations to change the schema.

## Foundation Checklist

- PostgreSQL responds and migrations are applied.
- `/admin/` accepts your staff account.
- Senior creation stores a hashed password and first-login flags.
- Demo records and all listed display states can be inspected in admin/data.
- Tests and Django checks pass.
- The static prototype still opens independently.

Step 2 now includes Django login and first-time setup, the dashboard, Profile/Settings, senior announcements, and the requirements page. Staff publishing/upload workflows, contact approval, and production deployment remain future work. No real senior data should be entered yet. The privacy notice is a development draft, not a claim of legal compliance.

After a successful returning-senior login, `/login/loading/` displays a one-time 1.5-second logo animation, then opens `/portal/`. A first-time senior still completes password setup and privacy acceptance before seeing it. Wrong passwords never show it. Adjust `FILL_MS`, `HOLD_MS`, and `FADE_MS` at the top of `accounts/static/accounts/portal.js`; the script passes these durations to the CSS animation. Reduced-motion mode uses a shorter fade instead of a moving wave. The static prototype `index.html` is unchanged because it has no authenticated login.

## OSCA Portal foundation (November 2026)

- Staff sign in at `/osca/login/` with their existing Django username and password; the read-only dashboard is `/osca/`.
- Access now requires an active staff account in **Administrator**, or an active staff superuser. The Announcements workspace is the OSCA landing page, and its data and actions additionally respect existing model permissions. Group membership is checked on every request.
- Phase 3 consolidates legacy staff memberships before restricting Django Admin to authorized Administrators. Apply the Phase 3 migrations before starting the updated server.
- The dashboard shows real announcement records, search, sorting, pagination, post/senior totals, and available selected-announcement read/inclusion summaries. Read and inclusion percentages use registered seniors as the denominator. SMS delivery is **Unavailable** because successful delivery and intended-recipient counts are not yet recorded. Restricted metrics are not exposed.
- Announcement creation/editing opens the custom six-step wizard. Future account/record modules are visibly marked with their planned phase; existing publishing and eligibility rules are reused.
- `osca/access.py` centralizes portal membership checks; `osca/forms.py` reuses the staff authentication backend and shared database login throttling in `accounts/security.py`. Password changes use Django's built-in validation and session update. Logout requires POST and CSRF protection.
- `announcements/reporting.py` supplies shared read-only analytics for both administrative interfaces. `osca/templates/osca/components/` contains reusable icons, account settings, and insights. Styling is isolated in `osca/static/osca/portal.css` (Sky Blue `#0EA5E9`, accessible actions `#0369A1`, navy `#123B82`). No new dependencies or schema changes are needed.
- Senior and staff routes are separate but use the same Django session. Signing out ends that browser's shared session; use separate browser profiles when testing senior and staff accounts simultaneously.

Validation: run `python manage.py check` and `python manage.py test`. Phase 1 adds tests for approved roles, denied roles, inactive accounts, CSRF, throttling, safe redirects, permission removal, read-only behavior, password changes, existing Admin access, real summaries, and empty states. Development verification completed 91 tests using temporary SQLite settings: 90 passed and one PostgreSQL-specific trigger test was skipped. PostgreSQL migration-history verification was unavailable from the sandbox; `makemigrations --check --dry-run` found no model changes. Desktop and 390px mobile screenshots are in `previews/osca/`.

### Phase 2 — Announcement management

- `/osca/announcements/` lists actual records; `/osca/announcements/new/` opens the six-step wizard. Drafts resume at `/osca/announcements/<id>/edit/`; published/archived records open their review and history page.
- The Phase 2 two-role access decision has been superseded by the single Administrator role in Phase 3; announcement model permissions and shared services remain in use.
- Title-only drafts can be saved with a default publication date. Next from step 1 and final validation require announcement content. Publishing independently revalidates the entire saved announcement and beneficiary CSV.
- Dirty forms save every 30 seconds and between steps. The save indicator reflects server acknowledgement. Internal navigation and Cancel offer Save Draft and Exit / Discard Changes / Continue Editing; refresh/close use the browser warning. Discard affects changes since the last successful save, not previous autosaves.
- Posters and per-requirement reference images accept PNG/JPG/WebP up to 5 MB, beneficiary CSV up to 2 MB, and redacted PDF up to 10 MB. Upload controls support browse/drop, previews, replacement/removal, progress and errors. All files are stored privately; authenticated model permissions protect download routes. Reference images continue using existing senior Documents data.
- Draft saves use explicit field allowlists, atomic writes, version conflicts, signed retry-protected creation, file cleanup on rollback, and audit events. They never alter inclusion records, publish, or dispatch SMS. New revisions share existing files until replaced; historical files are retained.
- Step 5 prepares an optional SMS batch in **Simulation Mode** from validated beneficiary records. It snapshots Senior IDs, names and approved contact numbers, identifies missing, invalid and duplicate numbers, estimates GSM-7/Unicode segments, and supports search and pagination. It never contacts a provider and never creates successful-delivery records or changes SMS analytics.
- Final review in Step 6 includes content, schedule, requirements, attachments, validated beneficiary count and the SMS simulation summary. Publishing requires a signed review bound to the actor and exact saved version, plus explicit confirmation. Existing shared publishing/revision/archive services preserve the current published version until replacement and prevent duplicate publishing.
- No new dependency was added. Migration `announcements.0010_sms_simulation_batch` stores private simulation batches separately from real dispatch records. Full verification using isolated SQLite: 142 passed / 1 PostgreSQL-specific test skipped (143 total). Django system checks, JavaScript syntax, diff checks and migration-state generation pass. The sandbox could not connect to the local PostgreSQL service to verify applied migration history.

Phase 3 implementation and live verification follow below.


## Phase 3 — Senior records and Administrator accounts (November 2026)

The custom portal uses one **Administrator** role (active staff membership or staff superuser). Legacy OSCA Editor, OSCA Publisher and System Administrator memberships are consolidated without changing record ownership. Additional individual administrators can be created later; no shared password is required. Django Admin also requires Administrator authorization and completed staff password setup. Its group and audit screens are read-only; permanent account deletion is disabled in the supported interfaces.

Routes:
- `/osca/seniors/`: totals, status filters, search, pagination and account details.
- `/osca/seniors/new/`: five-step registration with field validation, preserved entries, confirmation and unsaved-change protection. Credentials are generated only on successful creation and displayed once in the response.
- `/osca/seniors/<id>/`: overview, inclusion records, reads and complete activity history. Editing preserves the immutable Senior ID and uses explicit field allowlists.
- `/osca/administrators/`: individual Administrator accounts, confirmation before authorization/status/reset actions, last-active-administrator protection.
- `/osca/activity/`: read-only activity grouped by senior, filterable by ID/name, exact senior, action and date range. Counts reflect matching activities; opening a senior shows their complete history.
- `/osca/audit/`: legacy bookmark redirected to Activity Logs; administrative audit records remain available to backend maintenance and Django Admin.
- `/osca/records/inclusions/` and `/osca/records/reads/`: read-only announcement summaries with title search, unique counts, revision-specific detail pages, senior search and server-side pagination.

Account states derive from existing fields: disabled users are Inactive; enabled seniors with incomplete onboarding are Pending setup; enabled seniors with completed onboarding are Active. Password reset does not erase completed onboarding. Deactivation removes existing database sessions, retains records and blocks authentication; reactivation does not revive those sessions. Generated passwords are stored only as Django password hashes, never in sessions/audit metadata. New or reset staff accounts must change their password before entering either administrative interface.

### Apply the update locally

From the backend project directory, with PostgreSQL running:

```sh
.venv/bin/python manage.py migrate
.venv/bin/python manage.py setup_osca_roles
.venv/bin/python manage.py runserver 127.0.0.1:8002
```

Migrations `accounts.0006` and `accounts.0007` add the staff password-change flag and administrative audit table, then consolidate legacy staff memberships. They do not delete accounts, announcements or historical records. Post-migration setup refreshes the single Administrator permission group. The existing first-time senior setup remains unchanged.

Verification: 133 tests ran using isolated SQLite: 132 passed and the PostgreSQL trigger test was skipped. Django system checks and JavaScript syntax checks pass; `makemigrations --check --dry-run` reports no unrecorded model changes. The migration's membership conversion is tested for idempotency and preserved authorship. The developer confirmed the earlier Phase 3 migrations were applied to the local PostgreSQL database; apply `announcements.0008_announcement_removal` and `announcements.0009_grant_remove_announcement` before using announcement removal. Authenticated live-browser checks verified the Senior Accounts workflow plus announcement-grouped inclusion/read summaries, revision-specific detail tables, search and restored list state. The record tables use contained horizontal scrolling at a 390px viewport, no browser console errors were reported, and the earlier fictional registration was discarded before submission. PostgreSQL row-lock concurrency remains unverified from the sandbox because direct database access is blocked. No existing account records were changed during live verification.

Announcement removal is permission-gated and version-checked. Published and archived posts are soft-removed from senior-facing queries and current OSCA counts while inclusion records, unique reads, revisions and announcement audit logs remain attached. An unpublished draft can be permanently deleted only when it has no inclusion, read, revision, notification or audit dependencies. The table Actions menu and announcement detail page share one title-specific confirmation dialog.

## PADASIG Assistant

The authenticated senior portal includes a database-first chatbot at `POST /portal/chatbot/`. It reuses the existing published announcement manager, benefit relationship, inclusion records, payout fields, requirement text and protected media routes. It does not maintain a separate knowledge base or chat-history table.

The request path is deliberately split:

1. Predefined actions and recognized English, Filipino and Taglish phrases are classified locally.
2. Unrecognized text is checked for identifiers, contact details, address/name phrases and prompt-injection patterns.
3. Only safe, short text may be sent to Gemini for intent classification.
4. Gemini output is validated against a fixed intent allowlist. It never supplies facts or links.
5. Django revalidates publication visibility and reads the authenticated senior from the session before building every response.

No name, Senior ID, inclusion record, announcement record, database row, administrative record, token or conversation history is sent to Gemini. Chat context contains only the current published announcement ID in the authenticated Django session and is removed by **Clear conversation**. No message content is logged or stored.

### Gemini configuration

Install `google-genai` through `requirements.txt` or `requirements-lock.txt`. The verified default model is `gemini-3.1-flash-lite`; `GEMINI_MODEL` can override it without a code change.

```env
GEMINI_ENABLED=false
GEMINI_API_KEY=
GEMINI_MODEL=
GEMINI_TIMEOUT_SECONDS=10
GEMINI_ACCOUNT_REQUESTS_PER_HOUR=20
GEMINI_APPLICATION_REQUESTS_PER_HOUR=200
CHATBOT_ACCOUNT_REQUESTS_PER_HOUR=120
```

Keep `GEMINI_ENABLED=false` until the API key, current Google terms and data-use conditions have been reviewed. Then set the key privately, optionally set the model, and enable the flag. The key is read only by Django and must never be placed in templates or JavaScript.

Gemini limits use Django's cache backend and store counters only, never messages. The default local-memory cache is suitable for one development process. A multi-worker deployment must configure a shared Django cache backend so the application-wide limit is enforced across every worker.

If Gemini is disabled, missing, over quota, times out, or returns invalid JSON, all predefined and locally recognized questions continue to work. Unrecognized questions receive a short fallback with the four primary database-backed options.

Run focused verification with:

```sh
.venv/bin/python manage.py test accounts.test_chatbot
```
# Bulk senior registration and invitation queue

Authorized OSCA administrators can choose **Bulk registration** from **Add senior**, upload the provided UTF-8 CSV template, review a strict all-or-nothing validation result, and create all accounts in one database transaction. Uploaded files are parsed in memory and are never written to disk. Validated personal data is held in an expiring database batch, erased immediately after account creation, and can be purged with:

```bash
python manage.py purge_bulk_registration_drafts
```

Account creation queues one persistent `SeniorInvitation` per senior. Email delivery is deliberately outside the HTTP request:

```bash
# Development: keep a worker running in a second terminal.
python manage.py process_invitation_queue --watch --poll-seconds 2

# One bounded pass, useful for scheduled jobs.
python manage.py process_invitation_queue --limit 100
```

For production, run the watch command under the process supervisor already used by the deployment (for example systemd, Supervisor, Docker Compose, or a platform worker process). Configure it as a separate long-running process with the same code, virtual environment, environment file, and database access as the web service. Restart it automatically on failure. Run `purge_bulk_registration_drafts` periodically, such as hourly. Multiple workers are safe: PostgreSQL row locks and per-invitation lock tokens prevent concurrent processing of the same invitation.

Required production email configuration:

```dotenv
PADASIG_PUBLIC_BASE_URL=https://your-padasig-host.example
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.example
EMAIL_PORT=587
EMAIL_HOST_USER=your-smtp-user
EMAIL_HOST_PASSWORD=your-secret-from-the-deployment-vault
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=PADASIG <no-reply@example.gov.ph>
```

Optional queue controls are documented in `.env.example`. Activation links use Django's password-reset token generator, expire according to `ACCOUNT_ACTIVATION_TIMEOUT_SECONDS`, and become invalid after the senior sets a password. The queue records Pending, Processing, Sent, and Failed states; automatic retry uses exponential backoff, while the result page can requeue only failed invitations without recreating accounts.
