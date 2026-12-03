# PADASIG implementation handoff

Last updated: December 3, 2026 (Asia/Manila)  
Repository: `reygelpadios/PADASIG`  
Branch: `main`  
Current commit: `c855c5d` (`Update and revision`)  
Remote status at handoff: `main` and `origin/main` point to the same commit; working tree was clean before this file was added.

## Executive summary

PADASIG is a Django/PostgreSQL monolith with two deliberately separate presentation layers over shared domain data:

- The **senior portal** under `/` provides authentication, onboarding, dashboard benefits, announcements, document requirements, profile management, accessibility settings, and the PADASIG Assistant.
- The **custom OSCA administration portal** under `/osca/` is now the primary operational interface for announcements, inclusion/read records, senior accounts, administrator accounts, activity history, bulk registration, and invitation delivery.
- Django Admin remains available at `/admin/` as a restricted maintenance and emergency-recovery interface. It has not been disabled because complete custom-portal parity and recovery testing still need formal sign-off.

The implementation preserves Django authentication, ORM, permissions, migrations, audit records, and business rules. UI work was layered onto existing services instead of creating a parallel data model.

## Architecture decisions

### Application boundaries

| Area | Responsibility | Important locations |
| --- | --- | --- |
| `accounts` | User/Senior models, senior authentication and onboarding, senior-facing views, invitation queue, chatbot, privacy/session controls | `accounts/models.py`, `accounts/views.py`, `accounts/registration.py`, `accounts/invitations.py`, `accounts/chatbot/` |
| `announcements` | Announcement lifecycle, revisions, inclusion/read records, beneficiary validation, private files, SMS simulation/outbox, reporting | `announcements/models.py`, `announcements/services.py`, `announcements/reporting.py` |
| `benefits` | Benefit program definitions associated with announcements | `benefits/` |
| `osca` | Custom administrator portal, account management, bulk registration, announcement wizard, shared admin design system | `osca/account_views.py`, `osca/announcement_views.py`, `osca/bulk_registration.py`, `osca/templates/osca/`, `osca/static/osca/` |
| `config` | Settings, root URLs, PostgreSQL, email, Gemini, SMS and security configuration | `config/settings.py`, `config/urls.py` |

### Shared backend, separate interfaces

- Senior and administrator pages use separate templates, CSS, navigation, and permission gates.
- Both interfaces use the same Django session/authentication system and database records.
- Account and announcement rules live in services and model validation, not JavaScript.
- UI-disabled actions remain protected server-side against direct requests.
- Private beneficiary CSV/PDF and requirement media are served only through authenticated, permission-checked views; `MEDIA_ROOT` is not exposed as public media.

### Administrator authorization

- The custom portal accepts active staff superusers or active staff in the single `Administrator` group.
- Legacy OSCA roles are consolidated through migrations/setup without changing record ownership.
- Group membership is checked on each request.
- Generated/reset staff credentials require a password change before either administrative interface is available.
- Last-active-administrator, self-deletion, superuser protection, permission checks and CSRF enforcement remain server-side.

### UI and accessibility strategy

- Existing PADASIG navy/sky-blue branding and reusable CSS variables were retained.
- Light and dark modes share layout dimensions; theme switching changes tokens/assets rather than geometry.
- Interactive targets are generally at least 44–48px.
- Motion uses short opacity/transform/color transitions and honors `prefers-reduced-motion`.
- No new frontend framework was introduced; interactions use semantic HTML, CSS and vanilla JavaScript.

## Senior portal work completed

### Dashboard profile and benefit overview

- Refined profile hierarchy, avatar alignment, Senior ID treatment, Edit Profile button, settings control, spacing, borders and shadows.
- Refined benefit title/icon/status badge, payout Date/Time/Venue/Amount grid, documents for Senior/Proxy, and OSCA update timestamp.
- Benefit card uses flexible layout so its timestamp can settle at the bottom without a hardcoded content height.
- Desktop columns align naturally; mobile returns to content-driven height.
- Readable body/supporting typography and senior-friendly controls were preserved.

### Senior navigation and performance

- Senior sidebar now contains Dashboard, Documents, Announcements and Profile.
- Removed the Help & Support navigation item and obsolete support template/route while preserving password recovery at `/help/password/` and the chatbot.
- Reduced conflicting animation and navigation behavior; transitions are centralized and lightweight.
- Theme transitions and controls respect reduced-motion preferences.
- Loading screen keeps the PADASIG logo/wave experience with shared theme sizing and reduced flicker.
- Browser lifecycle code handles `pageshow`, `pagehide`, session renewal and loading transitions without artificial navigation delays.

