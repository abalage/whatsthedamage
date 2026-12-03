# Changelog

## [1.0.0-rc2] - 2026-12-03

### Features

- Category Month Transactions view also provides edit capability (#131)
- Introduce personas, user stories (#134)
- Allow logged-in users to regenerate their recovery code (#139) (#144)
- *(frontend)* Public landing page for unauthenticated users (#137) (#145)
- *(frontend)* Language switcher on auth pages (#140) (#146)
- Two-phase registration gated by recovery-code confirmation (UX-A2) (#147)
- *(frontend)* Drop all themes except the default Baltic Blue (#149) (#150)
- GDPR compliance improvements (#130))
- Architecture alignment (#154)

### Bug Fixes

- Add logging to catch-all exceptions, needs proper fix
- Use absolute urls for gitlab issues
- *(frontend)* Render auth pages without app chrome to eliminate vertical scrollbar (#135) (#141)
- Reduce container-fluid padding from 20px to 5px (#142)
- *(frontend)* Compact recovery-code screen on desktop viewports (#138) (#143)
- Backend quality gates pass (#152)
- Frontend quality gates (#153)

### Miscellaneous Tasks

- Refactor user support (#132)
- Refactor frontend (#133)
- Rename stories to epics to make it trivial
- Update stories with github issues
- Update issue links
- *(packaging)* Merge web deps into base requirements and retire PyPI publishing (#155)
- Improve agent harness (#151)
- API docs consolidation (#157)
- Update Readme accuracy (#156)

## [1.0.0-rc1] - 2026-10-07

User persistence and authentication release. Processing results and transactions are now stored per user in a relational database instead of the cache-only session flow.

### BREAKING CHANGES
- **Two-Phase Registration**: `POST /api/v2/auth/register` no longer creates an account or a session; it creates a pending registration and returns `{ pending_token, recovery_code, expires_at }` without setting cookies. The account is committed only by the new `POST /api/v2/auth/register/confirm`, which requires the recovery code to be echoed back and sets the session/CSRF cookies on success. Pending registrations expire after 30 minutes (`WHATSTHEDAMAGE_REGISTRATION_PENDING_TTL_SECONDS`) and are purged by the retention job, so abandoned registrations never become committed accounts.
- **Authentication Required**: All transaction, processing result, and correction endpoints now require an authenticated user; data is scoped per user account (ad3488c).
- **New Date Protocol**: Transaction dates are stored as datetime values and months are addressed as `YYYY-MM` in API contracts and drilldown keys (9836ac7).
- **API Restructuring**: `POST /api/v2/process` renamed to `POST /api/v2/processing-results`; results endpoints moved under `/api/v2/processing-results` (9836ac7).
- **Drilldown Endpoint Removal**: Removed the per-processing-result drilldown endpoints; replaced by `GET /api/v2/transactions/aggregate` with grouping by category, month, and account (c08fc1c).
- **Optional result_id**: `result_id` is optional across transaction views; when omitted, all of the user's transactions are shown (12a520d).
- **[web] Extra Removed**: The `[web]` optional-dependency extra is removed from `pyproject.toml`; Flask and all web dependencies (flask, flask-cors, Flask-Caching, gunicorn, werkzeug, SQLAlchemy, argon2-cffi, itsdangerous, alembic) are now base dependencies. A single `pip install .` installs both the CLI and the web stack; `pip install whatsthedamage[web]` no longer resolves.
- **PyPI Publishing Retired**: The package is no longer published to PyPI; the Docker image (ghcr.io) and the source repository are the only distribution channels. CI still builds, tests, and Sigstore-signs the distributions into GitHub Releases, but no job uploads to PyPI; the existing PyPI project page is left stale.

### Added
- **Public Landing Page**: New `/landing` page for unauthenticated visitors with the trust message (self-hosted, no telemetry, data never leaves your machine), a feature slideshow (message + screenshot slides, auto-advance with manual controls and `prefers-reduced-motion` support), an on-page language switcher, and Login/Register buttons; unauthenticated access to protected routes now redirects there with `?redirect=<fullPath>` preserved through the auth flow (#137).
- **User Management**: Registration, login, logout, and password reset endpoints under `/api/v2/auth` (ad3488c, 7d568d6).
- **Password Recovery**: One-time recovery codes for password reset, with frontend flow to display and redeem them (7d568d6).
- **Security Services**: Argon2 password hashing (argon2-cffi), DB-backed sessions with hashed tokens, CSRF token protection, and per-endpoint rate limiting (ad3488c).
- **Database Persistence**: SQLAlchemy 2.0 ORM with Alembic migrations for users, sessions, transactions, processing results, corrections, and shared corrections; configurable via `WHATSTHEDAMAGE_DATABASE_URI` (default SQLite) (ad3488c, 9836ac7).
- **Repository Pattern**: Dedicated data access layer in `models/repositories/` with a generic base repository; services no longer issue queries directly (ad3488c).
- **Transaction CRUD**: Full REST endpoints for transactions with filtering, sorting, and limit/offset pagination (9836ac7, e1c5598).
- **Transaction Corrections**: Users can correct transaction metadata and share corrections; full CRUD under `/api/v2/corrections` (9836ac7).
- **CSV Profiles**: Bank-format profiles served via `/api/v2/csv-profiles` endpoints (9836ac7).
- **Pagination Support**: Frontend fetches large datasets in 2,000-row pages, capped at 50,000 rows with a visible truncation warning (e1c5598).
- **Frontend Authentication**: Login, Register, and ForgotPassword pages, auth Pinia store, router guards with `requiresAuth`/`requiresGuest` meta, and a login/logout menu in the layout (ad3488c, 7d568d6, 44a3b5d).
- **Import Page**: Dedicated `/import` page for the CSV import flow (9836ac7).
- **Inline Transaction Editing**: Merchant, category, and notice fields are editable on the transactions page; corrections are persisted per user account (27dbef9).
- **Transaction Set Ranges**: Processing results expose the date ranges their transactions are made from (019be76).
- **Correction Auto-Apply**: Merchant rules (case-insensitive exact match on `original_partner`) are applied automatically to future imports; rule-mode corrections upsert the merchant rule while exception-mode corrections apply to the edited transaction only (d552cde).
- **Undo Corrections**: Transactions can be filtered to corrected ones and their corrections undone from the UI (a9957a0).
- **Correction Sharing Opt-in**: Settings page with an opt-in toggle (default off) for sharing corrections; shared corrections are anonymized (SHA-256 hashed partner names, no user or raw transaction data) and retained permanently; the opt-in can be revoked anytime (45f98f5).
- **API Security**: Blueprint-level authentication middleware on all `/api/v2/*` endpoints with an explicit public allowlist, security headers on every response (CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy, `Cache-Control: no-store`), extended rate limiting (registration, general per-IP API, and heavy upload/statistics buckets), and configurable CORS origins (ec61b0c).
- **Data Retention and Account Deletion**: `DELETE /api/v2/auth/account` schedules account deletion with password confirmation (7-day grace period, configurable via `WHATSTHEDAMAGE_ACCOUNT_DELETION_GRACE_DAYS`; logging in cancels it); a retention job (`flask --app whatsthedamage.app retention-purge`, run periodically e.g. via cron) permanently deletes accounts past their grace period and the accounts of users inactive for 6 months (configurable via `WHATSTHEDAMAGE_RETENTION_INACTIVITY_DAYS`) together with all their data; anonymized shared corrections are retained permanently. Settings page gained a delete-account section; retention policy published in `docs/retention-policy.md`.

### Changed
- **Shared Corrections Schema**: Dropped the unused `shared_corrections.corrected_notice` column (notices are never shared; merchant names and categories only) via Alembic migration 008, which also adds `users.scheduled_deletion_at`.
- **Legal and Privacy Pages**: The data processing/retention sections now reflect the per-user persistence, the 6-month inactivity purge, account deletion with grace period, and the permanent retention of anonymized shared corrections, and link to the published retention policy.
- **Currency as Account Metadata**: Currency belongs to account metadata; summaries show raw numbers (4524be9).
- **OpenAPI Schema**: Regenerated `/api/v2/openapi.json` to match the current API: documents the auth, processing-results, transaction, aggregate, and correction endpoints with cookie security and request/response schemas; removed the deleted `/results/...` drilldown paths and stale response models; added route-coverage tests that fail when a registered v2 route or method is missing from the schema.
- **API Documentation**: Rewrote `API.md` to match the current API: authentication endpoints with session/CSRF usage, processing-results, transaction CRUD with pagination filters, aggregation, corrections, and the optional `result_id`; removed the deleted drilldown endpoints and `cache_ttl`; updated the error format and security considerations (bd3eec2).
- **README**: Updated user-facing highlights: user accounts with recovery-code password reset, per-user transaction persistence with import deduplication, corrections applied to future imports, database requirements for web/API deployments (SQLite default, `WHATSTHEDAMAGE_DATABASE_URI`, Docker volume note), and the new recovery-code limitation replacing the removed "no authentication" limitation.
- **Documentation**: Updated ARCHITECTURE.md and AGENTS.md to reflect user persistence, authentication, the repository layer, new endpoints, and the removal of DataTables/jQuery references (bd3eec2).
- **Atomic Import**: CSV import is atomic via a unit-of-work pattern over the repositories, with performance improvements (2a4ccf8).
- **Categories Page**: Performance improvements to the categories page UI (076ceda).
- **Frontend Engines**: Relaxed `frontend/package.json` `engines` to `node >=24` and `npm >=10` to match the documented toolchain (previously `node ^26`, no npm entry).

### Removed
- **API Documentation Consolidation**: Retired `API.md` (repo root) and `docs/api-style-guide.md` — both had drifted from the live API (nonexistent `/api/v2/process` route, nonexistent `models/api_responses.py` module, superseded error formats and removed drilldown endpoints). The OpenAPI 3.0.3 specification at `GET /api/v2/openapi.json` (generated from `src/whatsthedamage/api/v2/schema.py`) is now the single point of truth for endpoints and schemas; `docs/api-first-architecture.md` (v4) is the human-facing architecture and conventions companion and absorbed the style guide's still-valid conventions. README and ARCHITECTURE.md pointers updated accordingly.

### Fixed
- **Drilldowns**: Restored drilldown functionalities against the new transaction store (c08fc1c).
- **Cell Highlights**: Restored the cell highlight feature (ebafbf0).
- **Dead Code**: Removed dead code and adjusted result_id handling (e276727, ee8adf1).
- **Category Filter Dropdown**: Fixed the category dropdown filter on the transactions page; filtering by category now matches the server-side category ids, including an explicit uncategorized option (2615869).
- **npm Lock File**: Regenerated `frontend/package-lock.json` with npm 11.19 to include the `@emnapi/core` and `@emnapi/runtime` peer dependencies of `@napi-rs/wasm-runtime`, fixing `npm ci` failures on Node 24.x in CI (02484aa).

## [0.99.0] - 2026-07-27

### BREAKING CHANGES
- **Backend Localization Removal**: Removed localization support from backend (#114). Localization is now handled exclusively on the frontend.
- **Category ID Handling**: Transaction category handling now uses 'id' attribute instead of 'name' to avoid localization issues (#113).
- **DataTables Migration**: Dropped DataTables library and migrated to Vue native data table solution (#111). This affects all frontend data table rendering and functionality.
- **API Interfaces Cleanup**: Reorganized and standardized API response models, removed ProcessApiResponse, standardized on DetailedResponse (#112).
- **Data Model Simplification**: Simplified data model boundaries by removing duplicated models related to Account (#116).

### Added
- **Theme Switcher**: Added theme switcher functionality with support for multiple color themes (#122).
- **Bootstrap 5 Color Themes**: Added 6 new Bootstrap 5 based color themes (malachite, lime-cream, baltic-blue, tiger-flame, powder-blush, royal-orchid) with semantic colors, chart palettes, and accessibility compliance (#124).
- **Cost of Living Analysis**: Added comprehensive 'Cost of Living' calculator feature with Chart.js visualization (#110).
- **Pivot Table Generalization**: Generalized cost of living feature into a reusable pivot table component with stacked bar charts, multi-selection, and data caching (#118).
- **Frontend Charts**: Added PieChart for monthly category distribution and bar charts to selected drilldown pages (#125).
- **Vue Native Components**: Migrated to prefer native Vue components over wrapper libraries (#123).
- **UI Layout Rework**: Reconciled UI layout for better consistency and usability (#115).

### Changed
- **Frontend Info Extension**: Updated version info on frontend, improved language change rendering, added darker colors for contrast, removed misleading UI elements (#125).
- **Category ID Mapping**: Fixed mapped category ID usage in API requests and corrected breadcrumb strings (#119).
- **Component Reusability**: Improved code reusability across frontend components (#120).
- **Card Component**: Unslopified card component usage and updated related tests (#117).

### Fixed
- **Pivot Table Sorting**: Enabled sorting on all PivotTable columns by storing primitive numeric values instead of objects (#65d3588).
- **Column Ordering**: Fixed ordering by columns in pivot tables and added summary/average calculations (#8262919).
- **Currency Handling**: Fixed issue where transactions without currency now loop through transactions until one with currency is found (#121).
- **Pagination**: Restored pagination functionality for data tables (#3d03aab).
- **Progress Bar**: Restored progress bar display on form loading (#a8d0708).
- **Imports**: Fixed import statements to satisfy SonarQube analysis (#bdf2431).
- **ML Documentation**: Fixed URL for ML documentation (#9096d40).
- **Translations**: Fixed various translation issues and corrected translation-related bugs (#e4c499f, #6a1b939).
- **Linting**: Fixed linting errors across the codebase (#5886acf).
- **Dead Code**: Removed dead and unused code (#7d533b6).

## 0.30 - 2026-05-XX

This is a big upgrade which decouples the frontend from Flask + jinja2 to Vue3.

### BREAKING CHANGES
- **Frontend decoupling** from server-side rendered jinja2 templates to Vue3 based SPA.
- **API Response Standardization**: All API v2 endpoints now return strongly-typed Pydantic models instead of inconsistent dict structures.
- **Contracts**: Introduce standardized contracts
- **API**: most of the code which were required by Flask to render contenst on server-side is now deleted.

### Added
- **API Response DTOs**: New `src/whatsthedamage/models/api_responses.py` module containing Pydantic models for all API v2 endpoints:
- **Frontend Type Definitions**: Complete rewrite of `frontend/src/types/api.ts` with:
- **API Documentation**: Updated and expanded documentation:
  - `docs/api-first-architecture.md` - Per-endpoint response format table, error format documentation, standard response envelope examples
  - `docs/api-style-guide.md` - New comprehensive style guide for API development
  - `ARCHITECTURE.md` - New REST API v2 section documenting the contract standardization
- **Integration tests for cell highlighting**: Increase stability.

### Changed
- **Frontend API Client**: Updated `frontend/src/js/api.ts`.
- **Documentation**: Updated `docs/api-first-architecture.md`.
- **Dependency upgrades**: updated frontend libraries.

### Known issues:
- **Localization is broken**: Current solution does not use gettext at all. It's an AI slop. Will be fixed in next release.
- **Lack of reproducible dependencies**: Makefile inconsistently invokes 'npm install' which frequently overwrites packages.json.
- **Docker Install**: Existing image does not work anymore. Needs significant changes to support running frontend separately.

## [0.20.0] - 2026-03-26

### BREAKING CHANGES
- **ML Architecture**: Complete refactoring of machine learning module with proper OOP design and service layer pattern.
- **ML CLI**: The `ml_util.py` has been renamed to `ml_cli.py` and got extended with train/predict/metrics subcommands and comprehensive options.

### Added
- **Logging**: introduce Python logger to standardize logging.
- **ML Configuration**: New `MLConfig` class with Pydantic validation for centralized ML configuration management.
- **ML Services**: New `MLService`, `SmoteService`, and `TextCorrectionService` for business logic orchestration.
- **ML Features**: Confidence calibration, SMOTE support, multi-CPU training, and confidence threshold for categorization.
- **ML Metrics**: Enhanced `Metrics` class with detailed analysis including confusion matrix, confidence analysis, and merchant error analysis.

### Changed
- **ML Model**: New model version built on more data. The model's features have been also reviwed and optimized to improve its accuracy.
- **ML Training**: Training now automatically splits data, validates class distribution, and exports test data for metrics validation.
- **ML Configuration**: Moved from hardcoded values to centralized `MLConfig` with sensible defaults and validation.
- **ML Text Processing**: Integrated `TextCorrectionService` for consistent partner field cleaning between training and inference. Regexp engine also uses it.
- **ML Performance**: Added parallel processing support with configurable `n_jobs` parameter.

### Fixed
- **ML Data Leakage**: Training now always splits data to prevent data leakage and overfitting.
- **ML Model Saving**: Fixed model saving paths and added automatic test data export.
- **ML Error Handling**: Improved error handling and logging throughout ML pipeline.

## [0.10.0] - 2026-01-03

### BREAKING CHANGES
- **Removed deprecated API v1** (`/api/v1/process`). All users must migrate to v2 (`/api/v2/process`).
- **Removed `ProcessingService.process_summary()`** - Use `process_with_details()` instead.
- **Removed `RowSummarizer` class** - Replaced with inline sum calculations in v2 pipeline.
- **Removed `SummaryResponse` and `SummaryMetadata` models** - Use `DetailedResponse` for v2 API.
- **Removed `ResponseBuilderService.build_api_summary_response()`** - Use `build_api_detailed_response()`.
- **Removed `/download` web route** - CSV export now handled client-side via DataTables.
- **Removed `no_currency_format` parameter** - Currency formatting no longer applied to DataFrame outputs.
- **Removed `DataFormattingService.prepare_summary_table_data()`** - Unused v1 method with currency formatting.
- **Removed `DataFormattingService.prepare_datatables_summary_table_data()`** - Unused wrapper method.

### Removed
- API v1 endpoints and all related code
- Old summary-based data models (`SummaryResponse`, `SummaryMetadata`, `SummaryData`)
- Deprecated processing methods (`process_summary()`, `process_rows()`, `process()`)
- v1 web templates (`v1_results.html`) and routes (`/download`)
- v1 test files and mocking (API v1 tests, summary processing tests)
- Unused data formatting methods (`prepare_summary_table_data()`, `prepare_datatables_summary_table_data()`)
- Currency formatting from DataFrame output methods (HTML, CSV, String)
- RowSummarizer references from architecture documentation

### Changed
- **Web interface**: Now uses v2 processing exclusively with DataTables export functionality
- **Data formatting**: Removed automatic currency formatting from all DataFrame outputs (raw numeric values only)
- **Documentation**: Updated ARCHITECTURE.md and copilot-instructions.md to reflect v2-only architecture
- **Test suite**: Cleaned up to remove v1-specific tests, updated formatting tests to expect raw numbers

## [0.9.0]

Last version to support v1 API and old summary based methods (depending on DataFrames).

### Added
- **Feature**: Add multi-account support. Each account will be a separate entity. Currency is now belongs to the account's metadata.
- **Feature**: Further improve Service Layer contents.
- **Feature**: Add v2 view layer functions (`print_categorized_rows_v2()`, `print_training_data_v2()`) for multi-account verbose/training_data output.
- **Feature**: Add `skip_details` parameter to `DataTablesResponseBuilder` for performance optimization in summary-only workflows.

### Changed
- **Break**: CLI now uses v2 processing pipeline via `process_with_details()` for consistency with multi-account support.
- **Break**: Web summary route (`/process`) migrated to `process_with_details()`.
- **Break**: CsvRow objects now have 'account' metadata.
- **Refactor**: `process_rows_v2()` now handles verbose/training_data flags directly (no CLI bypass needed).
- **Refactor**: Remove unnecessary HTML parsing.
- **Refactor**: `SessionService` now uses dependency injection pattern like other services instead of direct instantiation.
- **Performance**: Optimize CSV processing by caching parsed rows in `CSVProcessor._rows` to avoid re-reading files.
- **Performance**: Skip building `DetailRow` objects when only summary data is needed (e.g., CLI, web summary, API v1).
- **Performance**: Significally reduce the amount of data stored in session storage.
- **Chore**: Unify canonical data format (DataTablesResponse) across all clients like CLI, API and Web.
- **Chore**: Unify DataFormattingService to support both panda's DataFrames and DataTablesResponse formats.
- **Chore**: Unify data flow: `Processing → Enhanced Data → Formatting → Output`
- **Chore**: Update tests to mock `_rows` attribute for improved test isolation.
- **Docs**: Fix reStructuredText formatting in docstrings for Sphinx compatibility.

### Deprecated
- **API v1** (`/api/v1/process`): Deprecated in favor of API v2. Will be removed in v0.10.0.
- **ProcessingService.process_summary()**: Use `process_with_details()` instead. Will be removed in v0.10.0.
- **RowsProcessor.process_rows()**: Use `process_rows_v2()` instead. Will be removed in v0.10.0.
- **CSVProcessor.process()**: Use `process_v2()` instead. Will be removed in v0.10.0.

### Bugs
- process_v1() is broken because multi-account support was intentionally not added. Upgrade to latest version or use "Use Machine Learning model for categorization" checkbox before submitting your CSV.

## [0.8.0] - 2025-12-19

Major architectural changes thanks to introducing Service Layer pattern.

API v1 is for backward compatibility, while API v2 is moving ahead with new features.

### Added
- **Feature**: Add service layer with FileUploadService, SessionService, ConfigurationService, ResponseBuilderService, ValidationService, and DataFormattingService.
- **Feature**: Add calculator pattern for extensibility.
- **Feature**: Add OpenAPI specs and implement v1/v2 API endpoints.
- **Feature**: Add API request/response models for structured processing.
- **Feature**: Add DataTable to visualize results with sorting capability.
- **Feature**: Add 'Total Spendings' to CLI output.
- **Feature**: Add markdowns for Copilot Agent.
- **Feature**: Add separate `ruff` and `mypy` Makefile shortcuts.
- **Tests**: Add unit tests for ProcessingService and API.

### Changed
- **Break**: Use dependency injection for processing_service.
- **Refactor**: Refactor routes to clean up responsibilities.
- **Refactor**: Refactor ValidationService to remove web dependency from CLI.
- **Refactor**: Update CLI to call service layer directly.
- **Chore**: Python-magic is now base requirement.
- **Chore**: Remove export endpoint from v2 API.
- **Chore**: Fix CLI separation of concerns.
- **Chore**: Move view functions.
- **Chore**: Remove explicit bank vendor mentions and generalize documentation.
- **Chore**: Add missing type hints and remove unused imports.
- **Chore**: Strings should be translatable.
- **Chore**: Do not track prompt files.
- **Docs**: Update API documentation and Sphinx docs.

### Fixed
- **Tests**: Don't break when HTML structure changes.

## [0.7.1] - 2025-10-07
### Added
- **Feature**: Add Docker support for easier deployment.
- **Feature**: Add basic `/health` endpoint.
- **Feature**: Add Makefile support for streamlined development workflow.
- **Feature**: Add sphinx autodoc for generating API Reference documentation.

### Changed
- **Tests**: Migrate from flake8 to ruff for linting.
- **Tests**: Fix errors reported by mypy.
- **Docker**: Use consistent version logic for Docker tags.
- **Docker**: Update Dockerfile for improved compatibility.

## [0.7.0] - 2025-09-18
### Changed
- **Feature**: (experimental) Add a self-developed Machine Learning (ML) algorithm to categorize transacions instead of regular expressions. See `ml_util.py` or `--ml` CLI argument.
- **Feature**: Export processed data in a format suitable for ML model training
- **Feature**: Add scikit-learn dependency
- **Feature**: Add new categories 'Insurance' and 'Sports Recreation'
- **Tests**: Upgrade tox environment from python3.11 to python3.13
- **Break**: Month names are no longer static but dynamically calculated. Side effect is that in the report the ordering of months is reversed.
- **Fix:**: Override empty 'type' attributes which might coming from card reservations. Increases accuracy of the ML model.

## [0.6.3] - 2025-07-01
### Changed
- **Feature**: Add localiztion to Flask frontend by using gettext for dynamic texts. Static files are served as-is.

## [0.6.2] - 2025-05-18
### Changed
- **Fix**: always categorize first by using type attribute

## [0.6.1] - 2025-05-15
### Changed
- **Chore**: update README to reflect changes since 0.4.0

## [0.6.0] - 2025-05-15
### Changed
- **Break**: Add `AppContext` to reduce coupling between config objects and application logic.
- **Break**: Move utility functions and classes into a dedicated `utils` directory.
- **Break**: Remove locale-based formatting; now rely on the value of the currency for formatting.
- **Break**: Switch configuration storage from JSON to YAML format.
- **Break**: Update config format and follow up changes in the web component.
- **Feature**: Add localization support with English and Hungarian languages.
- **Feature**: Localize datasets returned by the program.
- **Chore**: Remove `Optional` type hints and raise exceptions instead for missing values.
- **Fix**: Define missing variable in constructor.
- **Other**: Add initial gettext support for improved localization.
- **Other**: Rework enricher pattern sets for better maintainability.

## [0.5.0] - 2025-03-25
### Changed
- **Break**: Reorganize project layout to better fit MVC architecture
- **Feature**: Migrate web interface (Flask) to use a single repository
- **Chore**: Harmonize API calls between CLI and Web app

## [0.4.0] - 2025-03-18
### Changed
- **Chore**: Standardize data objects and get rid of ambiguous config settings in order to accommodate almost any type of CSVs.
- **Chore**: Improve code quality by using best practices like encapsulation, single responsibility, signaling private methods and attributes, etc.
- **Chore**: Attempts to generalize and share test dependencies like CsvRow fixtures among test cases
- **Chore**: Performance optimization to RowEnrichment class.
- **Break**: Renaming CsvFileReader to CsvFileHandler to avoid confusion about recently added write() method
- **Break**: Config file format has changed to reflect data object standardization

## [0.3.0] - 2025-02-05
### Added
- **Feature**: Single source version number. (commit: c2f1286)
- **Break**: Use unmatched positive amounts as deposits. (commit: 2087d6)
- **Fix**: Use proper access methods. (commit: 86cdf39)
- **Tests**: Fix flake8 and mypy regressions. (commit: 398f8df)
- **Break**: Different format is returned depending on caller. (commit: c276ddd)
- **Break**: `RowsProcessor` should use setters instead of accessing the config object. (commit: eec7448)
- **Break**: Use config models to enforce format and types. (commit: 27077da)
- **Break**: CLI should act as a CLI 'client' to the main module. (commit: 16cbd0e)

## [0.2.2] - 2025-01-26
### Changed
- **Break**: Different format is returned depending on caller. (commit: c276ddd)
- **Break**: `RowsProcessor` should use setters instead of accessing the config object. (commit: eec7448)
- **Break**: Use config models to enforce format and types. (commit: 27077da)
- **Break**: CLI should act as a CLI 'client' to the main module. (commit: 16cbd0e)
- **Fix**: Use proper access methods. (commit: 86cdf39)
- **Tests**: Fix flake8 and mypy regressions. (commit: 398f8df)

### Added
- **Test**: Add coverage report. (commit: 8a675eb)
- **Test**: Add tests for `rows_processor`. (commit: 112e232)
- **Test**: Add type hinting and documentation. (commit: 8c58fbc)

### Changed
- **Chore**: Improve error handling. (commit: ee6c302)
- **Break**: Encapsulate rows processing into a class method. (commit: c47f6dd)
- **Break**: Move data frame formatting into its own class. (commit: bf1d391)

## [0.2.1] - 2025-01-21
### Changed
- **Chore**: Minor version update to 0.2.1. (commit: c271eae)

## [0.2.0] - 2025-01-21
### Added
- **Feature**: Introduced filtering by category for troubleshooting. (commit: 3baa0a5)
- **CI/CD**: Added workflow for release lifecycle. Removes python-tox.yml. (commit: 5eeec65)

### Changed
- **Chore**: Increased version to 0.2.0. (commit: 8b0ee39)
- **Chore**: Improved code readability. (commit: 724a6e7)
- **Chore**: Updated Python classifiers. (commit: 3f878a1)
- **Test**: Reduced line length to fit within 200 characters. (commit: 383f625)
- **Test**: Removed unused `find_packages`. (commit: cd1595d)

### Added
- **CI**: Created `python-tox.yml` to use GitLab Workflow for running the test matrix. (commit: 62e998c)

## [0.1.0] - 2024-12-11
### Added
- **Feature**: Initial commit. (commit: e975eb4)
