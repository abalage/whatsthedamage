"""Tests for ServiceContainer.

Unit tests for the unified service container,
ensuring proper dependency injection for all services.
"""

import pytest
from flask import Flask

from whatsthedamage.services.account_service import AccountService
from whatsthedamage.services.auth_session_service import AuthSessionService
from whatsthedamage.services.cache_service import CacheService
from whatsthedamage.services.configuration_service import ConfigurationService
from whatsthedamage.services.correction_service import CorrectionService
from whatsthedamage.services.csrf_service import CsrfService
from whatsthedamage.services.csv_profile_service import CsvProfileService
from whatsthedamage.services.data_export_service import DataExportService
from whatsthedamage.services.deduplication_service import DeduplicationService
from whatsthedamage.services.drilldown_response_service import DrilldownResponseService
from whatsthedamage.services.id_mapping_service import IdMappingService
from whatsthedamage.services.ml_service import MLService
from whatsthedamage.services.processing_service import ProcessingService
from whatsthedamage.services.response_formatting_service import ResponseFormattingService
from whatsthedamage.services.service_container import ServiceContainer, create_service_container
from whatsthedamage.services.statistical_analysis_service import StatisticalAnalysisService
from whatsthedamage.services.transaction_import_service import TransactionImportService

# User-scoped services are wired per-application in the app factory via
# app.extensions and are API-only (AD-3/AD-7): the container refuses them
# in every context.
USER_SCOPED_SERVICES: list[type] = [
    AccountService,
    AuthSessionService,
    CsrfService,
    CorrectionService,
    DataExportService,
    TransactionImportService,
    DeduplicationService,
]


@pytest.fixture
def container() -> ServiceContainer:
    """Provide a fresh ServiceContainer for each test."""
    return ServiceContainer()


def test_create_service_container() -> None:
    """Test factory function creates a ServiceContainer instance."""
    container = create_service_container()
    assert isinstance(container, ServiceContainer)


@pytest.mark.parametrize(
    "service_name,expected_type",
    [
        ("processing_service", ProcessingService),
        ("configuration_service", ConfigurationService),
        ("response_formatting_service", ResponseFormattingService),
    ],
)
def test_container_creates_and_caches_services(
    container: ServiceContainer, service_name: str, expected_type: type
) -> None:
    """Test container creates correct service type and caches it (singleton pattern)."""
    # Get service via property
    service = getattr(container, service_name)

    # Verify correct type
    assert isinstance(service, expected_type)

    # Verify singleton behavior (same instance returned)
    assert getattr(container, service_name) is service


@pytest.mark.parametrize(
    "service_with_dep,dependency_service",
    [
        ("processing_service", "configuration_service"),
        ("response_formatting_service", "statistical_analysis_service"),
    ],
)
def test_services_receive_dependencies(
    container: ServiceContainer, service_with_dep: str, dependency_service: str
) -> None:
    """Test services with dependencies are properly injected."""
    # Access dependency first
    dependency = getattr(container, dependency_service)
    # Access service that depends on it
    service = getattr(container, service_with_dep)

    # Both should exist
    assert dependency is not None
    assert service is not None


def test_lazy_initialization(container: ServiceContainer) -> None:
    """Test that services are created lazily (only when accessed)."""
    # The new service container uses a different approach - it uses a _services dict
    # Initially, no services should be in the cache
    assert len(container._services) == 0

    # Access one service
    response_formatting_service = container.response_formatting_service

    # Now response formatting service and its dependencies should be in the cache
    # ResponseFormattingService depends on StatisticalAnalysisService, which depends on ConfigurationService
    assert len(container._services) == 3
    assert "ResponseFormattingService" in str(list(container._services.keys())[2])

    # Configuration service is already in cache (dependency of response formatting service)
    config_service = container.configuration_service

    # Still 3 services in cache (no new services added)
    assert len(container._services) == 3

    # Access processing service - this will create its dependencies too
    processing_service = container.processing_service

    # Now we should have more services (processing service + its dependencies)
    assert len(container._services) > 2

    # Verify same instances are returned (singleton behavior)
    assert container.configuration_service is config_service
    assert container.processing_service is processing_service
    assert container.response_formatting_service is response_formatting_service


