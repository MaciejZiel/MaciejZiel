# Hi, I'm Maciej Zieliński

[![PyPI](https://img.shields.io/pypi/v/pytest-queryguard?label=pytest-queryguard&logo=pypi&logoColor=white)](https://pypi.org/project/pytest-queryguard/)

## About

I'm a junior Python backend developer and a fourth-year Computer Science student at PJATK in Warsaw. I mostly write Python: REST APIs and backend systems, data pipelines and some applied AI. I like clean architecture and tests, and I prefer projects that solve a real problem.

**Looking for a junior backend / Python developer role or internship in Warsaw or remote.**

<img src="https://skillicons.dev/icons?i=py,fastapi,postgres,docker,ts,react,svelte,git,linux&perline=9" alt="Technologies I use: Python, FastAPI, PostgreSQL, Docker, TypeScript, React, Svelte, Git and Linux" height="40">

## Projects

| Project | What it is | Links |
| :-- | :-- | :-- |
| **Undercut** | Formula 1 stats since 1950, race analysis and replay, and a podium prediction game. Django modular monolith with a PostgreSQL transactional outbox, Next.js frontend, self-hosted. | [Try it live](https://undercut.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/undercut) |
| **pytest-queryguard** | pytest plugin that fails a test when it sends N+1 queries (a lazy load or the same statement once per row) and points to the line and the fix. SQLAlchemy 2 (sync, async, FastAPI, Flask, Litestar) and Django, query and route budgets, a missing-index check (PostgreSQL, SQLite, MySQL), a per-request mode for running apps, a VS Code extension and a GitHub Action. Stable since 1.0.0 (November 2026), 1.2.0 in release candidates, 24 releases, 311 merged pull requests. | [Source](https://github.com/MaciejZiel/pytest-queryguard) · [PyPI](https://pypi.org/project/pytest-queryguard/) · [Docs](https://maciejziel.github.io/pytest-queryguard/) |
| **Contrail** | Self-hosted real-time flight tracker with a WebGL map, a photo per aircraft, the full track and the route ahead. | [Try it live](https://contrail.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/contrail) |
| **Reroute** | Live Warsaw transit map with delays, plus a LightGBM model that predicts arrival delays (about 9% lower error than a persistence baseline on held-out data). | [Try it live](https://reroute.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/Reroute) |
| **clip_to_text** | Local video-to-text transcription with queued jobs, live progress and SRT export. | [Source](https://github.com/MaciejZiel/clip_to_text) |
| **pgqueue** | Background job queue on PostgreSQL (`SKIP LOCKED`, leases, retries, dashboard). | [Source](https://github.com/MaciejZiel/pgqueue) |
| **Gravity Studio** | Interactive Solar System viewer: a Pygame desktop app and a Three.js browser version, with orbital elements from JPL and textures from Solar System Scope. | [Try it live](https://gravity.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/gravity_studio) |
| **plan-bot** | Telegram and Discord bot for university timetables from ICS feeds. | [Source](https://github.com/MaciejZiel/plan-bot) |

Self-hosted demos: [System status](https://status.maciejzielinski.dev)

## Open source

Work that came out of building and testing pytest-queryguard.

Merged:

- [SQLAdmin #1173](https://github.com/smithyhq/sqladmin/pull/1173): eager-loads relationships on dotted list columns, fixing a per-row lazy load (N+1) on the list page and in exports, found by running pytest-queryguard on SQLAdmin's test suite.
- [litestar-org/awesome-litestar #23](https://github.com/litestar-org/awesome-litestar/pull/23): added pytest-queryguard to Developer Tools.
- [cleder/awesome-python-testing #135](https://github.com/cleder/awesome-python-testing/pull/135): added pytest-queryguard to the Tools list.
- [sqlalchemy-utils #838](https://github.com/kvesteri/sqlalchemy-utils/pull/838): fixed the Read the Docs build so autodoc can import the package.

Open:

- [Mealie #9173](https://github.com/mealie-recipes/mealie/pull/9173): reload the rows created by `create_many` in one query instead of one per row.
- [Baby Buddy #1207](https://github.com/babybuddy/babybuddy/pull/1207): load the child and tags of list entries with the page instead of per row.
- [MLflow #28458](https://github.com/mlflow/mlflow/pull/28458): N+1 fix in the tracking store (`batch_get_trace_infos`: queries per trace → a constant number).
- [pretix #6856](https://github.com/pretix/pretix/pull/6856): organizer-level order and invoice lists in the API ran one event query per row (50 orders: 367 → 25 queries).
- [django-guardian #1080](https://github.com/django-guardian/django-guardian/pull/1080): orphan permission cleanup looked up each object on its own (200 permissions: 202 → 3 queries).
- [wger #2630](https://github.com/wger-project/wger/pull/2630): ingredient overview loaded each image on its own (20 rows: 22 → 2 queries).
- [SQLAdmin #1182](https://github.com/smithyhq/sqladmin/pull/1182), [#1183](https://github.com/smithyhq/sqladmin/pull/1183): stop running sync-session queries on the event loop (filter lookups, RBAC edits).
- [starlette-admin #970](https://github.com/jowilf/starlette-admin/pull/970), [#971](https://github.com/jowilf/starlette-admin/pull/971): savepoint release off the event loop; read the primary key before commit so async create/edit don't fail with `MissingGreenlet`.
- [conda-forge staged-recipes #35938](https://github.com/conda-forge/staged-recipes/pull/35938): a conda-forge package for pytest-queryguard.
- [pytest #15164](https://github.com/pytest-dev/pytest/pull/15164): make `Pytester.syspathinsert()` affect subprocesses.
- [pytest-xdist #1397](https://github.com/pytest-dev/pytest-xdist/issues/1397): reported the `is_xdist_controller()` problem and proposed the fix; the maintainer's [PR #1398](https://github.com/pytest-dev/pytest-xdist/pull/1398) follows it.
- [openFEC #6782](https://github.com/fecgov/openFEC/issues/6782): showed that the project's test-time nplusone check reports nothing on SQLAlchemy 2.0.
- [awesome-sqlalchemy #85](https://github.com/dahlia/awesome-sqlalchemy/pull/85), [mjhea0/awesome-flask #59](https://github.com/mjhea0/awesome-flask/pull/59), [humiaozuzu/awesome-flask #274](https://github.com/humiaozuzu/awesome-flask/issues/274): list submissions.

N+1 analyses in other projects' issues: [Galaxy](https://github.com/galaxyproject/galaxy/issues/23038), [Calibre-Web-Automated](https://github.com/crocodilestick/Calibre-Web-Automated/issues/1509), [open-wearables](https://github.com/the-momentum/open-wearables/issues/492), [AutoBot-AI](https://github.com/mrveiss/AutoBot-AI/issues/18118), [Automatos](https://github.com/AutomatosAI/automatos-ai/issues/1064).

Also a [Stack Overflow answer](https://stackoverflow.com/a/80009289) on mapping a PostgreSQL view without a primary key in the SQLAlchemy ORM.

## Contact

[Portfolio](https://maciejzielinski.dev/) · [LinkedIn](https://www.linkedin.com/in/maciej-zieli%C5%84ski-28669b3a4/) · zielinski.macio@gmail.com
