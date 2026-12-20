"""Cross-module exception types and database exception adapters."""
from .http import (
    APIException, AuthenticationError, AuthorizationError, ForeignKeyViolationError,
    NotFoundError, ServerError, ValidationError,
)

__all__ = [
    "APIException", "AuthenticationError", "AuthorizationError",
    "ForeignKeyViolationError", "NotFoundError", "ServerError", "ValidationError",
]
