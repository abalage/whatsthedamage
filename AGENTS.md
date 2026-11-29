# Instructions for AI Agents

`whatsthedamage` processes bank transaction CSV exports, categorizes them using regular expressions or Machine Learning models, applies statistical analysis and allows the user to interact with it from a web browser. 

User harness skills are located in `.vibe` directory.

## Quick Start Guide

## User Interactions
- Ask questions if unsure about implementation details or design choices
- Answer in the same language as the question
- Use English for generated content (code, comments, documentation)
- Do not create summary Markdown files unless it is explicitly asked for.
- Local terminal uses ZSH and not BASH.
- Temporary director should stay in the scope of the workspace.
- Branch from `main` as `feature/<name>` and use Conventional Commits.
- Stage changes for review. Don't commit to `main` or push without being asked.
- Never delete untracked local files which were not created by the agent.

## Project Overview
- **Git**: monorepository.
- **Decoupled architecture**: Backend and frontend are independent, communicating via REST API v2
- **Backend**: 
  - Python (Flask) located in `src/whatsthedamage/` - API-only, no server-side templates
  - Dependency managemer is `pip`, deps are in `pyproject.toml`, use `make compile-deps` to generate requirements.txt files
- **Frontend**:
  - Vue SPA with TypeScript, located in `frontend/` at project root
  - Dependency manager is `npm`, deps are in `frontend/package.json`
- **Interfaces**: CLI, REST API v2, and independent Frontend SPA
- **Persistence**: Relational database via SQLAlchemy (default SQLite, configurable via `WHATSTHEDAMAGE_DATABASE_URI`), schema managed by Alembic migrations in `migrations/`
- **Authentication**: User accounts with Argon2 password hashing, DB-backed sessions, CSRF protection, and rate limiting; all transaction data is scoped to the authenticated user

## Architecture

- General architecture patterns @docs/architecture-patterns.md
- Frontend architecture @docs/frontend-architecture.md

## Development Workflows

### Build & Run
```bash
# Bootstraps Full stack (backend + frontend in development mode)
make dev       # Set up development environment (Python venv + npm dependencies)

# Backend only
make backend   # Start Flask development server
# Production: use gunicorn (see gunicorn_conf.py)

# Frontend only
make frontend  # Start Vite development server
```

### Post-Development Verification, Testing Workflow
After completing any development work, **you MUST run all quality checks and fix all reported errors before considering the task complete**. Do not stop until all errors are resolved.

- For testing backend invoke skill `backend-testing`.
- For testing frontend invoke skill `frontend-testing`.
- For testing full stack invoke wrapper command `make test`.

## Coding Guidelines

### Python
- **Docstrings**: Write Google-style docstrings for every public function and method.

### Documentation

- **Update**: README.md and `docs/` for new features or after making significant changes
- **Localization**: Use `make lang` to extract translatable texts. Translation is done manually by developer. (English, Hungarian)

## Security Considerations

- **User Isolation**: All transaction/result/correction queries must be scoped to the authenticated user (via repositories); protect state-changing endpoints with `require_authentication` / `require_auth_and_csrf` decorators
- **CSRF**: State-changing API requests require a CSRF token; fetch it via the auth store / `GET /api/v2/auth/csrf-token`
- **Rate Limiting**: Sensitive endpoints (login, register, reset) use RateLimitService; keep new auth endpoints rate-limited
- **CORS**: Cross-Origin Resource Sharing enabled for frontend-backend communication; development CORS for `http://localhost:3000` and `http://127.0.0.1:3000`; production configurable via Flask-CORS