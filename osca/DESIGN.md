# PADASIG OSCA — Shared design system

## Overview

The OSCA portal uses an Operate-mode design system: clear hierarchy, restrained surfaces, predictable controls, and accessible light/dark themes. The system applies only to the custom OSCA staff portal and staff login; the senior portal and Django Admin remain separate. Phase 1 establishes shared foundations without restructuring individual pages.

## Colors

Source of truth: `osca/static/osca/design-system.css` (paths here are project-relative). Legacy aliases remain temporarily available so existing pages can migrate without layout or behavior changes.

| Token or role | Value | Use |
| --- | --- | --- |
| `--color-page` | `#F6FAFD` / `#07111F` | Light/dark page canvas |
| `--color-sidebar` | `#FFFFFF` / `#0B1523` | Shared navigation surface |
| `--color-surface` | `#FFFFFF` / `#0F1A2A` | Cards, panels, and dialogs |
| `--color-text` | `#12202E` / `#FFFFFF` | Primary text |
| `--color-text-muted` | `#5F7388` / `#93A7BC` | Supporting text and placeholders |
| `--color-accent` | `#2A86D2` / `#39A5E6` | Focus and selected controls |
| `--color-link` | `#0B63B0` / `#7CC4F2` | Text links |
| `--color-primary-start/end` | `#1478C8` → `#0E62AE` | Primary action gradient in both themes |
| `--color-border` | `#DCE7F0` / white at 10% | Dividers and panel borders |
| `--color-input-border` | `#CBD9E6` / `#40536B` | Form control boundaries |

Keep the darker action blue for white-on-blue controls. Published, draft, and archived badges pair text labels with green, amber, and gray treatments respectively; color is not their sole meaning.

## Typography

Inter with a system UI fallback stack; base size 16px and line-height 1.5. The shared type tokens define page, panel, section, body, label, and caption levels. Tables use tabular numerals and stronger headers. Preserve wrapping for long names and titles.

## Layout

Desktop uses a fixed, vertically scrollable 244px sidebar and matching workspace offset. Announcements is the portal landing page; the former duplicate Dashboard route redirects here. The dashboard uses three KPI cards followed by a two-to-one announcement/insight grid. At 1350px and below, Insights moves beneath the announcement panel so the management table never overlaps it. At 760px and below, a 64px sticky header toggles mobile navigation, the workspace loses its sidebar offset, and content stacks. Complex tables remain inside labelled horizontal scroll regions rather than widening the page.

The OSCA staff login is a focused, centered authentication card over a decorative dot-matrix Pasig map. It supports system-aware light/dark themes and English/Filipino copy without changing the separate senior login. Its page-specific assets and behavior live in `osca/static/osca/login.css`, `osca/static/osca/login.js`, and `osca/static/osca/images/`; cropped light and authored dark logo variants keep the mark legible at the same optical size in both themes.

## Elevation & Depth

White panels and pale blue backgrounds establish hierarchy in the portal. The login uses an opaque white surface in light mode and an opaque navy surface in dark mode, keeping the decorative map behind the card. Shadows are reserved for elevated interactive surfaces such as the login card, language menu, settings menu, and open mobile sidebar.

## Shapes

Cards use a 16px radius, controls use 12px, and pills are reserved for compact statuses. Shared actions and fields use a 48px minimum height. Keyboard focus uses a three-pixel theme-aware accent outline; form controls receive a matching focus ring.

## Components

- `templates/osca/base.html`: OSCA stylesheet/script loading, document language, skip link, and shared SVG icon definitions.
- `templates/osca/shell.html`: desktop sidebar, mobile toggle, main landmark, phase-labelled future modules, Admin access, and POST logout.
- `templates/osca/login.html`: staff credentials, labelled fields, password visibility control, account-access guidance, and senior-login link.
- `templates/osca/dashboard.html`: page heading, live KPI cards, URL-based search/status/sort controls, streamlined announcement table, pagination, Admin row actions, and contextual bulk deletion.
- `templates/osca/components/insights.html`: automatic announcement selection, accessible progress bars for readership and inclusion, and an explicit untracked state for SMS delivery data.
- `templates/osca/components/settings.html` and `icon.html`: native disclosure for account actions and reusable decorative icons.
- `templates/osca/password.html` and `password_done.html`: account password form and confirmation within the shared shell.
- `static/osca/portal.css`: isolated OSCA styling and responsive rules. `static/osca/portal.js`: password visibility state, navigation expansion/closure, settings dismissal, and reduced-motion-aware ring animation. Navigation closes on Escape or when focus moves outside both sidebar and toggle.