### Documents and Announcements pages

- Header, search and card content share consistent container alignment and responsive spacing.
- Announcement cards retain existing data and behavior while using consistent buttons and theme states.
- Removed enlarge icons from “View announcement” and standardized hover/focus/pressed styling.
- Removed visible `DEMO`, “Fictional data only,” and development-poster labels from senior-facing UI only; development/admin data controls remain.
- Fictional database records were not deleted.

### Senior authentication and themes

- Added shared senior authentication layout and light/dark theme files.
- Added theme initialization before render to reduce flashes and layout shifts.
- Refined login, loading, password setup and onboarding surfaces.
- Added English/Filipino localization assets and language-aware preferences.
- Replaced oversized PNG assets with optimized JPG/PNG variants where appropriate.

### PADASIG Assistant

- Added authenticated endpoint: `POST /portal/chatbot/`.
- Uses local intent matching first for English, Filipino and Taglish.
- Reads facts only from currently published Django records and the signed-in senior’s authorized data.
- Gemini is optional and used only to classify sanitized, unknown text into a fixed intent allowlist.
- Names, IDs, emails, phone numbers, addresses, database rows, tokens and message history are blocked from external classification.
- Prompt-injection-like requests fail closed and remain local.
- Chat messages are not stored; only the selected announcement ID is kept in the Django session and can be cleared.
- Per-account and application rate limits are implemented through Django’s cache backend.
- If Gemini is disabled, unavailable, invalid or over quota, local supported questions continue to work.

## OSCA admin portal work completed

### Sidebar, themes and navigation

- Standardized sidebar icon sizing, spacing, typography, active states, focus states and bottom account controls.
- Account Settings and Log out are separated at the bottom; logout has a restrained danger hover state.
- Removed the visible Django Admin transition block from the sidebar.
- Uses one shared logo `<img>` and swaps `src` for the active theme.
- Preserved the dark logo’s `1.12` optical scale and adjusted the light variant separately to avoid duplicated/distorted rendering.
- Theme switching avoids replacing layout boxes, reducing flicker and layout shift.
- `/admin/` remains enabled in `config/urls.py` for authorized maintenance users.

### Announcement management

- Custom announcement listing supports real records, search, filtering, sorting, pagination, read/inclusion summaries and permission-gated removal.
- Six-step announcement wizard supports drafts, autosave, dirty-form protection, uploads, validation, revisioning, SMS simulation and explicit publication confirmation.
- Announcement removal is version-checked and permission-gated. Published/archived posts are soft-removed; historical reads, inclusions, revisions and audits remain.
- Private files use explicit allowlists and authenticated download routes.
- Insights poster now fills its upper card area edge-to-edge with `object-fit: cover`; selector overlays the poster and a theme-aware fade blends into the card.
- Announcement Reads cards reuse the same poster/fade treatment while retaining title, revision, timestamp, avatars and See readers behavior.

### Senior and administrator accounts

- Senior Accounts provides status totals, filters, search, pagination, record detail, editing, account actions and activity history.
- Existing manual registration remains a five-step workflow.
- Add Senior opens a responsive Manual/Bulk selection modal with equal cards, accessible radio state, keyboard focus and no clipped titles.
- Administrator Accounts uses a compact Actions trigger per row rather than inline links.
- Action menus are fixed-positioned to avoid clipping, right-aligned to triggers, open upward when needed, and support one-open-at-a-time, click-outside, Escape, arrow/Home/End keyboard navigation and synchronized `aria-expanded`.
- Protected actions remain visible but disabled with the reason directly beneath them.
- Actions the signed-in administrator lacks permission to use are omitted.
- Backend account-action and deletion services repeat every authorization/protection check under a transaction.

## Bulk senior registration

### Workflow

1. **Upload CSV** using drag/drop or file selection; administrators can download the UTF-8 template.
2. **Review & Validate** with preview and totals for valid, invalid and duplicate rows.
3. **Create & Notify** after explicit confirmation.

Template columns:

```text
senior_id,full_name,date_of_birth,barangay,address,email,mobile_number
```

### Validation and privacy

