# PaySure backend

FastAPI service, PostgreSQL schema and security tests. Requires Python 3.13 and PostgreSQL 18.4. Install through the committed `uv.lock`; provider integrations are optional extras and money is disabled by default.

See the repository README for setup and `docs/baseline.md` for migrations, tests, dependency policy and CI. Application code is packaged with setuptools; migrations remain deployment source files under `alembic/` and must be shipped with the repository release.
