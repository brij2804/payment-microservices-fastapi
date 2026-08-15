"""Shared building blocks for the payment microservices.

Everything in here is intentionally framework-light and stateless so each
service can depend on it without coupling to another service's database or
business logic.
"""

__all__ = [
    "errors",
    "auth",
    "middleware",
    "pagination",
    "ids",
    "money",
    "app_factory",
    "db",
    "timeutil",
    "idempotency",
    "resilience",
    "service_client",
]