def test_web_services_require_flask_app() -> None:
    """Test that web-specific services require Flask app context."""
    container = ServiceContainer()  # No Flask app provided

    # These should raise ValueError when no Flask app is provided
    with pytest.raises(ValueError, match="CacheService requires Flask app"):
        _ = container.cache_service

    with pytest.raises(ValueError, match="IdMappingService requires Flask app"):
        _ = container.id_mapping_service

    # DrilldownResponseService will fail when trying to create IdMappingService dependency
    with pytest.raises(ValueError, match="IdMappingService requires Flask app"):
        _ = container.drilldown_response_service


def test_web_services_work_with_flask_app() -> None:
    """Test that web-specific services work when Flask app is provided."""
    app = Flask(__name__)
    container = ServiceContainer(flask_app=app)

    # These should work with Flask app
    cache_service = container.cache_service
    assert isinstance(cache_service, CacheService)

    id_mapping_service = container.id_mapping_service
    assert isinstance(id_mapping_service, IdMappingService)

    drilldown_response_service = container.drilldown_response_service
    assert isinstance(drilldown_response_service, DrilldownResponseService)


def test_get_service_method() -> None:
    """Test the generic get_service method."""
    container = ServiceContainer()

    # Test getting services via the generic method
    config_service = container.get_service(ConfigurationService)
    assert isinstance(config_service, ConfigurationService)

    response_formatting_service = container.get_service(ResponseFormattingService)
    assert isinstance(response_formatting_service, ResponseFormattingService)

    # Verify singleton behavior
    assert container.get_service(ConfigurationService) is config_service
    assert container.get_service(ResponseFormattingService) is response_formatting_service


def test_unknown_service_raises_error() -> None:
    """Test that requesting a non-registry service raises the AD-3/AD-7 refusal."""
    container = ServiceContainer()

    class UnknownService:
        pass

    with pytest.raises(ValueError, match="not provided by ServiceContainer"):
        container.get_service(UnknownService)


@pytest.mark.parametrize("service_class", USER_SCOPED_SERVICES)
def test_user_scoped_services_refused_in_cli_container(service_class: type) -> None:
    """Test that CLI-mode containers refuse user-scoped services (AD-3/AD-7)."""
    container = ServiceContainer()

    with pytest.raises(
        ValueError,
        match=f"Service '{service_class.__name__}' is not provided by ServiceContainer.*API-only \\(AD-3/AD-7\\)",
    ):
        container.get_service(service_class)


@pytest.mark.parametrize("service_class", USER_SCOPED_SERVICES)
def test_user_scoped_services_refused_with_flask_app(service_class: type) -> None:
    """Test that Flask-app containers also refuse user-scoped services (AD-3/AD-7)."""
    app = Flask(__name__)
    container = ServiceContainer(flask_app=app)

    with pytest.raises(
        ValueError,
        match=f"Service '{service_class.__name__}' is not provided by ServiceContainer",
    ):
        container.get_service(service_class)


def test_cli_used_services_still_resolve() -> None:
    """Test the processing CLI's container-resolved services still resolve.

    Pins ProcessingService, ResponseFormattingService and their
    container-baked dependencies for the processing CLI (cli_app.py), plus
    MLService as a container-provided non-user-scoped service — the ML CLI
    (ml_cli.py) constructs MLService directly, which is fine because it is
    not user-scoped.
    """
    container = ServiceContainer()

    # Processing CLI (cli_app.py) services and their dependencies.
    assert isinstance(container.processing_service, ProcessingService)
    assert isinstance(container.response_formatting_service, ResponseFormattingService)
    assert isinstance(container.configuration_service, ConfigurationService)
    assert isinstance(container.statistical_analysis_service, StatisticalAnalysisService)
    assert isinstance(container.csv_profile_service, CsvProfileService)

    # MLService is a container-provided non-user-scoped service; the ML CLI
    # bypasses the container and constructs it directly.
    assert isinstance(container.get_service(MLService), MLService)

    # Singleton behavior is unchanged for CLI-used services.
    assert container.get_service(MLService) is container.get_service(MLService)


def test_service_container_with_flask_app_factory() -> None:
    """Test creating service container with Flask app via factory."""
    app = Flask(__name__)
    container = create_service_container(flask_app=app)

    # Should be able to get web services
    cache_service = container.cache_service
    assert isinstance(cache_service, CacheService)

    # Should also be able to get regular services
    config_service = container.configuration_service
    assert isinstance(config_service, ConfigurationService)
