# Results summary

Tested commit `f30b7acc21f392bb74460ca9030c25dc5b05bf09` on December 5, 2026.

## Case outcomes

| Module | Executed | Pass | Fail | Blocked | Not executed | Manual |
| --- | --- | --- | --- | --- | --- | --- |
| Accessibility | 8 | 1 | 7 | 0 | 1 | 1 |
| Account data integrity | 7 | 7 | 0 | 0 | 0 | 0 |
| Announcement data integrity | 15 | 4 | 11 | 0 | 0 | 0 |
| Announcement removal | 13 | 13 | 0 | 0 | 0 | 0 |
| Announcement wizard | 32 | 10 | 22 | 0 | 1 | 1 |
| Anonymous route authorization | 136 | 136 | 0 | 0 | 0 | 0 |
| Assistant | 23 | 23 | 0 | 0 | 0 | 0 |
| Beneficiary CSV boundaries | 12 | 12 | 0 | 0 | 0 | 0 |
| Bulk registration and invitations | 7 | 7 | 0 | 0 | 1 | 1 |
| Chromium workflows | 24 | 23 | 1 | 0 | 0 | 0 |
| Django Admin announcements | 12 | 6 | 6 | 0 | 0 | 0 |
| Mobile and compatibility | 0 | 0 | 0 | 0 | 3 | 3 |
| OSCA account management | 34 | 34 | 0 | 0 | 0 | 0 |
| OSCA navigation | 9 | 9 | 0 | 0 | 0 | 0 |
| OSCA portal | 23 | 23 | 0 | 0 | 0 | 0 |
| Onboarding | 4 | 4 | 0 | 0 | 0 | 0 |
| Profile and settings | 5 | 5 | 0 | 0 | 1 | 1 |
| SMS | 7 | 7 | 0 | 0 | 1 | 1 |
| Security and performance contracts | 10 | 10 | 0 | 0 | 1 | 1 |
| Seeded performance | 4 | 4 | 0 | 0 | 1 | 1 |
| Senior announcements and documents | 13 | 13 | 0 | 0 | 0 | 0 |
| Senior authentication and portal | 18 | 18 | 0 | 0 | 0 | 0 |
| Senior authentication boundaries | 7 | 7 | 0 | 0 | 0 | 0 |
| Senior dashboard and inclusion | 4 | 1 | 3 | 0 | 0 | 0 |
| Usability | 0 | 0 | 0 | 0 | 2 | 2 |
| Total | 427 | 377 | 50 | 0 | 12 | 12 |

Each distinct assertion-level case is counted once. The suite reruns below are separate measurements. An executed Django error appears as Fail in the test-case totals. The manual subset is included in Not executed.

## Automated checks

| Run | Executed | Passed | Failures | Errors | Skipped | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| Repository baseline | 226 | 184 | 1 | 41 | 0 | 34.793 |
| Repository baseline rerun | 226 | 184 | 1 | 41 | 0 | 32.634 |
| Coverage run before final QA additions | 371 | 329 | 1 | 41 | 0 | 45.840 |
| Final supplemental Django suite | 165 | 165 | 0 | 0 | 0 | 4.929 |

Django system checks passed. All migrations applied to the disposable database and appeared applied in `showmigrations`. The migration dry run found no changes. The deployment check returned two Django warnings, W004 for HSTS and W008 for HTTPS redirects. Both are expected on loopback HTTP and must be checked at the deployment boundary. Pip-audit reported 42 advisory entries for Pillow 12.3.0 in the eight-package pinned scan. This count is advisory entries as reported by the scanner.

The legacy PostgreSQL trigger test was discovered and errored during payout fixture creation. The supplemental test successfully checked that PostgreSQL rejected a bulk inclusion insert for a reminder. The two other trigger assertions inside the legacy test did not execute.

## Line coverage

| Package | Covered statements | Statements | Line coverage |
| --- | --- | --- | --- |
| accounts | 1457 | 1645 | 88.6% |
| announcements | 980 | 1287 | 76.1% |
| benefits | 21 | 21 | 100.0% |
| config | 102 | 107 | 95.3% |
| osca | 987 | 1139 | 86.7% |
| Overall | 3547 | 4199 | 84.5% |

Coverage excludes migrations and test modules. The run ended with test failures, and the final supplemental boundaries were executed separately.

## Functional completion

| Feature | Completion observed | Evidence summary |
| --- | --- | --- |
| Senior sign-in, onboarding and consent | Complete in exercised path | Valid sign-in, password change, photo skip, privacy submission and portal entry passed. |
| Profile and preferences | Partial verification | Address and field allowlist assertions passed. Chromium applied font limits, language and dark mode. |
| Announcements, documents and inclusion | Partial verification | Browser modal, direct URL, search and two account-specific states passed. Legacy model cases encountered setup errors. |
| OSCA wizard and publishing | Partial verification | All six sections were reached. The full publish/revision matrix was affected by wizard suite errors. |
| Account management and bulk registration | Complete in exercised paths | The account list, invalid CSV browser feedback and existing account lifecycle tests performed their assertions. |
| SMS delivery | Simulation and mock only | The simulation UI loaded and mocked provider tests ran. Handset delivery was outside scope. |
| Administrative audit and records | Partial verification | Existing lifecycle and history tests ran. Audit payload inspection was limited to assertions in those tests. |
| Assistant | Local and mocked behavior verified | Existing assistant tests ran. External Gemini was off. |

## Security and accessibility

Anonymous route cases, role-boundary checks, CSRF, password verification, private URL checks, and throttling ran on fictional records. The defect log contains one High dependency finding, three Medium findings, three Low findings and one Informational deployment finding. These are QA severities. axe-core node findings by impact were 3 critical, 1 serious and 7 moderate across 8 page scans. The axe impact labels describe accessibility rules and are separate from defect severity. Automated scans and keyboard checks covered only the tested states.

## Performance

| Seeded path | HTTP | Queries | Django client elapsed (ms) |
| --- | --- | --- | --- |
| /portal/ | 200 | 10 | 251.54 |
| /portal/announcements/ | 200 | 10 | 33.9 |
| /portal/documents/ | 200 | 10 | 41.61 |
| /portal/profile/ | 200 | 7 | 22.01 |

The seeded sample had 6 published posts and 2 senior accounts. The empty-data supplemental client run recorded seven queries for each of the dashboard and announcements. Both reached ten queries with seed data. These two samples do not establish per-post query growth. A 5,000-row synthetic beneficiary CSV containing unregistered IDs returned 5,000 validation issues in 51.29 ms on the supplemental test run. Browser elapsed and response-start timings for the observed navigation cases are in [browser evidence](evidence/browser-results.json).

## Coverage limits

Only Chromium ran. Cross-browser, real-device, assistive-technology, translation inventory, static accessibility review, production-sized history and human acceptance remain manual. The complete object/payload matrix and browser file replacement were not executed separately. Live providers and actual contact details were excluded. See the [manual guide](MANUAL_TEST_GUIDE.md) and [case evidence](TEST_CASES.md).
