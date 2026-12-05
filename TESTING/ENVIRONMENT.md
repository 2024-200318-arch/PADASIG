# QA environment

Testing took place on December 5, 2026 (Asia/Manila), against `f30b7acc21f392bb74460ca9030c25dc5b05bf09` on `qa/testing-documentation`.

| Component | Version |
|---|---|
| OS | Debian GNU/Linux 13 |
| Python | 3.12.14 |
| Django | 5.2.18 |
| PostgreSQL | 17.12 |
| Chromium | 156.0.8078.79 |
| Playwright | 1.65.3 |
| Coverage.py | 7.18.0 |
| pip-audit | 2.10.1 |
| axe-core | 4.10.3 |

The QA checkout was cloned at the current remote main tip. README, setup_local.py, both requirements files, the key names in .env.example, and Django settings were reviewed. The pinned requirements and QA tools were installed in a temporary virtual environment. PostgreSQL ran in a disposable Docker container bound to loopback. Django used environment-only database parameters and a generated session-local secret. The migration and seed commands targeted only the disposable QA database. Coverage and focused tests used Django-created test databases. Chromium used a loopback development server, seeded fictional records, and separate fictional test accounts. External browser resources were blocked during automated navigation. SMS and Gemini were disabled, and email used Django’s in-memory backend. Existing mock tests exercised provider adapters.

An initial plain-suite run overlapped with creation of a test database of the same name and produced invalid database errors. It was replaced by clean baseline runs using a separate database name. The initial browser script selected a hidden submit control on senior login. Its affected observations were discarded and the corrected script was rerun. The filesystem prevented pip-audit from writing its default home cache. The scan succeeded using a temporary cache and checked the eight pinned entries. Transitive dependencies outside that lock list were outside this scan.

See [command evidence](evidence/checks.txt) for tool versions, pre-deployment warnings and migration results.
