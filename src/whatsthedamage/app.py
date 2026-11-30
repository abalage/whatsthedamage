"""Flask application factory and configuration for whatsthedamage."""

import os
import sys
from typing import cast

from flask import Flask
from flask_cors import CORS

from whatsthedamage.api.error_handlers import register_error_handlers
from whatsthedamage.api.v2.auth.endpoints import auth_bp
from whatsthedamage.api.v2.endpoints import v2_bp
from whatsthedamage.config.auth_config import get_auth_config
from whatsthedamage.config.database_config import Base, DatabaseConfig
from whatsthedamage.config.flask_config import FlaskAppConfig
from whatsthedamage.controllers.frontend_routes import frontend_bp
from whatsthedamage.controllers.routes import bp as main_bp
from whatsthedamage.services.service_container import ServiceContainer, create_service_container
from whatsthedamage.utils.logging import LoggerAdapter, configure_logging, get_logger


def _validate_secret_key() -> None:
    """Fail fast when serving under gunicorn without an explicit secret key.

    In multi-worker deployments (AD-12) the secret key must come from the
    WHATSTHEDAMAGE_SECRET_KEY environment variable: the os.urandom(24)
    fallback in AuthConfig generates a different key per worker process,
    so sessions are signed inconsistently across workers and invalidated
    on every restart. Gunicorn-served processes (workers and --preload
    arbiters alike) are detected from the process's own argv and loaded
    modules; single-process development boot keeps the random fallback
    unchanged.

    Raises:
        RuntimeError: When the process is serving under gunicorn and
            WHATSTHEDAMAGE_SECRET_KEY is unset, empty, or whitespace-only.
    """
    secret_key = os.getenv("WHATSTHEDAMAGE_SECRET_KEY", "")
    if ("gunicorn" in sys.argv[0] or "gunicorn" in sys.modules) and not secret_key.strip():
        raise RuntimeError(
            "WHATSTHEDAMAGE_SECRET_KEY is not set: the in-code random "
            "fallback is development-only (AD-12). Set "
            "WHATSTHEDAMAGE_SECRET_KEY to a stable secret for "
            "multi-worker gunicorn deployments."
        )


def _configure_logging() -> None:
    """Configure application logging."""
    configure_logging(log_level="INFO", log_output="stdout", log_format="text")


def _create_flask_app() -> Flask:
    """Create and return a Flask application instance.

    Templating is deliberately disabled (template_folder=None): the
    backend serves no HTML (AD-1). UI capabilities are v2 API endpoints
    plus the SPA build served by the frontend_routes catch-all from the
    static_folder, never server-rendered views.
    """
    return Flask(__name__, template_folder=None, static_folder="view/static")


def _configure_flask_app(app: Flask, config_class: FlaskAppConfig | None = None) -> None:
    """Load Flask application configuration."""
    app.config.from_object(FlaskAppConfig)
    if config_class:
        app.config.from_object(config_class)


def _configure_cors(app: Flask) -> None:
    """Configure CORS for API endpoints.

    Allowed origins are read from the CORS_ORIGINS config, which
    defaults to the Vite dev server and can be overridden via the
    WHATSTHEDAMAGE_CORS_ORIGINS environment variable.

    Args:
        app: Flask application.
    """
    origins = app.config.get("CORS_ORIGINS", ["http://localhost:3000", "http://127.0.0.1:3000"])
    CORS(app, resources={r"/api/*": {"origins": origins, "supports_credentials": True}})


def _load_external_config(app: Flask) -> None:
    """Load external configuration file if it exists."""
    config_file = "config.py"
    if os.path.exists(config_file):
        app.config.from_pyfile(config_file)


def _ensure_upload_folder(app: Flask) -> None:
    """Ensure the upload folder exists."""
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


def _init_database(app: Flask) -> None:
    """Initialize database tables."""
    db_config = DatabaseConfig()
    engine, session_factory = db_config.init_db()

    # Import models to ensure they're registered with SQLAlchemy metadata

    # Create all tables (Users, Sessions, Transactions, ProcessingResults, Corrections)
    Base.metadata.create_all(engine)

    # Store engine in app for later use
    app.extensions["db_engine"] = engine
    app.extensions["db_session_factory"] = session_factory


