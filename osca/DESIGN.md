# PADASIG OSCA — Phase 1 design handoff

## Overview

This scoped extension inherits the existing PADASIG portal identity: agency logos, riverfront imagery, blue/navy typography, white rounded surfaces, and familiar form controls. Its mode is Operate: staff sign in with username/password, inspect a read-only database-backed announcement table and available insights, and follow explicit links to Django Admin for management. Future modules remain visibly marked with their coming phase. Preserve this approved design; this document applies only to OSCA, not the senior portal or the whole project.

## Colors

Source of truth: `osca/static/osca/portal.css` (paths here are project-relative).

| Token or role | Value | Use |
| --- | --- | --- |
| `--sky` | `#0EA5E9` | Sky-blue accent and welcome gradient endpoint |
| `--action` | `#0369A1` | Primary actions, links, table header, focus outlines |
| `--navy` | `#123B82` | Brand headings and navigation text |
| `--ink` | `#172B49` | Main text |
| `--muted` | `#52657B` | Supporting text |
| `--surface` | `#FFFFFF` | Cards and controls |
| `--ground` | `#F3F8FC` | Workspace background |
| `--line` | `#D8E3ED` | Decorative dividers and panel borders |
| `--ring-track` | `#E6EDF5` | Insight ring tracks |
| Input/select border | `#71869C` | Control boundaries; 3.76:1 against white |

Keep the darker action blue for white-on-blue controls. Published, draft, and archived badges pair text labels with green, amber, and gray treatments respectively; color is not their sole meaning.

## Typography

Arial, Helvetica, sans-serif; base size 16px and line-height 1.5. Main headings use `clamp(1.65rem,2.2vw,2.3rem)`, line-height 1.2; section headings use 1.3rem. Tables and supporting labels use compact sizing appropriate to the staff workspace. Preserve wrapping for long names and titles.

## Layout

Desktop uses a fixed, vertically scrollable 244px sidebar and matching workspace offset. Announcements is the portal landing page and pairs the management column with a 320px insight column (370px at 1600px); the former duplicate Dashboard route redirects here. At 1180px and below, analytics move beneath the main column. At 760px and below, a 64px sticky header toggles mobile navigation, the workspace loses its sidebar offset, and content stacks. The table retains a 540px minimum width inside a focusable horizontal scroll region.

The OSCA staff login is a focused, centered authentication card over a decorative dot-matrix Pasig map. It supports system-aware light/dark themes and English/Filipino copy without changing the separate senior login. Its page-specific assets and behavior live in `osca/static/osca/login.css`, `osca/static/osca/login.js`, and `osca/static/osca/images/`; cropped light and authored dark logo variants keep the mark legible at the same optical size in both themes.

## Elevation & Depth

White panels and pale blue backgrounds establish hierarchy in the portal. The login uses an opaque white surface in light mode and an opaque navy surface in dark mode, keeping the decorative map behind the card. Shadows are reserved for elevated interactive surfaces such as the login card, language menu, settings menu, and open mobile sidebar.

## Shapes

Panel radius is `--radius:16px`; login card 24px; buttons 10px; inputs/selects 9px. Standard actions and fields have a 46px minimum height. Keyboard focus uses a 3px action-blue outline with 3px offset.

## Components

- `templates/osca/base.html`: OSCA stylesheet/script loading, document language, skip link, and shared SVG icon definitions.
- `templates/osca/shell.html`: desktop sidebar, mobile toggle, main landmark, phase-labelled future modules, Admin access, and POST logout.
- `templates/osca/login.html`: staff credentials, labelled fields, password visibility control, account-access guidance, and senior-login link.
- `templates/osca/dashboard.html`: welcome/role area, read-only announcement table, search/sort/pagination, Admin action links, and summary cards.
- `templates/osca/components/insights.html`: announcement selection, available metric rings, equivalent text values, and explicit unavailable reasons. Decorative SVG rings are hidden from assistive technology.
- `templates/osca/components/settings.html` and `icon.html`: native disclosure for account actions and reusable decorative icons.
- `templates/osca/password.html` and `password_done.html`: account password form and confirmation within the shared shell.
- `static/osca/portal.css`: isolated OSCA styling and responsive rules. `static/osca/portal.js`: password visibility state, navigation expansion/closure, settings dismissal, and reduced-motion-aware ring animation. Navigation closes on Escape or when focus moves outside both sidebar and toggle.

## Do's and Don'ts

- Preserve inherited assets, approved colors, labelled controls, visible focus, and explicit Admin handoffs.
- Keep future modules clearly unavailable and metrics honest about missing data.
- Do not introduce a new visual concept, refactor the portal, or alter senior styles as part of this extension.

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