- Server-side validation covers required fields, five-digit Senior IDs, uniqueness, duplicate rows, existing accounts, dates, email formats and Philippine mobile numbers.
- IDs and mobile numbers remain strings so leading zeros are preserved.
- Validation is all-or-nothing; any invalid row blocks the import.
- Error reports contain row number, affected field and validation message.
- CSVs are parsed in memory and are not written to disk.
- Validated payloads live in an expiring `BulkSeniorImport` record, are cleared after creation, and can be purged by management command.
- Creation reuses `accounts.registration.create_senior_account` and runs in one database transaction.
- Duplicate submissions and existing records are protected by batch state, unique constraints and transactional checks.
- Bulk operations are recorded in administrative audit history.

### Persistent invitation queue

- Each created account receives one `SeniorInvitation` record via a one-to-one Senior relationship.
- Statuses: Pending, Processing, Sent and Failed.
- Delivery occurs outside the HTTP request through `process_invitation_queue`.
- PostgreSQL `select_for_update(skip_locked=True)` and per-invitation lock tokens prevent concurrent workers from sending the same row.
- Stale Processing locks are recovered after `INVITATION_LOCK_TIMEOUT_SECONDS`.
- Failures use exponential backoff capped by configured maximum attempts/delay.
- Manual retry requeues only failed invitations and does not recreate accounts or resend successful invitations.
- Email failures do not roll back created accounts.
- Activation uses Django’s password-reset token generator: expiring, single-use after password setup, and no plaintext password in email/logs.

Commands:

```bash
# Development worker
.venv/bin/python manage.py process_invitation_queue --watch --poll-seconds 2

# Scheduled/bounded production pass
.venv/bin/python manage.py process_invitation_queue --limit 100

# Remove expired validated payloads
.venv/bin/python manage.py purge_bulk_registration_drafts
```

Production should run the worker as a separate supervised process using the same code, environment and PostgreSQL database as the web service.

## Data and security decisions

- No plaintext passwords, activation tokens or SMTP/API credentials are logged.
- `.env` is ignored and holds local credentials.
- `.env.example` contains empty credential placeholders and safe non-secret defaults.
- A Gemini/GCP key was previously committed to `.env.example`; commit history was rewritten before the accepted push. **That key must still be revoked/rotated**, then the new value placed only in `.env` or a production secret manager.
- SMS delivery remains opt-in through `SMS_ENABLED`; TextBee credentials are backend-only.
- Gemini remains opt-in through `GEMINI_ENABLED`.
- Production cookies become Secure when `DEBUG=False`; sessions are HttpOnly and SameSite=Lax.
- Senior idle timeout, login throttling, POST-only logout/actions, CSRF, signed creation/review tokens and explicit field allowlists remain in force.

## Environment variables

Credential values must never be committed. Required/important variables are documented in `.env.example`.

Key groups:

- Core: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_*`.
- SMS: `SMS_ENABLED`, `TEXTBEE_API_KEY`, `TEXTBEE_DEVICE_ID`, `TEXTBEE_BASE_URL`.
- Assistant: `GEMINI_ENABLED`, `GEMINI_API_KEY`, `GEMINI_MODEL`, Gemini/chatbot rate limits.
- Invitations: `PADASIG_PUBLIC_BASE_URL`, `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`.
- Queue/import controls: activation timeout, retry counts/backoff, lock timeout, upload size/row limit and draft TTL.

For multi-worker production, configure a shared Django cache backend so Gemini/application rate limits are global rather than process-local.

## Database and migration status

The local PostgreSQL migration plan reported all current migrations applied, including:

- `accounts.0010_bulkseniorimport_seniorinvitation`
- `announcements.0010_sms_simulation_batch`
- `announcements.0011_textbee_sms_outbox`
- `announcements.0012_account_deletion_history`

No migration was added for the latest poster/action-menu UI work.

## Verification status

### Passing checks

- `python manage.py check`: passes with no issues.
- Focused account/navigation suite: **42 tests passed**.
- Bulk registration, queue and chatbot have dedicated test modules.
- JavaScript syntax checks, `git diff --check`, focused permission/protected-account tests and source-level design detector checks passed during implementation.
- Local migrations are applied.

### Full-suite status on December 3, 2026

Command:

```bash
.venv/bin/python manage.py test --keepdb
```

Result: **207 tests discovered; 166 passed, 1 failed and 40 errored.**

The first/root failures are legacy announcement fixtures and workflow tests that create publishable payout announcements without the now-required `payout_start_time` and `payout_end_time` (and, in older fixtures, `venue`). One preview assertion also expects the old “2 registered seniors matched” copy while validation now blocks publishing first. Later PostgreSQL “connection is closed” errors appear after the earlier failures and should be reevaluated after fixture repair.

This is a test-fixture/regression debt item and should be fixed before release. Do not report the complete suite as green yet.

## Remaining work and blockers

1. **Rotate the exposed Gemini/GCP API key.** The repository no longer contains it, but the old key should be treated as compromised.
2. **Repair legacy announcement tests** by supplying required payout start/end times and venue where applicable, then rerun all 207 tests.
3. **Complete the Django Admin parity audit** before removing `/admin/`. Verify emergency recovery, user/group maintenance, permissions, announcement repair paths, audit access and documented rollback procedures.
4. **Remove residual transition references** only after parity is approved. `osca/templates/osca/wizard.html` still has a no-JavaScript note mentioning Django Admin, and `osca/templates/osca/components/settings.html` still contains an Open Django Admin link if that legacy component is rendered.
5. **Production email verification:** configure real SMTP, test delivery/expiry/single-use activation, and supervise the queue worker.
6. **Production cache verification:** configure a shared cache if multiple web workers are used.
7. **Live responsive/browser QA:** repeat authenticated checks for the newest Administrator Actions menu and Announcement Reads poster changes in light/dark mode, narrow viewports and the final table row. Automated markup/logic tests passed, but the final browser session was expired during the last pass.
8. **Lower-end/mobile performance profiling:** repeat network/performance recording with production-like posters and announcement volume.

## Deployment checklist

```bash
cd /path/to/padasig-backend
source .venv/bin/activate
pip install -r requirements-lock.txt
python manage.py migrate
python manage.py setup_osca_roles
python manage.py check
python manage.py collectstatic --noinput
```

Then:

- Set `DEBUG=False`, production hosts, database, SMTP and public base URL.
- Keep all secrets outside Git.
- Start the web process and a supervised invitation queue worker.
- Schedule `purge_bulk_registration_drafts` periodically.
- Confirm private media is not served directly by the web server.
- Test senior login/onboarding, OSCA permissions, announcement publication, CSV import, invitation retry and activation.
- Keep `/admin/` restricted to authorized system administrators until parity sign-off.

## Useful focused test commands

```bash
.venv/bin/python manage.py test accounts.test_chatbot
.venv/bin/python manage.py test osca.test_bulk_registration
.venv/bin/python manage.py test osca.test_accounts osca.test_navigation
.venv/bin/python manage.py test accounts.test_portal accounts.test_announcements
node --check accounts/static/accounts/portal.js
node --check accounts/static/accounts/chatbox.js
node --check osca/static/osca/accounts.js
node --check osca/static/osca/portal.js
```

## High-value file map

- Senior shell/dashboard: `accounts/templates/accounts/base.html`, `accounts/templates/accounts/portal.html`, `accounts/static/accounts/portal.css`, `accounts/static/accounts/portal.js`.
- Senior themes/auth: `accounts/templates/accounts/senior_auth_base.html`, `accounts/static/accounts/senior-theme.css`, `accounts/static/accounts/senior-auth.css`.
- Chatbot: `accounts/chatbot/`, `accounts/templates/accounts/includes/chatbox.html`, `accounts/static/accounts/chatbox.js`.
- Invitation queue: `accounts/invitations.py`, `accounts/models.py`, `accounts/management/commands/process_invitation_queue.py`.
- Admin shell/design system: `osca/templates/osca/shell.html`, `osca/templates/osca/base.html`, `osca/static/osca/design-system.css`, `osca/static/osca/portal.css`, `osca/static/osca/theme.js`.
- Account administration: `osca/account_views.py`, `osca/templates/osca/seniors.html`, `osca/templates/osca/staff.html`, `osca/static/osca/accounts.css`, `osca/static/osca/accounts.js`.
- Bulk registration: `osca/bulk_registration.py`, `osca/templates/osca/senior_bulk.html`, `osca/static/osca/bulk-registration.js`, `osca/test_bulk_registration.py`.
- Announcement reads/insights: `osca/templates/osca/records.html`, `osca/templates/osca/components/insight_content.html`.
- Settings and routes: `config/settings.py`, `config/urls.py`, `accounts/urls.py`, `osca/urls.py`, `.env.example`.

## Handoff principle

Continue treating the custom OSCA portal as the primary interface, while keeping domain validation, permissions, transactions and audit guarantees in shared Django services. Avoid moving security decisions into templates or JavaScript, avoid introducing a second source of truth, and do not disable `/admin/` until functional parity and recovery procedures are explicitly verified.
