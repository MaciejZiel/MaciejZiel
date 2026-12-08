<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="./assets/hero-mobile.svg" />
    <img src="./assets/hero.svg" width="100%" alt="Departure board: Maciej Zieliński, Python backend developer in Warsaw, open to junior roles. Lines: pytest-queryguard, Undercut, Contrail, Reroute and Gravity Studio, each with its live status. A ticker scrolls through upstream fixes." />
  </picture>
</p>

I'm a junior Python backend developer and a fourth-year Computer Science student at PJATK in Warsaw. I write REST APIs, data pipelines and test tooling, and I host and run everything on this board myself.

**Looking for a junior backend / Python role or internship, in Warsaw or remote.**

<p align="center">
  <a href="https://maciejzielinski.dev/">Portfolio</a> ·
  <a href="https://www.linkedin.com/in/maciej-zieli%C5%84ski-28669b3a4/">LinkedIn</a> ·
  <a href="mailto:zielinski.macio@gmail.com">zielinski.macio@gmail.com</a> ·
  <a href="https://status.maciejzielinski.dev">System status</a>
</p>

<p align="center"><img src="./assets/banner-lines.svg" width="100%" alt="Lines: what I build and run" /></p>

<p align="center"><a href="https://github.com/MaciejZiel/pytest-queryguard"><img src="./assets/line-queryguard.svg" width="100%" alt="pytest-queryguard on the board: a test of pretix's organizer-level order list fails with an N+1, then passes after the fix with 25 queries for 50 orders instead of 367." /></a></p>