def _init_auth_services(app: Flask, service_container: ServiceContainer) -> ServiceContainer:
    """Initialize authentication-related services."""
    # Get database session factory
    session_factory = app.extensions.get("db_session_factory")
    if not session_factory:
        _init_database(app)
        session_factory = app.extensions["db_session_factory"]

    # Create repositories
    from whatsthedamage.models.repositories.session_repository import SqlAlchemySessionRepository
    from whatsthedamage.models.repositories.user_repository import SqlAlchemyUserRepository

    user_repo = SqlAlchemyUserRepository(session_factory)
    session_repo = SqlAlchemySessionRepository(session_factory)

    # Create auth services
    from whatsthedamage.services.account_service import AccountService
    from whatsthedamage.services.auth_session_service import AuthSessionService
    from whatsthedamage.services.csrf_service import CsrfService
    from whatsthedamage.services.password_service import PasswordService
    from whatsthedamage.services.rate_limit_service import RateLimitService
    from whatsthedamage.services.recovery_code_service import RecoveryCodeService
    from whatsthedamage.services.token_service import TokenService

    auth_config = get_auth_config()

    # All PASSWORD_HASH_PARAMETERS values except "type" are ints from
    # the environment; the Argon2 parameters are the int entries.
    password_service = PasswordService(
        time_cost=cast(int, auth_config.PASSWORD_HASH_PARAMETERS["time_cost"]),
        memory_cost=cast(int, auth_config.PASSWORD_HASH_PARAMETERS["memory_cost"]),
        parallelism=cast(int, auth_config.PASSWORD_HASH_PARAMETERS["parallelism"]),
        hash_len=cast(int, auth_config.PASSWORD_HASH_PARAMETERS["hash_len"]),
        salt_len=cast(int, auth_config.PASSWORD_HASH_PARAMETERS["salt_len"]),
    )

    token_service = TokenService(auth_config.SESSION_TOKEN_LENGTH)
    recovery_code_service = RecoveryCodeService(
        code_length=auth_config.RECOVERY_CODE_LENGTH, characters=auth_config.RECOVERY_CODE_CHARACTERS
    )
    csrf_service = CsrfService(auth_config.CSRF_TOKEN_LENGTH)
    rate_limit_service = RateLimitService()

    auth_session_service = AuthSessionService(
        user_repository=user_repo,
        session_repository=session_repo,
        token_service=token_service,
        csrf_service=csrf_service,
        session_timeout=auth_config.PERMANENT_SESSION_LIFETIME,
        remember_me_duration=auth_config.SESSION_REMEMBER_ME_DURATION,
        max_concurrent_sessions=auth_config.SESSION_MAX_CONCURRENT,
    )
    account_service = AccountService(
        user_repository=user_repo,
        password_service=password_service,
        recovery_code_service=recovery_code_service,
        session_service=auth_session_service,
        token_service=token_service,
        password_min_length=auth_config.PASSWORD_MIN_LENGTH,
        pending_ttl_seconds=auth_config.REGISTRATION_PENDING_TTL_SECONDS,
    )

    # Store services in app extensions
    app.extensions["auth_service"] = auth_session_service
    app.extensions["account_service"] = account_service
    app.extensions["rate_limit_service"] = rate_limit_service
    app.extensions["password_service"] = password_service
    app.extensions["token_service"] = token_service
    app.extensions["user_repository"] = user_repo
    app.extensions["session_repository"] = session_repo

    return service_container


def _init_transaction_services(app: Flask, service_container: ServiceContainer) -> ServiceContainer:
    """Initialize transaction-related services."""
    # Get database session factory
    session_factory = app.extensions.get("db_session_factory")
    if not session_factory:
        _init_database(app)
        session_factory = app.extensions["db_session_factory"]

    # Create repositories
    from whatsthedamage.models.repositories.correction_repository import SqlAlchemyCorrectionRepository
    from whatsthedamage.models.repositories.processing_result_repository import SqlAlchemyProcessingResultRepository
    from whatsthedamage.models.repositories.shared_correction_repository import SqlAlchemySharedCorrectionRepository
    from whatsthedamage.models.repositories.transaction_repository import SqlAlchemyTransactionRepository

    transaction_repo = SqlAlchemyTransactionRepository(session_factory)
    processing_result_repo = SqlAlchemyProcessingResultRepository(session_factory)
    correction_repo = SqlAlchemyCorrectionRepository(session_factory)
    shared_correction_repo = SqlAlchemySharedCorrectionRepository(session_factory)

    # Create services
    from whatsthedamage.services.correction_service import CorrectionService
    from whatsthedamage.services.data_export_service import DataExportService
    from whatsthedamage.services.deduplication_service import DeduplicationService
    from whatsthedamage.services.transaction_import_service import TransactionImportService

    dedup_service = DeduplicationService()
    correction_service = CorrectionService(correction_repo, shared_correction_repo)
    data_export_service = DataExportService(transaction_repo, correction_repo, processing_result_repo)
    transaction_import_service = TransactionImportService(dedup_service)

    # Store repositories and services in app extensions
    app.extensions["transaction_repository"] = transaction_repo
    app.extensions["processing_result_repository"] = processing_result_repo
    app.extensions["correction_repository"] = correction_repo
    app.extensions["shared_correction_repository"] = shared_correction_repo
    app.extensions["deduplication_service"] = dedup_service
    app.extensions["correction_service"] = correction_service
    app.extensions["data_export_service"] = data_export_service
    app.extensions["transaction_import_service"] = transaction_import_service

    # Create retention service (account deletion + retention purge)
    # after all repositories it depends on are registered
    from whatsthedamage.services.retention_service import create_retention_service_from_app

    retention_service = create_retention_service_from_app(app)
    app.extensions["retention_service"] = retention_service

    return service_container


