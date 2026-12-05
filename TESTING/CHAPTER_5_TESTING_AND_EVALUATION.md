# Chapter 5. Testing and Evaluation

## 5.1 Test strategy and environment

The evaluation used ISO/IEC 25010 quality characteristics as its frame. Functional suitability was assessed through role-specific workflows and boundary inputs. Reliability and security were assessed through session checks, access controls, transactional operations, and database constraints. Interaction capability and performance efficiency were assessed through browser navigation, automated accessibility checks, and local timing measurements. The evaluation was performed against commit `f30b7acc21f392bb74460ca9030c25dc5b05bf09` on December 5, 2026. Django 5.2.18 and PostgreSQL 17.12 ran in an isolated environment with fictional records. Playwright drove headless Chromium 156.0.8078.79.

## 5.2 Automated tests

Django's basic system check completed without reported issues. Migrations applied and the dry run found no schema changes. The deployment check reported warnings related to HTTPS redirect and strict transport security. The initial clean test run was repeated in a disposable database and produced the same result.

**Table 5.1. Automated test execution**

| Run | Executed | Passed | Failures | Errors | Skipped | Seconds |
| --- | --- | --- | --- | --- | --- | --- |
| Repository baseline | 226 | 184 | 1 | 41 | 0 | 34.793 |
| Repository baseline rerun | 226 | 184 | 1 | 41 | 0 | 32.634 |
| Coverage run before final QA additions | 371 | 329 | 1 | 41 | 0 | 45.840 |
| Final supplemental Django suite | 165 | 165 | 0 | 0 | 0 | 4.929 |

**Table 5.2. Application line coverage**

| Package | Covered statements | Statements | Line coverage |
| --- | --- | --- | --- |
| accounts | 1457 | 1645 | 88.6% |
| announcements | 980 | 1287 | 76.1% |
| benefits | 21 | 21 | 100.0% |
| config | 102 | 107 | 95.3% |
| osca | 987 | 1139 | 86.7% |
| Overall | 3547 | 4199 | 84.5% |

## 5.3 Functional test cases

The senior followed the first-login workflow through password change, profile setup and privacy acknowledgment. The dashboard displayed different inclusion states for the two fictional accounts. The OSCA account opened the administrative workspace and advanced through the six announcement sections. Figures 5.1–5.4 show senior sign-in and setup. Figures 5.5–5.15 show the senior portal, including both inclusion states. Figures 5.17–5.24 show the OSCA workspace, wizard and accounts. Figures 5.25–5.28 show the invalid login, text settings and CSV error states. The full case register provides the inputs, results and evidence.

**Table 5.3. Functional outcomes by feature**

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

## 5.4 Security and privacy testing

The tester requested protected routes without authentication and checked role restrictions with fictional senior and staff sessions. The browser returned HTTP 403 when a senior entered the OSCA workspace, as shown in Figure 5.16. Tests verified password hashing through model assertions, CSRF rejection for logout, and equivalent public error messages for wrong credentials and unknown identifiers. Mocked delivery tests used synthetic records. The package audit reported 42 advisory entries associated with the pinned Pillow version. Production edge controls and live delivery were outside the execution scope.

## 5.5 Integrity, accessibility, and performance results

The beneficiary CSV checks accepted a registered identifier and rejected malformed, duplicate, unregistered, incorrectly encoded, missing-header and oversized inputs. A supplemental PostgreSQL test verified that a reminder cannot receive a bulk-inserted inclusion record. The repository's broader trigger case errored before reaching its assertions because its fixture omitted required payout fields. The 5,000-row synthetic rejection case completed in 51.29 ms.

The axe-core scans recorded 3 critical, 1 serious and 7 moderate node findings across 8 pages. Findings included accessible naming, contrast and landmark organization. The dashboard showed no document overflow at the three sampled widths. At 375 px, four links were visible in the mobile navigation. Figures 5.11–5.13 show the viewport samples.

**Table 5.4. Seeded performance observations**

| Seeded path | HTTP | Queries | Django client elapsed (ms) |
| --- | --- | --- | --- |
| /portal/ | 200 | 10 | 251.54 |
| /portal/announcements/ | 200 | 10 | 33.9 |
| /portal/documents/ | 200 | 10 | 41.61 |
| /portal/profile/ | 200 | 7 | 22.01 |

The timings describe single local requests. Further runs across increasing announcement volumes are needed to establish query growth and representative latency.

## 5.6 Defects found

The clean suite repeated 19 payout-related setup or workflow errors and one preview assertion failure. Twenty-two wizard tests reported a closed PostgreSQL connection. The first observed connection error followed a streaming response close inside a wizard test. The package advisory, accessible-name issues, contrast and landmark findings affected separate evaluation categories.

**Table 5.5. Defect log severity totals**

| Severity | Count |
| --- | --- |
| Critical | 0 |
| High | 1 |
| Medium | 3 |
| Low | 3 |
| Informational | 1 |

## 5.7 Results summary

The case register contained 439 cases. The tester executed 427 cases, of which 377 passed and 50 failed. 12 cases remained unexecuted and 0 were classified as blocked. The results establish the observed behavior for the tested version, account states and data volume. The suite errors and remaining manual evaluation limit the release conclusions.

## 5.8 Usability and user acceptance testing

A moderator would recruit consenting senior and OSCA participants and assign fictional records. Senior tasks would include signing in, locating a payout, checking inclusion and proxy requirements, adjusting text size and signing out. OSCA tasks would include validating a CSV, reviewing and publishing a fictional advisory in simulation, and locating an audit entry. The moderator would record completion, time, errors, assistance and comments. Participants would answer the ten-item System Usability Scale questionnaire listed in the manual test guide. A score would be calculated by subtracting one from odd-item responses, subtracting even-item responses from five, and multiplying the sum by 2.5. The group would summarize results by role and record acceptance decisions after resolving significant barriers.

**Table 5.6. Usability and acceptance results**

| Role | Participants | Completion | Assistance | SUS score | Acceptance decision |
|---|---|---|---|---|---|
| Senior | | | | | |
| OSCA | | | | | |
