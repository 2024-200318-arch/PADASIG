# PADASIG OSCA UI implementation plan

## Scope

This plan applies only to the custom OSCA staff portal and its staff login. It does not change the senior citizen portal, Django Admin, backend workflows, permissions, models, or URLs.

## Phase 1 — Shared UI foundation (completed)

### Audit findings

- All authenticated OSCA pages inherit `osca/templates/osca/base.html` through `shell.html`; account pages add `account_base.html`. This provides a safe shared loading point for design tokens and theme behavior.
- The login already used the approved light/dark palette and the `padasig-osca-theme` preference, but it used a login-only data attribute and duplicated its theme variables.
- `portal.css` used a legacy token set, an Arial-first stack, and many hardcoded light-only colors. `wizard.css` and `accounts.css` added more page-specific color values.
- Buttons, cards, fields, tables, status badges, dialogs, alerts, empty states, pagination, and the wizard stepper already shared stable class names. They could be standardized without changing templates or business logic.
- Theme-sensitive surfaces included the sidebar, mobile header, menus, form controls, tables, upload areas, SMS simulation panels, dialogs, and the announcement insight track.
- OSCA templates consistently inherit the shared base; no custom OSCA page was found bypassing it.
- The senior portal uses separate templates/static files, so the new stylesheet remains isolated under `osca/static/osca/`.

### Implemented foundation

- `design-system.css` is the source of truth for semantic light/dark tokens, typography, the 4px spacing scale, radii, depth, control dimensions, motion, focus, and shared components.
- `theme-init.js` applies the saved or system theme before styles render, preventing theme flash.
- `theme.js` owns theme toggles, persistence, system-preference updates, labels, and the shared `osca:themechange` event.
- The login and authenticated portal now share `data-osca-theme` and the same `padasig-osca-theme` localStorage key.
- Existing OSCA page layouts remain unchanged. Page styles now consume shared semantic tokens instead of defining competing palettes.
- Desktop and mobile theme controls are available from the shared shell.

### Verification gate

- Completed: Django system checks pass and no model migration is required.
- Completed: 150 automated tests pass; one PostgreSQL-specific test is skipped by the SQLite test runner.
- Completed: JavaScript syntax checks pass for the shared theme scripts and existing login/portal scripts.
- Completed: narrow-layout light/dark rendering was inspected on Announcements, the six-step announcement wizard, and Senior Accounts. Theme persistence was confirmed across navigation and the original light preference was restored after testing.
- Completed by source/test review: the staff login reuses the shared initializer, tokens, key, and toggle without changing its structure.
- Remaining environment limitation: the running development preview supplied a compact browser viewport, so the approved desktop composition remains covered by existing responsive rules and automated markup checks rather than a fresh 1440px capture in this phase.

## Phase 2 — Announcements dashboard redesign (completed)

- Replaced the welcome banner with the approved greeting, page title, descriptive copy, and New announcement action.
- Added three live KPI cards for announcement state totals, registered seniors, and readership for the selected/latest published announcement.
- Added URL-based All, Published, Draft, and conditional Archived filters. Search, status, sorting, insight selection, and pagination preserve one another through query parameters.
- Removed the separate Benefits column and moved non-redundant benefit names beneath announcement titles.
- Replaced the circular insight chart with accessible native progress bars and an honest Not tracked yet state for SMS delivery data.
- Preserved row actions, contextual bulk deletion, permissions, search, sorting, pagination, soft deletion, and all backend workflows.
- Verified the responsive composition at the available 1280px preview in light and dark themes. At that width, Insights intentionally moves beneath the announcement panel to prevent table overflow.

### Phase 2 verification gate

- Django system checks pass; all 151 automated tests pass with one PostgreSQL-specific test skipped by the SQLite runner.
- No model or database migration is required.
- The interface remains English-only outside the already translated staff login; broader translation coverage is deferred.

## Later phases (proposed)

1. Announcement wizard and detail surfaces.
2. Inclusion records and announcement reads.
3. Senior and administrator account management.
4. Activity logs, settings, alerts, empty/error states, and final responsive/accessibility polish.

Each phase should include visual checks in both themes, relevant functional tests, and a stop-for-approval gate.

## Insights card fix-pass acceptance checks

- Poster picker, image, fade, heading, rings, statistics, and metadata follow the approved Image 2 reading order.
- Wide posters use cover; square and portrait posters use contain without cropping.
- The poster fade occupies only the empty zone below the image and ends exactly in the card surface.
- Zero-value progress rings do not render a round-cap dot; unavailable SMS uses the thin dashed no-data ring.
- Statistics remain in three columns at card widths of 340px or more.
- Statistics use stacked rows at card widths under 340px.
- The component does not overflow horizontally at a 320px viewport.
- Light and dark themes, reduced motion, asynchronous selection, ARIA descriptions, and real database values remain functional.