## Do's and Don'ts

- Preserve inherited assets, approved colors, labelled controls, visible focus, and explicit Admin handoffs.
- Keep future modules clearly unavailable and metrics honest about missing data.
- Do not introduce a new visual concept, refactor the portal, or alter senior styles as part of this extension.

## Announcements dashboard (Phase 2)

The dashboard follows the approved light/dark mockups with a restrained operational layout. Announcement counts are split by workflow state, while the readership KPI is explicitly scoped to the selected or latest published announcement. Status filters use GET parameters and preserve search, sort, and insight selection. Archived remains available when records exist. Benefit names appear only as secondary title metadata when they add information. The Status header exposes a keyboard-focusable explanation, compact pills combine text and dots, and pagination is omitted when there is only one page. Insights use native progress elements; simulated SMS preparation is never presented as delivery analytics.

### Review scope and disposition — 2026-11-27

The independent finish review inspected OSCA templates/static files and four supplied desktop/mobile dashboard/login screenshots. The follow-up checked only two fixes and updated `previews/osca/login-desktop.jpg` and `login-mobile.jpg`, both viewed directly.

- **Resolved — field boundaries:** `portal.css:29` now uses `#71869C`, yielding 3.76:1 contrast against white; updated login screenshots show the darker borders without layout regression.
- **Resolved by source review — mobile focus obstruction:** `portal.js:20–26` closes navigation on `focusin` outside sidebar/toggle and resets expanded state through `closeNav()`. No live navigation focus check was performed: the browser session was logged out for logout verification, as reported by the requester.

Disposition: **ship for these two findings**, with the live interaction verification limitation retained. Dashboard screenshots precede the border/focus fixes and support only the earlier layout review; no layout change was reported. The mobile dashboard capture covers only the upper portion. Screenshots do not establish keyboard/touch behavior. This follow-up is not an expanded audit or a full accessibility certification; backend/tests were not rerun. No global PRODUCT/DESIGN or senior-style changes are part of this handoff.


## Announcement wizard (Phase 2)

Six numbered steps use center-aligned connectors, action-blue active/completed circles and pale pending circles. Completed steps show checkmarks, and the strip can scroll horizontally on compact screens without shrinking tap targets. Native buttons support keyboard navigation; headings receive focus on step changes. Existing portal panels, tokens, buttons and spacing are reused. Requirements and payout fields use two columns on desktop and one on narrow screens. Upload controls always include a native browse alternative to drag/drop. Errors and save status use live regions. Step 5 uses compact summary cards, a message composer, an accessible preview dialog and a server-paginated recipient table. Simulation Mode is labelled at the heading, explanatory notice, provider summary, message preview and final review so prepared records cannot be mistaken for sent SMS. Validation and publication move to Step 6. The publication confirmation is separate from draft fields, so checking it does not invalidate the saved review token or hide its controls. Publishing uses a disabled busy state and restores the action with a recoverable error when the request fails. The native leave dialog traps focus and provides explicit save/discard/continue actions. Reduced-motion behavior inherits the portal stylesheet; wizard controls do not require animation.


## Phase 3 account surfaces

Account pages inherit the OSCA Sky Blue/action-blue palette, fixed sidebar, native controls, bordered fact grid and five-circle wizard. Senior Accounts leads with one Add Senior action, compact totals and search/status filters. Details expose account controls only on Overview; historical records use read-only tabs. Registration generates credentials at confirmation rather than persisting a plaintext password during the steps. Temporary credentials are cleared from the document when leaving. Activity Logs group by senior; administrative audit records remain backend history rather than a separate portal destination. Inclusion Records and Announcement Reads group by announcement revision, then expose searchable senior-level detail tables with preserved list state. Responsive CSS stacks field grids and filters while tables stay inside labelled scroll regions.

Announcement tables use an Actions column with a keyboard-accessible three-dot disclosure. Its fixed-position menu avoids clipping inside the responsive table scroller. Choosing Remove Post enters a contextual bulk-selection mode: current-page checkboxes, Select All with an indeterminate state, selected-row tint, selection count, Cancel, and one destructive Remove Selected action replace the row menus temporarily. One reusable native dialog lists every selected title before confirmation. All workflow states are soft-removed so inclusion records, reads, SMS simulations, revisions, and audit history remain intact. Removed historical records retain a red text badge only on their direct management page and do not appear in current dashboard counts.