**pytest-queryguard** fails a test when it sends N+1 queries (a lazy load or the same statement once per row) and points to the line and the fix. It covers SQLAlchemy 2 (sync, async, FastAPI, Flask, Litestar) and Django, with query and route budgets, a missing-index check for PostgreSQL, SQLite and MySQL, a VS Code extension and a GitHub Action. Stable since 1.0.0 (November 2026), with 311 merged pull requests. The run above is real: pretix's test suite, fixed upstream in [pretix#6856](https://github.com/pretix/pretix/pull/6856).
[Source](https://github.com/MaciejZiel/pytest-queryguard) · [PyPI](https://pypi.org/project/pytest-queryguard/) · [Docs](https://maciejziel.github.io/pytest-queryguard/)

<p align="center"><a href="https://undercut.maciejzielinski.dev"><img src="./assets/line-undercut.svg" width="100%" alt="Undercut: F1 stats since 1950, race replay and predictions. Screenshot of the race weekend page." /></a></p>

**Undercut** has Formula 1 stats since 1950, race analysis and replay, and a podium prediction game. It's a Django modular monolith with a PostgreSQL transactional outbox and a Next.js frontend, self-hosted.
[Open the app](https://undercut.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/undercut)

<p align="center"><a href="https://contrail.maciejzielinski.dev"><img src="./assets/line-contrail.svg" width="100%" alt="Contrail: real-time flight tracker with a WebGL map. Screenshot of a flight panel over the map of Europe." /></a></p>

**Contrail** is a self-hosted real-time flight tracker with a WebGL map, a photo per aircraft, the full track and the route ahead.
[Open the app](https://contrail.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/contrail)

<p align="center"><a href="https://reroute.maciejzielinski.dev"><img src="./assets/line-reroute.svg" width="100%" alt="Reroute: Warsaw transit with delay prediction. Screenshot of a bus line on the map with its departures." /></a></p>

**Reroute** is a live Warsaw transit map with delays, plus a LightGBM model that predicts arrival delays (about 9% lower error than a persistence baseline on held-out data).
[Open the app](https://reroute.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/Reroute)

<p align="center"><a href="https://gravity.maciejzielinski.dev"><img src="./assets/line-gravity.svg" width="100%" alt="Gravity Studio: the Solar System with JPL orbits in Three.js. Screenshot of the inner Solar System." /></a></p>

**Gravity Studio** is an interactive Solar System viewer: a Pygame desktop app and a Three.js browser version, with orbital elements from JPL and textures from Solar System Scope.
[Open the app](https://gravity.maciejzielinski.dev) · [Source](https://github.com/MaciejZiel/gravity_studio)

Also on GitHub: [clip_to_text](https://github.com/MaciejZiel/clip_to_text), local video-to-text transcription with queued jobs and SRT export; [pgqueue](https://github.com/MaciejZiel/pgqueue), a background job queue on PostgreSQL (`SKIP LOCKED`, leases, retries); and [plan-bot](https://github.com/MaciejZiel/plan-bot), a Telegram and Discord bot for university timetables.

<p align="center"><img src="./assets/banner-upstream.svg" width="100%" alt="Arrivals: my fixes in other projects" /></p>

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="./assets/upstream-mobile.svg" />
    <img src="./assets/upstream.svg" width="100%" alt="Arrivals board of my upstream pull requests with their results and review status." />
  </picture>
</p>

Most of these came out of running pytest-queryguard on other projects' test suites. The board and the list below refresh every day.

<!-- upstream:start -->
**Merged**

- [sqladmin #1173](https://github.com/smithyhq/sqladmin/pull/1173): eager-loads relationships on dotted list columns, fixing a per-row lazy load (N+1) on the list page and in exports.
- [sqlalchemy-utils #838](https://github.com/kvesteri/sqlalchemy-utils/pull/838): fixed the Read the Docs build so autodoc can import the package.
- [awesome-litestar #23](https://github.com/litestar-org/awesome-litestar/pull/23): added pytest-queryguard to Developer Tools.
- [awesome-python-testing #135](https://github.com/cleder/awesome-python-testing/pull/135): added pytest-queryguard to the Tools list.

**In review**

- [pretix #6856](https://github.com/pretix/pretix/pull/6856): organizer-level order and invoice lists in the API ran one event query per row (50 orders: 367 → 25 queries).
- [django-guardian #1080](https://github.com/django-guardian/django-guardian/pull/1080): orphan permission cleanup looked up each object on its own (200 permissions: 202 → 3 queries).
- [wger #2630](https://github.com/wger-project/wger/pull/2630): ingredient overview loaded each image on its own (20 rows: 22 → 2 queries).
- [mlflow #28458](https://github.com/mlflow/mlflow/pull/28458): N+1 fix in the tracking store (`batch_get_trace_infos`: queries per trace → a constant number).
- [mealie #9173](https://github.com/mealie-recipes/mealie/pull/9173): reload the rows created by `create_many` in one query instead of one per row.
- [babybuddy #1207](https://github.com/babybuddy/babybuddy/pull/1207): load the child and tags of list entries with the page instead of per row.
- [sqladmin #1182](https://github.com/smithyhq/sqladmin/pull/1182): run sync-session queries in a worker thread instead of on the event loop.
- [sqladmin #1183](https://github.com/smithyhq/sqladmin/pull/1183): load form relations before `on_model_change` for sync sessions.
- [starlette-admin #970](https://github.com/jowilf/starlette-admin/pull/970): release the create/edit savepoint off the event loop for sync sessions.
- [starlette-admin #971](https://github.com/jowilf/starlette-admin/pull/971): read the primary key before commit so async create/edit don't fail with `MissingGreenlet`.
- [pytest #15164](https://github.com/pytest-dev/pytest/pull/15164): make `Pytester.syspathinsert()` affect subprocesses.
- [staged-recipes #35938](https://github.com/conda-forge/staged-recipes/pull/35938): a conda-forge package for pytest-queryguard.
- [awesome-sqlalchemy #85](https://github.com/dahlia/awesome-sqlalchemy/pull/85): added pytest-queryguard to the Testing section.
- [awesome-flask #59](https://github.com/mjhea0/awesome-flask/pull/59): added pytest-queryguard to Developer Tools > Testing.
<!-- upstream:end -->

<details>
  <summary>Issues, list entries and other notes</summary>

- [pytest-xdist #1397](https://github.com/pytest-dev/pytest-xdist/issues/1397): reported the `is_xdist_controller()` problem and proposed the fix, which the maintainer's [PR #1398](https://github.com/pytest-dev/pytest-xdist/pull/1398) follows.
- [openFEC #6782](https://github.com/fecgov/openFEC/issues/6782): showed that the project's test-time nplusone check reports nothing on SQLAlchemy 2.0.
- [humiaozuzu/awesome-flask #274](https://github.com/humiaozuzu/awesome-flask/issues/274): list submission.
- N+1 analyses in other projects' issues: [Galaxy](https://github.com/galaxyproject/galaxy/issues/23038), [Calibre-Web-Automated](https://github.com/crocodilestick/Calibre-Web-Automated/issues/1509), [open-wearables](https://github.com/the-momentum/open-wearables/issues/492), [AutoBot-AI](https://github.com/mrveiss/AutoBot-AI/issues/18118), [Automatos](https://github.com/AutomatosAI/automatos-ai/issues/1064).
- A [Stack Overflow answer](https://stackoverflow.com/a/80009289) on mapping a PostgreSQL view without a primary key in the SQLAlchemy ORM.

</details>

<p align="center"><img src="./assets/banner-end.svg" width="100%" alt="Terminus: thanks for riding" /></p>

<p align="center">
  <a href="https://maciejzielinski.dev/">Portfolio</a> ·
  <a href="https://www.linkedin.com/in/maciej-zieli%C5%84ski-28669b3a4/">LinkedIn</a> ·
  <a href="mailto:zielinski.macio@gmail.com">zielinski.macio@gmail.com</a><br />
  <sub>Boards are drawn by <a href="./tools/build.py">tools/build.py</a> and refreshed daily by GitHub Actions: app status, the latest PyPI release and the state of every pull request.</sub>
</p>
