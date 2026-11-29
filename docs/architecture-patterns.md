# Architecture Patterns

- **Layered Architecture**: Clear separation of concerns with Presentation (CLI/Frontend), API, Service, Model, Persistence, Configuration, and Utility layers
- **MVC Architecture**: Model-View-Controller pattern
- **Service Layer**: Business logic isolated in services (ProcessingService, ValidationService, MLService, ResponseFormattingService, AccountService, AuthSessionService, TransactionImportService, CorrectionService, DataExportService, RetentionService, etc.)
- **Repository Pattern**: All database access goes through repository classes in `models/repositories/`; services never issue SQLAlchemy queries directly
- **Dependency Injection**: Services injected into controllers
  - **CLI**: Uses `ServiceContainer` from `service_container.py`
  - **Flask**: Uses `app.extensions` dictionary
- **API-First Design**: Backend exposes REST API v2 as the sole interface for frontend communication
- **SOLID Principles**: Clean OOP design
  - **Single Responsibility Principle (SRP)**: A class should have only one reason to change, meaning it should have only one job or responsibility.
  - **Open/Closed Principle (OCP)**: Software entities (classes, modules, functions) should be open for extension but closed for modification. You should be able to add new functionality without altering existing code.
  - **Liskov Substitution Principle (LSP)**: Objects of a superclass should be replaceable with objects of its subclasses without breaking the application. Subclasses should extend the behavior of the parent class, not restrict it.
  - **Interface Segregation Principle (ISP)**: Clients should not be forced to depend on interfaces they do not use. It’s better to have many small, specific interfaces than one large, general-purpose interface.
  - **Dependency Inversion Principle (DIP)**: High-level modules should not depend on low-level modules. Both should depend on abstractions (e.g., interfaces). Abstractions should not depend on details; details should depend on abstractions.
- **DRY Principle**: Don't Repeat Yourself
- **Date formatting**: System dates should be formatted using the ISO 8601 standards, be in UTC time, and have the _at suffix. The codebase uses ISO 8601 date strings (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS) for all date exchange between backend and frontend.