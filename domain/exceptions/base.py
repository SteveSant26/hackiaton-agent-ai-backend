from typing import Any, Dict, Optional


class DomainException(Exception):
    """Excepción base del dominio.

    Args:
        message: Mensaje principal.
        code: HTTP status code (default 500).
        identifier: Código semántico de error.
        details: Datos adicionales opcionales.
    """

    def __init__(
        self,
        message: str,
        code: int = 500,
        identifier: str = "domain_error",
        details: Optional[Dict[str, Any]] = None,
    ):
        self.message = message
        self.code = code
        self.identifier = identifier
        self.details = details or {}
        super().__init__(message)


# ========== Excepciones de Validación ==========
class ValidationError(DomainException):
    """Error de validación"""

    def __init__(self, message: str, identifier: str = "validation_error"):
        super().__init__(message, 400, identifier)


# ========== Excepciones de Negocio ==========
class BusinessRuleViolationError(DomainException):
    """Violación de regla de negocio"""

    def __init__(self, message: str, identifier: str = "business_rule_violation"):
        super().__init__(message, 422, identifier)


class ConcurrencyError(DomainException):
    """Error de concurrencia"""

    def __init__(
        self,
        message: str = "Resource was modified by another process",
        identifier: str = "concurrency_error",
    ):
        super().__init__(message, 409, identifier)


# ========== Excepciones Comunes Adicionales (Infra / Presentación) ==========
class BadRequestError(DomainException):
    """Error de petición inválida (400)."""

    def __init__(self, message: str = "Bad request", identifier: str = "bad_request"):
        super().__init__(message, 400, identifier)


class ResourceNotFoundError(DomainException):
    """Recurso no encontrado (404)."""

    def __init__(
        self, message: str = "Resource not found", identifier: str = "not_found"
    ):
        super().__init__(message, 404, identifier)


class ServiceUnavailableError(DomainException):
    """Servicio no disponible (503)."""

    def __init__(
        self,
        message: str = "Service unavailable",
        identifier: str = "service_unavailable",
    ):
        super().__init__(message, 503, identifier)


class PayloadTooLargeError(DomainException):
    """Payload demasiado grande (413)."""

    def __init__(
        self,
        message: str = "Payload too large",
        identifier: str = "payload_too_large",
    ):
        super().__init__(message, 413, identifier)


class UnsupportedMediaTypeError(DomainException):
    """Tipo de media no soportado (415)."""

    def __init__(
        self,
        message: str = "Unsupported media type",
        identifier: str = "unsupported_media_type",
    ):
        super().__init__(message, 415, identifier)


class DocumentConversionError(DomainException):
    """Error durante la conversión de documento (415)."""

    def __init__(
        self,
        message: str = "Document conversion error",
        identifier: str = "conversion_error",
    ):
        super().__init__(message, 415, identifier)


__all__ = [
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
]