def _initialize_service_container(app: Flask, service_container: ServiceContainer | None = None) -> ServiceContainer:
    """Initialize and register the service container."""
    if service_container is None:
        service_container = create_service_container(app)

    # Register services in Flask extensions for backward compatibility
    app.extensions["configuration_service"] = service_container.configuration_service
    app.extensions["processing_service"] = service_container.processing_service
    app.extensions["response_formatting_service"] = service_container.response_formatting_service
    app.extensions["cache_service"] = service_container.cache_service
    app.extensions["id_mapping_service"] = service_container.id_mapping_service
    app.extensions["statistical_analysis_service"] = service_container.statistical_analysis_service
    app.extensions["file_upload_service"] = service_container.file_upload_service
    app.extensions["session_service"] = service_container.session_service
    app.extensions["drilldown_response_service"] = service_container.drilldown_response_service

    # Initialize authentication services
    _init_auth_services(app, service_container)

    # Initialize transaction services
    _init_transaction_services(app, service_container)

    return service_container


def _register_blueprints(app: Flask) -> None:
    """Register all blueprints with the Flask application."""
    app.register_blueprint(main_bp)
    app.register_blueprint(v2_bp)
    # Register auth blueprint
    app.register_blueprint(auth_bp)
    # Register frontend routes LAST so API routes take precedence
    app.register_blueprint(frontend_bp)


def _register_error_handlers(app: Flask) -> None:
    """Register error handlers for API routes."""
    register_error_handlers(app)


def _register_security_headers(app: Flask) -> None:
    """Register security header middleware (CSP, HSTS, etc.)."""
    from whatsthedamage.api.middleware import register_security_headers

    register_security_headers(app)


def _setup_request_logging(app: Flask, logger: LoggerAdapter) -> None:
    """Set up request logging middleware."""

    @app.before_request
    def log_request_info() -> None:
        from flask import request

        if request.path.startswith("/api/"):
            logger.debug(
                f"API Request: {request.method} {request.path}",
                extra={
                    "context": {
                        "user_agent": request.user_agent.string if request.user_agent else "unknown",
                        "remote_addr": request.remote_addr,
                        "content_type": request.content_type,
                        "content_length": request.content_length,
                    }
                },
            )


def _register_cli_commands(app: Flask) -> None:
    """Register application management CLI commands."""
    import click

    @app.cli.command("retention-purge")
    def retention_purge() -> None:
        """Run the retention purge job (see docs/retention-policy.md).

        Permanently deletes accounts whose deletion grace period has
        elapsed and the accounts of users inactive for longer than
        the retention window, together with all of their personal
        data. Run periodically, e.g. daily via cron.
        """
        from whatsthedamage.services.retention_service import RetentionService

        service = app.extensions.get("retention_service")
        if service is None:
            raise click.ClickException("Retention service not available")
        result = cast(RetentionService, service).purge()
        click.echo(
            "Retention purge completed: "
            f"{result['accounts_deleted']} account(s) deleted "
            "(grace period elapsed), "
            f"{result['inactive_accounts_deleted']} "
            "inactive account(s) deleted, "
            f"{result['expired_sessions_deleted']} "
            "expired session(s) deleted, "
            f"{result['pending_registrations_deleted']} "
            "expired pending registration(s) deleted"
        )


def create_app(config_class: FlaskAppConfig | None = None, service_container: ServiceContainer | None = None) -> Flask:
    """Create and configure the Flask application.

    Args:
        config_class: Optional Flask configuration class.
        service_container: Optional pre-built service container.

    Returns:
        The configured Flask application.
    """
    _validate_secret_key()
    _configure_logging()
    logger = get_logger(__name__)
    logger.info("Starting Flask application initialization")

    app = _create_flask_app()
    _configure_flask_app(app, config_class)
    _configure_cors(app)

    logger.info("Flask application configured successfully")

    _load_external_config(app)
    _ensure_upload_folder(app)

    service_container = _initialize_service_container(app, service_container)

    _register_blueprints(app)
    _register_error_handlers(app)
    _register_security_headers(app)
    _register_cli_commands(app)
    _setup_request_logging(app, logger)

    return app


# Create the app instance for Gunicorn
app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
