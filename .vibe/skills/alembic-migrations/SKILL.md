---
name: alembic-migrations
description: Load this skill whenever SQLAlchemy models in src/whatsthedamage/models/database/ change or the database schema needs a migration in this repo. Covers the Alembic workflow: autogenerate, the NNN sequential revision naming convention, SQLite-safe batch_alter_table usage, applying with `alembic upgrade head`, and verifying. Also applies when reviewing or fixing files in migrations/versions/.
---

# Alembic Migrations (whatsthedamage)

## Setup facts

- Alembic 1.13.2. Config is the repo-root `alembic.ini` with `script_location = migrations`.
- Database URL comes from the `WHATSTHEDAMAGE_DATABASE_URI` environment variable (default `sqlite:///app.db`); `migrations/env.py` reads it. Point it at a scratch database when you want to test a migration against disposable data.
- `migrations/env.py` imports every model from `src/whatsthedamage/models/database/` and sets `target_metadata = Base.metadata`. When you add a new model module, import it there too, or autogenerate will not see it.
- Always run alembic from the repo root with the virtualenv active: `source .venv/bin/activate`.
- The app does NOT run migrations at startup; schema changes are applied manually via the CLI.
- Tests do NOT use Alembic: `tests/conftest.py` builds the schema with `Base.metadata.create_all` on in-memory SQLite. Do not rely on migrations for test setup.

## Workflow after changing a SQLAlchemy model

1. Edit the model(s) in `src/whatsthedamage/models/database/`.
2. Generate a draft: `alembic revision --autogenerate -m "short description"`
3. Renumber and rename. Autogenerate emits a random hex revision id and a hashed filename; this repo instead uses zero-padded sequential numbers. Rename the new file in `migrations/versions/` to `NNN_<slug>.py` (existing: `001`..`011`, so use the next free number), set `revision = 'NNN'`, and set `down_revision` to the current head revision.
4. Review and hand-edit the generated `upgrade()` and `downgrade()`. Autogenerate misses table/column renames, some server defaults, and SQLite-incompatible operations. Keep both directions implemented and symmetric — never ship an empty or `pass` downgrade.
5. Apply: `alembic upgrade head`
6. Verify: `alembic current` shows the new head, `alembic heads` shows exactly one head, then run `pytest`, `tox -e lint`, and `tox -e type`.

Useful read commands: `alembic history`, `alembic current`, `alembic heads`, `alembic downgrade -1` (one step back; never run destructive downgrades against the real `app.db` without a backup).

## File conventions (match the existing files in `migrations/versions/`)

- Module docstring: a short summary of the change, then `Revision ID: NNN`, `Revises: <previous>`, `Create Date: YYYY-MM-DD HH:MM:SS.ffffff`.
- Imports: `from typing import Sequence, Union`, `from alembic import op`, `import sqlalchemy as sa`, then the revision identifier block with `branch_labels = None` and `depends_on = None`.
- `upgrade()` and `downgrade()` each get a one-line docstring.
- Name indexes and constraints explicitly: `op.f('ix_<table>_<column>')`, `op.f('pk_<table>')`, `op.f('fk_<table>_<col>_<ref>')` (see `009_...`), or plain strings; index names follow `ix_<table>_<column>`.

## SQLite gotchas (the default database is SQLite)

- For dropping or altering columns and for several constraint changes, use `with op.batch_alter_table('table') as batch_op:` (see `010_...` and `011_...`). Plain `op.add_column` is fine for adding columns (see `008_...`, `009_...`).
- For data migrations or conditional logic, inspect the live schema first: `inspector = sa.inspect(op.get_bind())`, then check `inspector.has_table(...)` / `[c['name'] for c in inspector.get_columns(...)]` (see `003_...`).
- `migrations/script.py.mako` contains a custom rename_table fixup; keep it intact if you ever edit the template.

## Rules

- Never edit an already-applied migration; write a new one instead.
- Keep the migration chain linear: one head, each new migration's `down_revision` points at the previous head.
- One logical change per migration file.