"""
Excepciones del dominio - Organizadas por módulos
"""

from .app_info import AppInfoNotFound
# Excepciones de autenticación
from .auth import (AuthenticationError, ExpiredTokenError,
                   InsufficientPermissionsError, InvalidTokenError)
# Excepciones base
from .base import (BadRequestError, BusinessRuleViolationError,
                   ConcurrencyError, DocumentConversionError, DomainException,
                   PayloadTooLargeError, ResourceNotFoundError,
                   ServiceUnavailableError, UnsupportedMediaTypeError,
                   ValidationError)
# Excepciones de usuario
from .user import (FailedToRetrieveUserError, InsufficientFundsError,
                   InvalidEmailFormatError, UserAlreadyExistsError,
                   UserNotFoundError, WeakPasswordError)

__all__ = [
    # Base
    "DomainException",
    "ValidationError",
    "BusinessRuleViolationError",
    "ConcurrencyError",
    "BadRequestError",
    "ResourceNotFoundError",
    "ServiceUnavailableError",
    "PayloadTooLargeError",
    "UnsupportedMediaTypeError",
    "DocumentConversionError",
    # Auth
    "AuthenticationError",
    "InvalidTokenError",
    "ExpiredTokenError",
    "InsufficientPermissionsError",
    # User
    "UserAlreadyExistsError",
    "UserNotFoundError",
    "FailedToRetrieveUserError",
    "InsufficientFundsError",
    "InvalidEmailFormatError",
    "WeakPasswordError",
    # App Info
    "AppInfoNotFound",
]
